from decimal import Decimal

from django.db import transaction
from django.utils import timezone
from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from core.audit import log_event
from core.permissions import (
    HasModuleRole, accessible_hotels, can_manage_hotel, is_staff_role,
)
from .services import RestaurantOrderService, RoomChargeAdapter

from .models import (
    Restaurant, MenuCategory, MenuItem, InventoryItem, RestaurantTable,
    RestaurantOrder,
)
from .serializers import (
    RestaurantSerializer, MenuCategorySerializer, MenuItemSerializer,
    InventoryItemSerializer, RestaurantTableSerializer,
    RestaurantOrderSerializer, RestaurantOrderCreateSerializer,
)


class HotelScopedRestaurantMixin:
    """Scope restaurant-related querysets and writes to accessible hotels."""

    def accessible_hotels_for_request(self):
        return accessible_hotels(self.request.user)

    def readable_hotels_for_request(self):
        """Staff see accessible hotels; guests see hotels they have bookings at."""
        user = self.request.user
        if is_staff_role(user):
            return accessible_hotels(user)
        from hotels.models import Hotel
        return Hotel.objects.filter(bookings__user=user).distinct()

    def require_restaurant_manager(self, restaurant):
        if not can_manage_hotel(self.request.user, restaurant.hotel, allow_front_desk=False):
            raise PermissionDenied('You do not have permission to manage this restaurant.')

    def require_restaurant_staff(self, restaurant):
        if not can_manage_hotel(self.request.user, restaurant.hotel):
            raise PermissionDenied('You do not have permission to operate this restaurant.')


class RestaurantViewSet(HotelScopedRestaurantMixin, viewsets.ModelViewSet):
    serializer_class = RestaurantSerializer
    module = 'restaurants'

    def get_permissions(self):
        if self.request.method in ('GET', 'HEAD', 'OPTIONS'):
            return [IsAuthenticated()]
        return [IsAuthenticated(), HasModuleRole()]

    def get_queryset(self):
        hotels = self.readable_hotels_for_request()
        qs = Restaurant.objects.filter(hotel__in=hotels).select_related('hotel')
        if not is_staff_role(self.request.user):
            qs = qs.filter(is_active=True)
        return qs

    def perform_create(self, serializer):
        self.require_restaurant_manager(serializer.validated_data['hotel'])
        serializer.save()

    def perform_update(self, serializer):
        self.require_restaurant_manager(serializer.instance)
        serializer.save()

    def perform_destroy(self, instance):
        self.require_restaurant_manager(instance)
        instance.delete()

    @action(detail=True, methods=['get'])
    def menu(self, request, pk=None):
        restaurant = self.get_object()
        categories = restaurant.menu_categories.filter(is_active=True)
        items = restaurant.menu_items.filter(is_active=True).order_by('category__sort_order', 'name')
        return Response({
            'categories': MenuCategorySerializer(categories, many=True).data,
            'items': MenuItemSerializer(items, many=True).data,
        })


class MenuCategoryViewSet(HotelScopedRestaurantMixin, viewsets.ModelViewSet):
    serializer_class = MenuCategorySerializer
    module = 'restaurants'

    def get_permissions(self):
        if self.request.method in ('GET', 'HEAD', 'OPTIONS'):
            return [IsAuthenticated()]
        return [IsAuthenticated(), HasModuleRole()]

    def get_queryset(self):
        qs = MenuCategory.objects.filter(
            restaurant__hotel__in=self.readable_hotels_for_request()
        ).select_related('restaurant__hotel')
        restaurant_id = self.request.query_params.get('restaurant')
        if restaurant_id:
            qs = qs.filter(restaurant_id=restaurant_id)
        if not is_staff_role(self.request.user):
            qs = qs.filter(is_active=True, restaurant__is_active=True)
        return qs

    def _check_restaurant(self, restaurant):
        if not can_manage_hotel(self.request.user, restaurant.hotel):
            raise PermissionDenied('You do not have access to this restaurant.')

    def perform_create(self, serializer):
        self._check_restaurant(serializer.validated_data['restaurant'])
        serializer.save()

    def perform_update(self, serializer):
        self._check_restaurant(serializer.instance.restaurant)
        serializer.save()

    def perform_destroy(self, instance):
        self._check_restaurant(instance.restaurant)
        instance.delete()


