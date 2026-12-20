from decimal import Decimal, ROUND_HALF_UP

from django.db import transaction
from django.utils import timezone

from core.audit import log_security_event
from .models import ServiceRequest

ALLOWED_TRANSITIONS = {
    'requested': {'approved', 'rejected', 'cancelled'},
    'approved': {'scheduled', 'assigned', 'in_progress', 'cancelled'},
    'scheduled': {'assigned', 'in_progress', 'cancelled'},
    'assigned': {'in_progress', 'cancelled'},
    'in_progress': {'completed', 'cancelled'},
    'completed': set(),
    'cancelled': set(),
    'rejected': set(),
}


class GuestServiceManager:
    """Server-side pricing and lifecycle rules for ancillary service requests."""

    @staticmethod
    @transaction.atomic
    def create_request(
        *,
        service,
        hotel,
        booking=None,
        guest=None,
        user=None,
        quantity=1,
        persons=1,
        days=1,
        notes='',
        scheduled_for=None,
        kwargs_name=None,
    ):
        if service is not None:
            if not service.is_active:
                raise ValueError('The requested service is not available.')
            if service.hotel_id != hotel.id:
                raise ValueError('Service does not belong to the selected hotel.')
        try:
            quantity = int(quantity)
            persons = int(persons)
            days = int(days)
        except (TypeError, ValueError):
            raise ValueError('Quantity, persons and days must be integers.')
        if not (1 <= quantity <= 100 and 1 <= persons <= 100 and 1 <= days <= 365):
            raise ValueError('Invalid service quantities.')

        if booking is not None:
            if booking.hotel_id != hotel.id:
                raise ValueError('Booking does not belong to this hotel.')
            if booking.status not in ('confirmed', 'checked_in'):
                raise ValueError('Services can only be charged to active bookings.')
            guest = guest or booking.user

        if service is not None:
            total = Decimal(str(service.calculate_charge(
                quantity=quantity, days=days, persons=persons
            ))).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
            service_name = service.name
            service_type = service.service_type
            description = service.description
            unit_price = service.price
        else:
            total = Decimal('0.00')
            service_name = kwargs_name or 'Special request'
            service_type = 'special_request'
            description = ''
            unit_price = Decimal('0.00')

        request = ServiceRequest.objects.create(
            hotel=hotel,
            booking=booking,
            guest=guest,
            service=service,
            service_name=service_name,
            service_type=service_type,
            description=description,
            quantity=quantity,
            persons=persons,
            days=days,
            unit_price=unit_price,
            total_price=total,
            notes=notes,
            scheduled_for=scheduled_for,
            created_by=user,
        )
        return request

    ALLOWED_TRANSITIONS = ALLOWED_TRANSITIONS

    @staticmethod
    @transaction.atomic
    def update_status(request_obj, new_status, user=None, staff_notes='', assigned_staff=None):
        if new_status not in dict(ServiceRequest.STATUS_CHOICES):
            raise ValueError('Invalid service request status.')
        if new_status not in ALLOWED_TRANSITIONS.get(request_obj.status, set()):
            raise ValueError(
                f'Cannot change status from {request_obj.status} to {new_status}.'
            )
        if assigned_staff is not None:
            request_obj.assigned_staff = assigned_staff
        if staff_notes:
            request_obj.staff_notes = (f'{request_obj.staff_notes}\n{staff_notes}').strip()

        if new_status == 'completed':
            request_obj.completed_at = timezone.now()
            if request_obj.booking_id and request_obj.total_price > 0:
                GuestServiceManager._charge_to_room(request_obj, user=user)
            elif request_obj.payment_status == 'unpaid':
                request_obj.payment_status = 'paid'

        if new_status == 'cancelled':
            if request_obj.payment_status == 'charged_to_room' and request_obj.booking_id:
                from payments.services import reverse_charge_from_booking
                reverse_charge_from_booking(
                    request_obj.booking,
                    source_type='service_request',
                    source_id=request_obj.id,
                    user=user,
                    description=(
                        f'Reversed room charge for cancelled service request '
                        f'{request_obj.request_reference}'
                    ),
                )
                request_obj.payment_status = 'refunded'
            elif request_obj.payment_status == 'paid':
                request_obj.payment_status = 'refunded'

        request_obj.status = new_status
        request_obj.save()
        return request_obj

    @staticmethod
    @transaction.atomic
    def _charge_to_room(request_obj, user=None):
        if request_obj.payment_status == 'charged_to_room':
            raise ValueError('Service request is already charged to a room.')
        if request_obj.payment_status != 'unpaid':
            raise ValueError('Only unpaid service requests can be charged to a room.')
        if request_obj.status in ('cancelled', 'rejected'):
            raise ValueError('Closed service requests cannot be charged.')
        if request_obj.total_price is None or Decimal(request_obj.total_price) <= 0:
            raise ValueError('No chargeable amount for this service request.')
        booking = request_obj.booking
        if booking is None:
            raise ValueError('Service request is not linked to a booking.')
        if booking.hotel_id != request_obj.hotel_id:
            raise ValueError('Booking belongs to a different hotel.')
        if booking.status not in ('confirmed', 'checked_in'):
            raise ValueError('Services can only be charged to active bookings.')

        # BookingServiceCharge is the authoritative folio record. Keeping
        # the same amount in additional_charges would double-count it in
        # Booking.amount_due and invoice generation.
        request_obj.payment_status = 'charged_to_room'
        request_obj.save(update_fields=['payment_status', 'updated_at'])

        from payments.services import add_charge_to_booking

        add_charge_to_booking(
            booking,
            service_name=request_obj.service_name,
            amount=request_obj.total_price,
            item_type='extra_service',
            description=(
                f'Service request {request_obj.request_reference} - '
                f'{request_obj.service_name}'
            ),
            added_by=user,
            service=request_obj.service,
            notes=request_obj.notes,
            source_type='service_request',
            source_id=request_obj.id,
        )

        log_security_event(
            user, 'financial', 'guest_service_charged',
            description=(
                f'Charged service {request_obj.service_name} '
                f'({request_obj.total_price}) to booking {booking.booking_reference}'
            ),
            metadata={
                'service_request_id': request_obj.id,
                'booking_id': booking.id,
                'amount': str(request_obj.total_price),
            },
        )

    @staticmethod
    @transaction.atomic
    def settle_request(request_obj, user=None):
        if request_obj.payment_status == 'paid':
            raise ValueError('Service request is already paid.')
        if request_obj.payment_status == 'charged_to_room':
            raise ValueError('Service request is already charged to a room.')
        if request_obj.status in ('cancelled', 'rejected'):
            raise ValueError('Closed service requests cannot be settled.')
        if request_obj.total_price is None or Decimal(request_obj.total_price) <= 0:
            raise ValueError('No settleable amount for this service request.')
        request_obj.payment_status = 'paid'
        request_obj.save(update_fields=['payment_status', 'updated_at'])
        log_security_event(
            user, 'financial', 'guest_service_settled',
            description=(
                f'Settled service request {request_obj.request_reference} '
                f'({request_obj.total_price})'
            ),
            metadata={'service_request_id': request_obj.id},
        )
        return request_obj


