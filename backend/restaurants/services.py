from decimal import Decimal, ROUND_HALF_UP

from django.db import transaction
from django.db.models import F
from django.utils import timezone

from .models import (
    Restaurant, RestaurantOrder, RestaurantOrderItem, MenuItem, InventoryItem,
    StockTransaction,
)
from core.audit import log_security_event


class OrderFactory:
    """Factory that applies safe defaults for the different order channels."""

    @staticmethod
    def build(*, restaurant, order_type, booking=None, user=None, **kwargs):
        if order_type not in dict(RestaurantOrder.ORDER_TYPE_CHOICES):
            raise ValueError('Unsupported order type.')

        defaults = {
            'restaurant': restaurant,
            'hotel': restaurant.hotel,
            'order_type': order_type,
            'created_by': user,
            'guest': user if order_type == 'room_service' else kwargs.pop('guest', None),
        }
        if order_type == 'room_service':
            defaults['status'] = 'pending'
        elif order_type == 'pos':
            defaults['status'] = 'served'
        else:
            defaults['status'] = 'pending'
        defaults.update(kwargs)
        return RestaurantOrder(**defaults)


class RoomChargeAdapter:
    """
    Adapter between restaurant/ancillary orders and the hotel billing system.

    It charges an order to a guest's booking folio and, when an invoice already
    exists, adds an itemized line to it so the charge is reflected in the
    invoice/payment flow without duplicating financial state.
    """

    @staticmethod
    def charge_order_to_booking(order, booking, user=None):
        from bookings.models import Booking
        from payments.models import Invoice, InvoiceItem

        if not isinstance(booking, Booking):
            raise ValueError('A valid booking is required for room charging.')
        if booking.hotel_id != order.hotel_id:
            raise ValueError('Booking and order belong to different hotels.')
        if booking.status not in ('confirmed', 'checked_in'):
            raise ValueError('Only active bookings can be charged.')
        if order.payment_status == 'charged_to_room':
            raise ValueError('Order has already been charged to the room.')
        if order.payment_status != 'unpaid':
            raise ValueError('Only unpaid orders can be charged to a room.')

        from payments.services import add_charge_to_booking

        order.booking = booking
        if not order.room_number:
            order.room_number = booking.room_number or (
                booking.room.room_number if booking.room else ''
            )
        order.payment_status = 'charged_to_room'
        order.save(update_fields=['booking', 'room_number', 'payment_status', 'updated_at'])

        # The linked BookingServiceCharge is the authoritative folio entry.
        # Do not also increment Booking.additional_charges, which would make
        # Booking.amount_due and later invoices count this order twice.

        add_charge_to_booking(
            booking,
            service_name=f'Restaurant - {order.restaurant.name} ({order.order_reference})',
            amount=order.total_amount,
            item_type='restaurant',
            description=f'Restaurant order {order.order_reference} - {order.restaurant.name}',
            added_by=user,
            notes=order.notes,
            source_type='restaurant_order',
            source_id=order.id,
        )

        log_security_event(
            user, 'financial', 'restaurant_charge_to_room',
            description=(
                f'Charged restaurant order {order.order_reference} '
                f'({order.total_amount}) to booking {booking.booking_reference}'
            ),
            metadata={
                'order_id': order.id,
                'booking_id': booking.id,
                'amount': str(order.total_amount),
            },
        )
        return order