class MenuItemViewSet(HotelScopedRestaurantMixin, viewsets.ModelViewSet):
    serializer_class = MenuItemSerializer
    module = 'restaurants'

    def get_permissions(self):
        if self.request.method in ('GET', 'HEAD', 'OPTIONS'):
            return [IsAuthenticated()]
        return [IsAuthenticated(), HasModuleRole()]

    def get_queryset(self):
        qs = MenuItem.objects.filter(
            restaurant__hotel__in=self.readable_hotels_for_request()
        ).select_related('restaurant__hotel', 'category')
        restaurant_id = self.request.query_params.get('restaurant')
        if restaurant_id:
            qs = qs.filter(restaurant_id=restaurant_id)
        category_id = self.request.query_params.get('category')
        if category_id:
            qs = qs.filter(category_id=category_id)
        if not is_staff_role(self.request.user):
            qs = qs.filter(is_active=True, is_available=True, restaurant__is_active=True)
        return qs

    def _check(self, restaurant):
        if not can_manage_hotel(self.request.user, restaurant.hotel):
            raise PermissionDenied('You do not have access to this restaurant.')

    def perform_create(self, serializer):
        self._check(serializer.validated_data['restaurant'])
        serializer.save()

    def perform_update(self, serializer):
        self._check(serializer.instance.restaurant)
        serializer.save()

    def perform_destroy(self, instance):
        self._check(instance.restaurant)
        instance.delete()


class InventoryItemViewSet(HotelScopedRestaurantMixin, viewsets.ModelViewSet):
    serializer_class = InventoryItemSerializer
    module = 'restaurants'
    permission_classes = [IsAuthenticated, HasModuleRole]

    def get_queryset(self):
        qs = InventoryItem.objects.filter(
            restaurant__hotel__in=self.accessible_hotels_for_request()
        ).select_related('restaurant__hotel')
        restaurant_id = self.request.query_params.get('restaurant')
        if restaurant_id:
            qs = qs.filter(restaurant_id=restaurant_id)
        return qs

    def _check(self, restaurant):
        if not can_manage_hotel(self.request.user, restaurant.hotel):
            raise PermissionDenied('You do not have access to this restaurant.')

    def perform_create(self, serializer):
        self._check(serializer.validated_data['restaurant'])
        serializer.save()

    def perform_update(self, serializer):
        self._check(serializer.instance.restaurant)
        serializer.save()

    def perform_destroy(self, instance):
        self._check(instance.restaurant)
        instance.delete()


class RestaurantTableViewSet(HotelScopedRestaurantMixin, viewsets.ModelViewSet):
    serializer_class = RestaurantTableSerializer
    module = 'restaurants'
    permission_classes = [IsAuthenticated, HasModuleRole]

    def get_queryset(self):
        qs = RestaurantTable.objects.filter(
            restaurant__hotel__in=self.accessible_hotels_for_request()
        ).select_related('restaurant__hotel')
        restaurant_id = self.request.query_params.get('restaurant')
        if restaurant_id:
            qs = qs.filter(restaurant_id=restaurant_id)
        return qs

    def _check(self, restaurant):
        if not can_manage_hotel(self.request.user, restaurant.hotel):
            raise PermissionDenied('You do not have access to this restaurant.')

    def perform_create(self, serializer):
        self._check(serializer.validated_data['restaurant'])
        serializer.save()

    def perform_update(self, serializer):
        self._check(serializer.instance.restaurant)
        serializer.save()

    def perform_destroy(self, instance):
        self._check(instance.restaurant)
        instance.delete()