FACILITY_ALLOWED_TRANSITIONS = {
    'pending': {'confirmed', 'cancelled', 'no_show'},
    'confirmed': {'completed', 'cancelled', 'no_show'},
    'completed': set(),
    'cancelled': set(),
    'no_show': set(),
}

LAUNDRY_ALLOWED_TRANSITIONS = {
    'requested': {'picked_up', 'cancelled'},
    'picked_up': {'processing', 'cancelled'},
    'processing': {'ready', 'cancelled'},
    'ready': {'delivered', 'cancelled'},
    'delivered': set(),
    'cancelled': set(),
}


class FacilityBookingService:
    """Capacity-checked scheduling and folio charging for hotel facilities."""

    @staticmethod
    @transaction.atomic
    def create_booking(
        *, facility, start_time, end_time=None, booking=None, guest=None,
        user=None, participants=1, notes='',
    ):
        from datetime import timedelta
        from django.utils import timezone
        from .models import Facility, FacilityBooking

        facility = Facility.objects.select_for_update().get(pk=facility.pk)
        if not facility.is_active:
            raise ValueError('The selected facility is not available.')
        try:
            participants = int(participants)
        except (TypeError, ValueError):
            raise ValueError('Participants must be an integer.')
        if participants < 1 or participants > 100:
            raise ValueError('Participants must be between 1 and 100.')
        if participants > facility.capacity:
            raise ValueError('Participants exceed the facility capacity.')

        if timezone.is_naive(start_time):
            start_time = timezone.make_aware(start_time, timezone.get_current_timezone())
        if end_time is None:
            end_time = start_time + timedelta(minutes=facility.duration_minutes)
        if timezone.is_naive(end_time):
            end_time = timezone.make_aware(end_time, timezone.get_current_timezone())
        if end_time <= start_time:
            raise ValueError('End time must be after start time.')
        if end_time - start_time > timedelta(hours=24):
            raise ValueError('A single booking cannot exceed 24 hours.')

        if booking is not None:
            if booking.hotel_id != facility.hotel_id:
                raise ValueError('Booking does not belong to this hotel.')
            if booking.status not in ('confirmed', 'checked_in'):
                raise ValueError('Facility bookings require an active stay.')
            guest = guest or booking.user

        overlapping = FacilityBooking.objects.filter(
            facility=facility,
            status__in=['pending', 'confirmed'],
            start_time__lt=end_time,
            end_time__gt=start_time,
        )
        used = sum(item.participants for item in overlapping)
        if used + participants > facility.capacity:
            raise ValueError('The facility has no remaining capacity for this time slot.')

        total = facility.calculate_price(participants)
        return FacilityBooking.objects.create(
            facility=facility,
            hotel=facility.hotel,
            booking=booking,
            guest=guest,
            start_time=start_time,
            end_time=end_time,
            participants=participants,
            total_price=total,
            notes=notes or '',
            created_by=user,
        )

    @staticmethod
    @transaction.atomic
    def update_status(booking_obj, new_status, *, user=None, notes=''):
        from django.utils import timezone
        from .models import FacilityBooking

        FacilityBooking.objects.select_for_update().get(pk=booking_obj.pk)
        if new_status not in dict(FacilityBooking.STATUS_CHOICES):
            raise ValueError('Invalid facility booking status.')
        if new_status not in FACILITY_ALLOWED_TRANSITIONS.get(booking_obj.status, set()):
            raise ValueError(
                f'Cannot change status from {booking_obj.status} to {new_status}.'
            )
        if notes:
            booking_obj.notes = f'{booking_obj.notes}\n{notes}'.strip()
        if new_status == 'completed':
            if booking_obj.booking_id and booking_obj.total_price > 0:
                if booking_obj.payment_status == 'unpaid':
                    FacilityBookingService._charge_to_room(booking_obj, user=user)
            elif booking_obj.payment_status == 'unpaid':
                booking_obj.payment_status = 'paid'
        if new_status in ('cancelled', 'no_show'):
            if booking_obj.payment_status == 'charged_to_room' and booking_obj.booking_id:
                from payments.services import reverse_charge_from_booking
                reverse_charge_from_booking(
                    booking_obj.booking,
                    source_type='facility_booking',
                    source_id=booking_obj.id,
                    user=user,
                    description=(
                        f'Reversed room charge for {new_status} facility booking '
                        f'{booking_obj.booking_reference}'
                    ),
                )
                booking_obj.payment_status = 'refunded'
            elif booking_obj.payment_status == 'paid':
                booking_obj.payment_status = 'refunded'
            booking_obj.cancelled_at = timezone.now()
        booking_obj.status = new_status
        booking_obj.save()
        return booking_obj

    @staticmethod
    @transaction.atomic
    def charge_to_room(booking_obj, *, user=None):
        from .models import FacilityBooking

        FacilityBooking.objects.select_for_update().get(pk=booking_obj.pk)
        if booking_obj.payment_status != 'unpaid':
            raise ValueError('Only unpaid facility bookings can be charged to a room.')
        if booking_obj.status in ('cancelled', 'no_show'):
            raise ValueError('Closed facility bookings cannot be charged.')
        if booking_obj.total_price is None or booking_obj.total_price <= 0:
            raise ValueError('No chargeable amount for this facility booking.')
        if booking_obj.booking_id is None:
            raise ValueError('Facility booking is not linked to a stay.')
        if booking_obj.booking.hotel_id != booking_obj.hotel_id:
            raise ValueError('Booking belongs to a different hotel.')
        if booking_obj.booking.status not in ('confirmed', 'checked_in'):
            raise ValueError('Facility bookings can only be charged to active stays.')
        FacilityBookingService._charge_to_room(booking_obj, user=user)
        return booking_obj

    @staticmethod
    def _charge_to_room(booking_obj, user=None):
        from payments.services import add_charge_to_booking

        booking_obj.payment_status = 'charged_to_room'
        booking_obj.save(update_fields=['payment_status', 'updated_at'])
        add_charge_to_booking(
            booking_obj.booking,
            service_name=f'{booking_obj.facility.name} ({booking_obj.participants} guests)',
            amount=booking_obj.total_price,
            item_type='extra_service',
            description=f'Facility booking {booking_obj.booking_reference} - {booking_obj.facility.name}',
            added_by=user,
            notes=booking_obj.notes,
            source_type='facility_booking',
            source_id=booking_obj.id,
        )
        log_security_event(
            user, 'financial', 'facility_booking_charged',
            description=(
                f'Charged facility booking {booking_obj.booking_reference} '
                f'({booking_obj.total_price}) to booking {booking_obj.booking.booking_reference}'
            ),
            metadata={
                'facility_booking_id': booking_obj.id,
                'booking_id': booking_obj.booking_id,
                'amount': str(booking_obj.total_price),
            },
        )