class RestaurantOrderService:

    @staticmethod
    @transaction.atomic
    def create_order(
        *,
        restaurant,
        items,
        user,
        order_type='room_service',
        booking=None,
        notes='',
        room_number='',
        table_number='',
        guest=None,
    ):
        if not restaurant.is_active:
            raise ValueError('Restaurant is not currently active.')
        if not items:
            raise ValueError('At least one order item is required.')

        if order_type == 'room_service':
            if booking is None:
                raise ValueError('Room service orders must be linked to a booking.')
            if booking.hotel_id != restaurant.hotel_id:
                raise ValueError('Booking does not belong to this hotel.')
            if booking.status not in ('confirmed', 'checked_in'):
                raise ValueError('Room service is only available for active bookings.')
            guest = guest or booking.user

        order = OrderFactory.build(
            restaurant=restaurant,
            order_type=order_type,
            booking=booking,
            user=user,
            guest=guest,
            room_number=room_number or (
                booking.room_number if booking and booking.room_number else ''
            ),
            table_number=table_number,
            notes=notes,
        )
        order.save()

        for entry in items:
            menu_item_id = entry.get('menu_item_id') or entry.get('menu_item')
            try:
                quantity = int(entry.get('quantity', 1))
            except (TypeError, ValueError):
                raise ValueError('Quantity must be a positive integer.')
            if quantity < 1 or quantity > 100:
                raise ValueError('Quantity must be between 1 and 100.')

            try:
                menu_item = MenuItem.objects.select_related('stock_item').select_for_update(
                    of=('self',)
                ).get(id=menu_item_id, restaurant=restaurant)
            except (MenuItem.DoesNotExist, ValueError, TypeError):
                raise ValueError('Menu item not found in this restaurant.')
            if not menu_item.is_available:
                raise ValueError(f'{menu_item.name} is currently unavailable.')
            if not menu_item.is_in_stock(quantity):
                raise ValueError(f'Insufficient stock for {menu_item.name}.')

            RestaurantOrderItem.objects.create(
                order=order,
                menu_item=menu_item,
                item_name=menu_item.name,
                quantity=quantity,
                unit_price=menu_item.price,
                notes=entry.get('notes', '') or '',
            )
            RestaurantOrderService._consume_stock(menu_item, quantity, order, user)

        order.recalculate_totals()

        # Room-service orders are placed on the guest's folio immediately.
        if order.order_type == 'room_service' and booking is not None:
            RoomChargeAdapter.charge_order_to_booking(order, booking, user=user)

        return order

    @staticmethod
    def _consume_stock(menu_item, quantity, order, user):
        qty = Decimal(quantity)
        if menu_item.stock_item_id:
            item = InventoryItem.objects.select_for_update().get(id=menu_item.stock_item_id)
            if item.quantity < qty:
                raise ValueError(f'Insufficient inventory for {menu_item.name}.')
            item.quantity -= qty
            item.save(update_fields=['quantity', 'updated_at'])
            StockTransaction.objects.create(
                inventory_item=item,
                order=order,
                change=-qty,
                reason='order_usage',
                notes=f'Order {order.order_reference}',
                created_by=user,
            )
        elif menu_item.stock_quantity is not None:
            menu_item.stock_quantity -= qty
            menu_item.save(update_fields=['stock_quantity', 'updated_at'])

    @staticmethod
    def _restore_stock(order, user):
        for order_item in order.items.select_related('menu_item__stock_item'):
            menu_item = order_item.menu_item
            if menu_item is None:
                continue
            qty = Decimal(order_item.quantity)
            if menu_item.stock_item_id:
                item = InventoryItem.objects.select_for_update().get(id=menu_item.stock_item_id)
                item.quantity += qty
                item.save(update_fields=['quantity', 'updated_at'])
                StockTransaction.objects.create(
                    inventory_item=item,
                    order=order,
                    change=qty,
                    reason='cancellation',
                    notes=f'Order {order.order_reference} cancelled',
                    created_by=user,
                )
            elif menu_item.stock_quantity is not None:
                menu_item.stock_quantity += qty
                menu_item.save(update_fields=['stock_quantity', 'updated_at'])

    ALLOWED_TRANSITIONS = {
        'pending': {'accepted', 'preparing', 'cancelled'},
        'accepted': {'preparing', 'cancelled'},
        'preparing': {'ready', 'cancelled'},
        'ready': {'served', 'delivered', 'completed', 'cancelled'},
        'served': {'completed'},
        'delivered': {'completed'},
        'completed': set(),
        'cancelled': set(),
    }

    @staticmethod
    @transaction.atomic
    def update_status(order, new_status, user=None, notes=''):
        if new_status not in dict(RestaurantOrder.STATUS_CHOICES):
            raise ValueError('Invalid order status.')
        allowed = RestaurantOrderService.ALLOWED_TRANSITIONS.get(order.status, set())
        if new_status not in allowed:
            raise ValueError(
                f'Cannot change order status from {order.status} to {new_status}.'
            )

        if new_status == 'cancelled':
            if order.payment_status == 'charged_to_room' and order.booking_id:
                from payments.services import reverse_charge_from_booking
                reverse_charge_from_booking(
                    order.booking,
                    source_type='restaurant_order',
                    source_id=order.id,
                    user=user,
                    description=(
                        f'Reversed room charge for cancelled restaurant order '
                        f'{order.order_reference}'
                    ),
                )
                order.payment_status = 'refunded'
            elif order.payment_status == 'paid':
                order.payment_status = 'refunded'
            RestaurantOrderService._restore_stock(order, user)

        order.status = new_status
        order.processed_by = user
        if notes:
            order.notes = (f'{order.notes}\n{notes}').strip()
        if new_status in ('completed', 'cancelled'):
            order.completed_at = timezone.now()
        order.save(update_fields=[
            'status', 'processed_by', 'notes', 'payment_status',
            'completed_at', 'updated_at',
        ])
        if new_status == 'cancelled' and order.booking_id and order.payment_status == 'refunded':
            log_security_event(
                user, 'financial', 'restaurant_order_cancelled',
                description=f'Cancelled restaurant order {order.order_reference}',
                metadata={'order_id': order.id, 'booking_id': order.booking_id},
            )
        return order

    @staticmethod
    @transaction.atomic
    def add_items(order, items, user=None):
        if order.status in ('completed', 'cancelled'):
            raise ValueError('Cannot modify a completed or cancelled order.')
        if order.payment_status != 'unpaid':
            raise ValueError('Cannot modify an order that has already been charged or paid.')

        for entry in items:
            menu_item_id = entry.get('menu_item_id') or entry.get('menu_item')
            quantity = int(entry.get('quantity', 1))
            if quantity < 1 or quantity > 100:
                raise ValueError('Quantity must be between 1 and 100.')
            try:
                menu_item = MenuItem.objects.select_related('stock_item').select_for_update(
                    of=('self',)
                ).get(id=menu_item_id, restaurant=order.restaurant)
            except (MenuItem.DoesNotExist, ValueError, TypeError):
                raise ValueError('Menu item not found in this restaurant.')
            if not menu_item.is_available or not menu_item.is_in_stock(quantity):
                raise ValueError(f'{menu_item.name} is unavailable or out of stock.')
            RestaurantOrderItem.objects.create(
                order=order,
                menu_item=menu_item,
                item_name=menu_item.name,
                quantity=quantity,
                unit_price=menu_item.price,
                notes=entry.get('notes', '') or '',
            )
            RestaurantOrderService._consume_stock(menu_item, quantity, order, user)
        order.recalculate_totals()
        return order

    @staticmethod
    @transaction.atomic
    def settle_pos_order(order, user=None, payment_method='cash'):
        if order.payment_status == 'paid':
            raise ValueError('Order is already paid.')
        if order.payment_status == 'charged_to_room':
            raise ValueError('Order is already charged to a room.')
        if order.status == 'cancelled':
            raise ValueError('Cancelled orders cannot be settled.')
        order.payment_status = 'paid'
        order.status = 'completed'
        order.completed_at = timezone.now()
        order.processed_by = user
        order.save(update_fields=[
            'payment_status', 'status', 'completed_at', 'processed_by', 'updated_at'
        ])
        log_security_event(
            user, 'financial', 'restaurant_pos_settled',
            description=(
                f'Settled POS order {order.order_reference} '
                f'({order.total_amount}) via {payment_method}'
            ),
            metadata={'order_id': order.id, 'amount': str(order.total_amount)},
        )
        return order