class RestaurantOrderViewSet(HotelScopedRestaurantMixin, viewsets.ModelViewSet):
    module = 'restaurants'

    def get_permissions(self):
        return [IsAuthenticated()]

    def get_serializer_class(self):
        if self.action == 'create':
            return RestaurantOrderCreateSerializer
        return RestaurantOrderSerializer

    def get_queryset(self):
        user = self.request.user
        qs = RestaurantOrder.objects.select_related(
            'restaurant__hotel', 'hotel', 'booking', 'table', 'created_by'
        ).prefetch_related('items')
        if is_staff_role(user):
            qs = qs.filter(hotel__in=self.accessible_hotels_for_request())
        else:
            # Guests only see their own room-service orders.
            qs = qs.filter(booking__user=user, order_type='room_service')
        restaurant_id = self.request.query_params.get('restaurant')
        if restaurant_id:
            qs = qs.filter(restaurant_id=restaurant_id)
        status_filter = self.request.query_params.get('status')
        if status_filter:
            qs = qs.filter(status=status_filter)
        order_type = self.request.query_params.get('order_type')
        if order_type:
            qs = qs.filter(order_type=order_type)
        return qs

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        order = serializer.save()
        log_event(
            request,
            action='restaurant_order_create',
            target=order,
            hotel=order.hotel,
            description=f'Restaurant order {order.order_reference} created',
            metadata={
                'total': str(order.total_amount),
                'order_type': order.order_type,
                'restaurant_id': order.restaurant_id,
            },
        )
        return Response(
            RestaurantOrderSerializer(order).data,
            status=status.HTTP_201_CREATED,
        )

    def _require_operational_access(self, order):
        if not is_staff_role(self.request.user) or not can_manage_hotel(
            self.request.user, order.hotel
        ):
            raise PermissionDenied('You do not have permission to modify this order.')

    def update(self, request, *args, **kwargs):
        order = self.get_object()
        self._require_operational_access(order)
        # Only notes/table are user-editable; amounts are immutable.
        allowed = {'notes', 'table', 'order_type'}
        data = {k: v for k, v in request.data.items() if k in allowed}
        serializer = RestaurantOrderSerializer(order, data=data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)

    def partial_update(self, request, *args, **kwargs):
        return self.update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        order = self.get_object()
        self._require_operational_access(order)
        if order.status not in ('pending', 'cancelled'):
            raise PermissionDenied('Only pending or cancelled orders can be deleted.')
        if order.payment_status != 'unpaid' and order.status != 'cancelled':
            raise PermissionDenied('Charged or paid orders cannot be deleted.')
        if order.status == 'pending':
            # Cancelling restores stock before the record is removed.
            RestaurantOrderService.update_status(order, 'cancelled', user=request.user)
        order.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=['post'])
    def update_status(self, request, pk=None):
        order = self.get_object()
        self._require_operational_access(order)
        new_status = request.data.get('status')
        if new_status not in dict(RestaurantOrder.STATUS_CHOICES):
            raise ValidationError({'status': 'Invalid status.'})
        old_status = order.status
        try:
            order = RestaurantOrderService.update_status(
                order, new_status, user=request.user,
                notes=str(request.data.get('notes', '') or ''),
            )
        except ValueError as exc:
            raise ValidationError({'status': str(exc)})
        if new_status in ('served', 'delivered', 'completed'):
            order.served_by = request.user
            order.served_at = order.served_at or timezone.now()
            order.table_number = order.table.number if order.table else order.table_number
            order.save(update_fields=['served_by', 'served_at', 'table_number'])
            if order.table:
                order.table.status = 'cleaning'
                order.table.save(update_fields=['status'])
        log_event(
            request,
            action='restaurant_order_status',
            target=order,
            hotel=order.hotel,
            description=f'Order {order.order_reference} status {old_status} -> {new_status}',
            metadata={'from': old_status, 'to': new_status},
        )
        return Response(RestaurantOrderSerializer(order).data)

    @action(detail=True, methods=['post'])
    def charge_to_booking(self, request, pk=None):
        order = self.get_object()
        self._require_operational_access(order)
        booking_id = request.data.get('booking') or (order.booking_id if order.booking_id else None)
        if order.payment_status != 'unpaid':
            raise ValidationError({'detail': 'Order has already been settled.'})
        if not booking_id:
            raise ValidationError({'booking': 'Order is not linked to a booking.'})
        try:
            from bookings.models import Booking
            booking = Booking.objects.get(pk=booking_id)
        except (Booking.DoesNotExist, ValueError, TypeError):
            raise ValidationError({'booking': 'Booking not found.'})
        if booking.user_id != request.user.id and not is_staff_role(request.user):
            raise PermissionDenied('You cannot charge another guest booking.')
        try:
            order = RoomChargeAdapter.charge_order_to_booking(
                order, booking, user=request.user
            )
        except ValueError as exc:
            raise ValidationError({'detail': str(exc)})
        return Response(RestaurantOrderSerializer(order).data)

    @action(detail=True, methods=['post'])
    def mark_paid(self, request, pk=None):
        order = self.get_object()
        self._require_operational_access(order)
        amount = request.data.get('amount')
        if amount is not None:
            try:
                paid = Decimal(str(amount))
            except Exception:
                raise ValidationError({'amount': 'Invalid amount.'})
            if paid != order.total_amount:
                raise ValidationError({'amount': 'Paid amount must equal the order total.'})
        try:
            order = RestaurantOrderService.settle_pos_order(
                order, user=request.user,
                payment_method=request.data.get('payment_method', 'cash'),
            )
        except ValueError as exc:
            raise ValidationError({'detail': str(exc)})
        log_event(
            request,
            action='restaurant_order_paid',
            target=order,
            hotel=order.hotel,
            description=f'Order {order.order_reference} marked paid',
            metadata={'amount': str(order.total_amount)},
            severity='warning',
        )
        return Response(RestaurantOrderSerializer(order).data)