class LaundryService:
    """Server-side priced laundry orders with status lifecycle and folio charges."""

    @staticmethod
    @transaction.atomic
    def create_order(
        *, hotel, items, pickup_at, delivery_at, booking=None, guest=None,
        user=None, express=False, notes='',
    ):
        from decimal import Decimal, ROUND_HALF_UP
        from django.utils import timezone
        from .models import LaundryItemPrice, LaundryOrder, LaundryOrderItem

        if not items:
            raise ValueError('At least one laundry item is required.')
        if timezone.is_naive(pickup_at):
            pickup_at = timezone.make_aware(pickup_at, timezone.get_current_timezone())
        if timezone.is_naive(delivery_at):
            delivery_at = timezone.make_aware(delivery_at, timezone.get_current_timezone())
        if delivery_at <= pickup_at:
            raise ValueError('Delivery time must be after pickup time.')

        if booking is not None:
            if booking.hotel_id != hotel.id:
                raise ValueError('Booking does not belong to this hotel.')
            if booking.status not in ('confirmed', 'checked_in'):
                raise ValueError('Laundry orders require an active stay.')
            guest = guest or booking.user

        prepared = []
        subtotal = Decimal('0.00')
        for entry in items:
            price_item = entry.get('item')
            if price_item is None:
                raise ValueError('Each laundry line must reference a price-list item.')
            price_item = LaundryItemPrice.objects.filter(
                pk=price_item.pk, hotel=hotel, is_active=True
            ).first()
            if price_item is None:
                raise ValueError('Laundry item is not available for this hotel.')
            try:
                quantity = int(entry.get('quantity', 1))
            except (TypeError, ValueError):
                raise ValueError('Laundry quantity must be an integer.')
            if quantity < 1 or quantity > 100:
                raise ValueError('Laundry quantity must be between 1 and 100.')
            line_total = (Decimal(str(price_item.price)) * quantity).quantize(
                Decimal('0.01'), rounding=ROUND_HALF_UP
            )
            subtotal += line_total
            prepared.append((price_item, quantity, str(entry.get('notes', '') or '')[:255]))

        subtotal = subtotal.quantize(Decimal('0.01'))
        express_surcharge = Decimal('0.00')
        if express:
            express_surcharge = (
                subtotal * (Decimal(LaundryOrder.EXPRESS_MULTIPLIER) - Decimal('1.00'))
            ).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
        total = (subtotal + express_surcharge).quantize(Decimal('0.01'))

        order = LaundryOrder.objects.create(
            hotel=hotel,
            booking=booking,
            guest=guest,
            pickup_at=pickup_at,
            delivery_at=delivery_at,
            express=bool(express),
            subtotal=subtotal,
            express_surcharge=express_surcharge,
            total_price=total,
            notes=notes or '',
            created_by=user,
        )
        for price_item, quantity, line_notes in prepared:
            LaundryOrderItem.objects.create(
                order=order,
                item=price_item,
                item_name=price_item.name,
                quantity=quantity,
                unit_price=price_item.price,
                notes=line_notes,
            )
        return order

    @staticmethod
    @transaction.atomic
    def update_status(order, new_status, *, user=None, notes=''):
        from django.utils import timezone
        from .models import LaundryOrder

        LaundryOrder.objects.select_for_update().get(pk=order.pk)
        if new_status not in dict(LaundryOrder.STATUS_CHOICES):
            raise ValueError('Invalid laundry order status.')
        if new_status not in LAUNDRY_ALLOWED_TRANSITIONS.get(order.status, set()):
            raise ValueError(
                f'Cannot change status from {order.status} to {new_status}.'
            )
        if notes:
            order.notes = f'{order.notes}\n{notes}'.strip()
        if new_status == 'delivered':
            order.delivered_at = timezone.now()
            if order.booking_id and order.total_price > 0:
                if order.payment_status == 'unpaid':
                    LaundryService._charge_to_room(order, user=user)
            elif order.payment_status == 'unpaid':
                order.payment_status = 'paid'
        if new_status == 'cancelled':
            order.cancelled_at = timezone.now()
            if order.payment_status == 'charged_to_room' and order.booking_id:
                from payments.services import reverse_charge_from_booking
                reverse_charge_from_booking(
                    order.booking,
                    source_type='laundry_order',
                    source_id=order.id,
                    user=user,
                    description=(
                        f'Reversed room charge for cancelled laundry order '
                        f'{order.request_reference}'
                    ),
                )
                order.payment_status = 'refunded'
            elif order.payment_status == 'paid':
                order.payment_status = 'refunded'
        order.status = new_status
        order.save()
        return order

    @staticmethod
    @transaction.atomic
    def charge_to_room(order, *, user=None):
        from .models import LaundryOrder

        LaundryOrder.objects.select_for_update().get(pk=order.pk)
        if order.payment_status != 'unpaid':
            raise ValueError('Only unpaid laundry orders can be charged to a room.')
        if order.status == 'cancelled':
            raise ValueError('Cancelled laundry orders cannot be charged.')
        if order.total_price is None or order.total_price <= 0:
            raise ValueError('No chargeable amount for this laundry order.')
        if order.booking_id is None:
            raise ValueError('Laundry order is not linked to a stay.')
        if order.booking.hotel_id != order.hotel_id:
            raise ValueError('Booking belongs to a different hotel.')
        if order.booking.status not in ('confirmed', 'checked_in'):
            raise ValueError('Laundry can only be charged to active stays.')
        LaundryService._charge_to_room(order, user=user)
        return order

    @staticmethod
    def _charge_to_room(order, user=None):
        from payments.services import add_charge_to_booking

        order.payment_status = 'charged_to_room'
        order.save(update_fields=['payment_status', 'updated_at'])
        add_charge_to_booking(
            order.booking,
            service_name=f'Laundry ({order.request_reference})',
            amount=order.total_price,
            item_type='extra_service',
            description=f'Laundry order {order.request_reference}',
            added_by=user,
            notes=order.notes,
            source_type='laundry_order',
            source_id=order.id,
        )
        log_security_event(
            user, 'financial', 'laundry_order_charged',
            description=(
                f'Charged laundry order {order.request_reference} '
                f'({order.total_price}) to booking {order.booking.booking_reference}'
            ),
            metadata={
                'laundry_order_id': order.id,
                'booking_id': order.booking_id,
                'amount': str(order.total_price),
            },
        )