class BuffetService:
    """Capacity-controlled buffet session reservations with folio charging."""

    ALLOWED_TRANSITIONS = {
        'reserved': {'confirmed', 'checked_in', 'cancelled', 'no_show'},
        'confirmed': {'checked_in', 'cancelled', 'no_show'},
        'checked_in': {'completed'},
        'completed': set(),
        'cancelled': set(),
        'no_show': set(),
    }

    @staticmethod
    @transaction.atomic
    def create_booking(
        *,
        session,
        guests_count=1,
        booking=None,
        guest=None,
        user=None,
        notes='',
    ):
        from decimal import Decimal, ROUND_HALF_UP
        from django.db.models import Sum
        from .models import BuffetBooking, BuffetSession

        session = BuffetSession.objects.select_for_update().select_related(
            'restaurant', 'hotel'
        ).get(pk=session.pk)
        if not session.is_active or not session.restaurant.is_active:
            raise ValueError('The selected buffet session is not available.')
        try:
            guests_count = int(guests_count)
        except (TypeError, ValueError):
            raise ValueError('Guests count must be an integer.')
        if guests_count < 1 or guests_count > 100:
            raise ValueError('Guests count must be between 1 and 100.')

        if booking is not None:
            if booking.hotel_id != session.hotel_id:
                raise ValueError('Booking does not belong to this hotel.')
            if booking.status not in ('confirmed', 'checked_in'):
                raise ValueError('Buffet bookings require an active stay.')
            guest = guest or booking.user

        reserved = BuffetBooking.objects.filter(
            session=session,
            status__in=['reserved', 'confirmed', 'checked_in'],
        ).aggregate(total=Sum('guests_count'))['total'] or 0
        if reserved + guests_count > session.capacity:
            raise ValueError('The buffet session does not have enough seats available.')

        total = (
            Decimal(str(session.price_per_person)) * guests_count
        ).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
        return BuffetBooking.objects.create(
            session=session,
            hotel=session.hotel,
            booking=booking,
            guest=guest,
            guests_count=guests_count,
            total_price=total,
            notes=notes or '',
            created_by=user,
        )

    @staticmethod
    @transaction.atomic
    def update_status(booking_obj, new_status, *, user=None, notes=''):
        from django.utils import timezone
        from .models import BuffetBooking

        BuffetBooking.objects.select_for_update().get(pk=booking_obj.pk)
        if new_status not in dict(BuffetBooking.STATUS_CHOICES):
            raise ValueError('Invalid buffet booking status.')
        if new_status not in BuffetService.ALLOWED_TRANSITIONS.get(
            booking_obj.status, set()
        ):
            raise ValueError(
                f'Cannot change status from {booking_obj.status} to {new_status}.'
            )
        if notes:
            booking_obj.notes = f'{booking_obj.notes}\n{notes}'.strip()
        if new_status == 'checked_in':
            booking_obj.checked_in_at = timezone.now()
        if new_status == 'completed':
            if booking_obj.payment_status == 'unpaid':
                if booking_obj.booking_id and booking_obj.total_price > 0:
                    BuffetService._charge_to_room(booking_obj, user=user)
                else:
                    booking_obj.payment_status = 'paid'
        if new_status in ('cancelled', 'no_show'):
            booking_obj.cancelled_at = timezone.now()
            if booking_obj.payment_status == 'charged_to_room' and booking_obj.booking_id:
                from payments.services import reverse_charge_from_booking
                reverse_charge_from_booking(
                    booking_obj.booking,
                    source_type='buffet_booking',
                    source_id=booking_obj.id,
                    user=user,
                    description=(
                        f'Reversed room charge for {new_status} buffet booking '
                        f'{booking_obj.booking_reference}'
                    ),
                )
                booking_obj.payment_status = 'refunded'
            elif booking_obj.payment_status == 'paid':
                booking_obj.payment_status = 'refunded'
        booking_obj.status = new_status
        booking_obj.save()
        return booking_obj

    @staticmethod
    @transaction.atomic
    def charge_to_room(booking_obj, *, user=None):
        from .models import BuffetBooking

        BuffetBooking.objects.select_for_update().get(pk=booking_obj.pk)
        if booking_obj.payment_status != 'unpaid':
            raise ValueError('Only unpaid buffet bookings can be charged to a room.')
        if booking_obj.status in ('cancelled', 'no_show'):
            raise ValueError('Closed buffet bookings cannot be charged.')
        if booking_obj.total_price is None or booking_obj.total_price <= 0:
            raise ValueError('No chargeable amount for this buffet booking.')
        if booking_obj.booking_id is None:
            raise ValueError('Buffet booking is not linked to a stay.')
        if booking_obj.booking.hotel_id != booking_obj.hotel_id:
            raise ValueError('Booking belongs to a different hotel.')
        if booking_obj.booking.status not in ('confirmed', 'checked_in'):
            raise ValueError('Buffet bookings can only be charged to active stays.')
        BuffetService._charge_to_room(booking_obj, user=user)
        return booking_obj

    @staticmethod
    def _charge_to_room(booking_obj, user=None):
        from payments.services import add_charge_to_booking

        booking_obj.payment_status = 'charged_to_room'
        booking_obj.save(update_fields=['payment_status', 'updated_at'])
        add_charge_to_booking(
            booking_obj.booking,
            service_name=(
                f'Buffet - {booking_obj.session.name} '
                f'({booking_obj.guests_count} guests)'
            ),
            amount=booking_obj.total_price,
            item_type='restaurant',
            description=(
                f'Buffet booking {booking_obj.booking_reference} - '
                f'{booking_obj.session.name}'
            ),
            added_by=user,
            notes=booking_obj.notes,
            source_type='buffet_booking',
            source_id=booking_obj.id,
        )
        log_security_event(
            user, 'financial', 'buffet_booking_charged',
            description=(
                f'Charged buffet booking {booking_obj.booking_reference} '
                f'({booking_obj.total_price}) to booking '
                f'{booking_obj.booking.booking_reference}'
            ),
            metadata={
                'buffet_booking_id': booking_obj.id,
                'booking_id': booking_obj.booking_id,
                'amount': str(booking_obj.total_price),
            },
        )