# ============== Buffet Services ==============

from .models import BuffetBooking, BuffetSession
from .serializers import (
    BuffetSessionSerializer, BuffetBookingSerializer,
    BuffetBookingCreateSerializer,
)
from .services import BuffetService


class BuffetSessionViewSet(HotelScopedRestaurantMixin, viewsets.ModelViewSet):
    serializer_class = BuffetSessionSerializer
    module = 'restaurants'
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        hotels = self.readable_hotels_for_request()
        qs = BuffetSession.objects.filter(hotel__in=hotels).select_related(
            'restaurant', 'hotel'
        )
        if not is_staff_role(self.request.user):
            qs = qs.filter(is_active=True, restaurant__is_active=True)
        for param, field in (
            ('hotel', 'hotel_id'), ('restaurant', 'restaurant_id'),
            ('date', 'date'), ('is_active', 'is_active'),
        ):
            value = self.request.query_params.get(param)
            if value:
                if field == 'is_active':
                    if not is_staff_role(self.request.user):
                        continue
                    value = value.lower() == 'true'
                qs = qs.filter(**{field: value})
        return qs.order_by('date', 'start_time')

    def _check(self, session_or_data):
        restaurant = (
            session_or_data.restaurant
            if isinstance(session_or_data, BuffetSession)
            else session_or_data['restaurant']
        )
        self.require_restaurant_manager(restaurant)

    def perform_create(self, serializer):
        self._check(serializer.validated_data)
        session = serializer.save()
        log_event(
            self.request, action='buffet_session_create', target=session,
            hotel=session.hotel,
            description=f'Buffet session {session.name} created for {session.date}',
        )

    def perform_update(self, serializer):
        self._check(serializer.instance)
        serializer.save()

    def perform_destroy(self, instance):
        self._check(instance)
        if instance.bookings.filter(
            status__in=['reserved', 'confirmed', 'checked_in']
        ).exists():
            raise ValidationError(
                {'detail': 'Sessions with active bookings cannot be deleted.'}
            )
        instance.delete()


class BuffetBookingViewSet(HotelScopedRestaurantMixin, viewsets.ModelViewSet):
    serializer_class = BuffetBookingSerializer
    module = 'restaurants'
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        qs = BuffetBooking.objects.select_related(
            'session__restaurant', 'hotel', 'booking', 'guest', 'created_by'
        )
        if is_staff_role(user):
            qs = qs.filter(hotel__in=self.accessible_hotels_for_request())
        else:
            from django.db.models import Q
            qs = qs.filter(Q(guest=user) | Q(booking__user=user)).distinct()
        for param, field in (
            ('hotel', 'hotel_id'), ('session', 'session_id'),
            ('booking', 'booking_id'), ('status', 'status'),
            ('payment_status', 'payment_status'),
        ):
            value = self.request.query_params.get(param)
            if value:
                qs = qs.filter(**{field: value})
        return qs

    def create(self, request, *args, **kwargs):
        serializer = BuffetBookingCreateSerializer(
            data=request.data, context=self.get_serializer_context()
        )
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            buffet_booking = BuffetService.create_booking(
                session=data['session_obj'],
                guests_count=data.get('guests_count', 1),
                booking=data.get('booking_obj'),
                guest=(
                    data['booking_obj'].user
                    if data.get('booking_obj') else request.user
                ),
                user=request.user,
                notes=data.get('notes', ''),
            )
        except ValueError as exc:
            raise ValidationError({'detail': str(exc)})
        log_event(
            request, action='buffet_booking_create', target=buffet_booking,
            hotel=buffet_booking.hotel,
            description=(
                f'Buffet booking {buffet_booking.booking_reference} created '
                f'for {buffet_booking.session.name} '
                f'({buffet_booking.guests_count} guests)'
            ),
            metadata={'total_price': str(buffet_booking.total_price)},
        )
        return Response(
            BuffetBookingSerializer(buffet_booking).data,
            status=status.HTTP_201_CREATED,
        )

    def update(self, request, *args, **kwargs):
        raise PermissionDenied('Use the status endpoints to manage buffet bookings.')

    def partial_update(self, request, *args, **kwargs):
        return self.update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        buffet_booking = self.get_object()
        if not is_staff_role(request.user) or not can_manage_hotel(
            request.user, buffet_booking.hotel, allow_front_desk=False
        ):
            raise PermissionDenied('Only managers can delete buffet bookings.')
        if buffet_booking.payment_status in ('charged_to_room', 'paid'):
            raise ValidationError({'detail': 'Charged/paid buffet bookings cannot be deleted.'})
        buffet_booking.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    def _require_staff_access(self, booking_obj):
        if not is_staff_role(self.request.user) or not can_manage_hotel(
            self.request.user, booking_obj.hotel
        ):
            raise PermissionDenied('You do not have permission for this hotel.')

    def _transition(self, request, new_status, *, notes=''):
        buffet_booking = self.get_object()
        self._require_staff_access(buffet_booking)
        old_status = buffet_booking.status
        try:
            buffet_booking = BuffetService.update_status(
                buffet_booking, new_status, user=request.user, notes=notes,
            )
        except ValueError as exc:
            raise ValidationError({'status': str(exc)})
        log_event(
            request, action='buffet_booking_status', target=buffet_booking,
            hotel=buffet_booking.hotel,
            description=(
                f'Buffet booking {buffet_booking.booking_reference}: '
                f'{old_status} -> {new_status}'
            ),
            metadata={'from': old_status, 'to': new_status},
        )
        return Response(BuffetBookingSerializer(buffet_booking).data)

    @action(detail=True, methods=['post'])
    def confirm(self, request, pk=None):
        return self._transition(request, 'confirmed')

    @action(detail=True, methods=['post'])
    def check_in(self, request, pk=None):
        return self._transition(request, 'checked_in')

    @action(detail=True, methods=['post'])
    def complete(self, request, pk=None):
        return self._transition(
            request, 'completed',
            notes=str(request.data.get('notes', '') or ''),
        )

    @action(detail=True, methods=['post'])
    def no_show(self, request, pk=None):
        return self._transition(request, 'no_show')

    @action(detail=True, methods=['post'])
    def cancel(self, request, pk=None):
        buffet_booking = self.get_object()
        if is_staff_role(request.user):
            self._require_staff_access(buffet_booking)
        else:
            if buffet_booking.guest_id != request.user.id and (
                not buffet_booking.booking
                or buffet_booking.booking.user_id != request.user.id
            ):
                raise PermissionDenied('You cannot cancel this booking.')
            if buffet_booking.status not in ('reserved', 'confirmed'):
                raise ValidationError(
                    {'status': 'This buffet booking can no longer be cancelled.'}
                )
            if buffet_booking.payment_status != 'unpaid':
                raise PermissionDenied(
                    'Charged or paid buffet bookings must be cancelled by staff.'
                )
        old_status = buffet_booking.status
        try:
            buffet_booking = BuffetService.update_status(
                buffet_booking, 'cancelled', user=request.user,
                notes=str(request.data.get('reason', '') or ''),
            )
        except ValueError as exc:
            raise ValidationError({'status': str(exc)})
        log_event(
            request, action='buffet_booking_cancel', target=buffet_booking,
            hotel=buffet_booking.hotel,
            description=(
                f'Buffet booking {buffet_booking.booking_reference} cancelled '
                f'({old_status} -> cancelled)'
            ),
        )
        return Response(BuffetBookingSerializer(buffet_booking).data)

    @action(detail=True, methods=['post'])
    def charge_to_booking(self, request, pk=None):
        buffet_booking = self.get_object()
        self._require_staff_access(buffet_booking)
        try:
            buffet_booking = BuffetService.charge_to_room(
                buffet_booking, user=request.user
            )
        except ValueError as exc:
            raise ValidationError({'detail': str(exc)})
        log_event(
            request, action='buffet_booking_charge', target=buffet_booking,
            hotel=buffet_booking.hotel,
            description=(
                f'Buffet booking {buffet_booking.booking_reference} charged '
                f'to room ({buffet_booking.total_price})'
            ),
        )
        return Response(BuffetBookingSerializer(buffet_booking).data)
