from django.db import transaction
from django.utils import timezone
from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from authentication.models import User
from core.audit import log_event
from core.permissions import accessible_hotels, can_manage_hotel, is_staff_role
from .models import ServiceRequest, ServiceRequestStatusLog
from .serializers import ServiceRequestSerializer, ServiceRequestCreateSerializer
from .services import ALLOWED_TRANSITIONS, GuestServiceManager


class ServiceRequestViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated]
    module = 'extra_services'

    def get_serializer_class(self):
        if self.action == 'create':
            return ServiceRequestCreateSerializer
        return ServiceRequestSerializer

    def get_queryset(self):
        user = self.request.user
        qs = ServiceRequest.objects.select_related(
            'hotel', 'booking', 'service', 'guest', 'assigned_staff'
        ).prefetch_related('status_logs')
        if is_staff_role(user):
            qs = qs.filter(hotel__in=accessible_hotels(user))
            for param, field in (
                ('status', 'status'),
                ('service_type', 'service_type'),
                ('assigned_staff', 'assigned_staff_id'),
                ('booking', 'booking_id'),
                ('payment_status', 'payment_status'),
            ):
                value = self.request.query_params.get(param)
                if value:
                    qs = qs.filter(**{field: value})
            return qs
        return qs.filter(guest=user)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            service_request = serializer.save()
            ServiceRequestStatusLog.objects.create(
                request=service_request,
                from_status='',
                to_status='requested',
                changed_by=request.user,
                notes='Request created',
            )
        log_event(
            request,
            action='service_request_create',
            target=service_request,
            hotel=service_request.hotel,
            description=f'Service request created: {service_request.service_name}',
            metadata={'total': str(service_request.total_price)},
        )
        return Response(
            ServiceRequestSerializer(service_request).data,
            status=status.HTTP_201_CREATED,
        )

    def _require_staff_access(self, service_request, manager_only=False):
        if not is_staff_role(self.request.user):
            raise PermissionDenied('Staff access required.')
        if not can_manage_hotel(
            self.request.user, service_request.hotel,
            allow_front_desk=not manager_only,
        ):
            raise PermissionDenied('You do not have permission for this hotel.')

    def update(self, request, *args, **kwargs):
        service_request = self.get_object()
        self._require_staff_access(service_request)
        allowed = {'notes', 'staff_notes', 'location', 'scheduled_for', 'priority'}
        data = {k: v for k, v in request.data.items() if k in allowed}
        serializer = ServiceRequestSerializer(
            service_request, data=data, partial=True
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)

    def partial_update(self, request, *args, **kwargs):
        return self.update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        service_request = self.get_object()
        self._require_staff_access(service_request, manager_only=True)
        if service_request.payment_status in ('charged_to_room', 'paid'):
            raise ValidationError({'detail': 'Charged/paid requests cannot be deleted.'})
        service_request.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=['post'])
    def update_status(self, request, pk=None):
        service_request = self.get_object()
        self._require_staff_access(service_request)
        new_status = request.data.get('status')
        if new_status not in dict(ServiceRequest.STATUS_CHOICES):
            raise ValidationError({'status': 'Invalid status.'})
        old_status = service_request.status
        if new_status not in ALLOWED_TRANSITIONS.get(old_status, set()):
            raise ValidationError(
                {'status': f'Cannot change status from {old_status} to {new_status}.'}
            )
        try:
            service_request = GuestServiceManager.update_status(
                service_request,
                new_status,
                user=request.user,
                staff_notes=str(request.data.get('notes', '') or ''),
            )
        except ValueError as exc:
            raise ValidationError({'status': str(exc)})
        if new_status == 'assigned' and not service_request.assigned_staff:
            service_request.assigned_staff = request.user
            service_request.save(update_fields=['assigned_staff'])
        ServiceRequestStatusLog.objects.create(
            request=service_request,
            from_status=old_status,
            to_status=new_status,
            changed_by=request.user,
            notes=str(request.data.get('notes', ''))[:500],
        )
        log_event(
            request,
            action='service_request_status',
            target=service_request,
            hotel=service_request.hotel,
            description=f'{service_request.service_name}: {old_status} -> {new_status}',
            metadata={'from': old_status, 'to': new_status},
        )
        return Response(ServiceRequestSerializer(service_request).data)

    @action(detail=True, methods=['post'])
    def cancel(self, request, pk=None):
        """Guests can cancel their own pending request."""
        service_request = self.get_object()
        if not is_staff_role(request.user) and service_request.guest_id != request.user.id:
            raise PermissionDenied('You cannot cancel this request.')
        if service_request.status != 'requested':
            raise ValidationError({'status': 'Only requested service requests can be cancelled.'})
        if service_request.payment_status in ('charged_to_room', 'paid'):
            raise ValidationError({'status': 'Charged/paid requests cannot be cancelled.'})
        old_status = service_request.status
        service_request = GuestServiceManager.update_status(
            service_request, 'cancelled', user=request.user
        )
        ServiceRequestStatusLog.objects.create(
            request=service_request,
            from_status=old_status,
            to_status='cancelled',
            changed_by=request.user,
            notes='Cancelled by requester',
        )
        return Response(ServiceRequestSerializer(service_request).data)

    @action(detail=True, methods=['post'])
    def assign(self, request, pk=None):
        service_request = self.get_object()
        self._require_staff_access(service_request)
        staff_id = request.data.get('assigned_staff')
        if not staff_id:
            raise ValidationError({'assigned_staff': 'Staff user id is required.'})
        try:
            staff = User.objects.get(pk=staff_id)
        except User.DoesNotExist:
            raise ValidationError({'assigned_staff': 'Staff user not found.'})
        if staff.role not in ('staff', 'manager', 'admin'):
            raise ValidationError({'assigned_staff': 'User is not a staff member.'})
        if staff.assigned_hotel_id and staff.assigned_hotel_id != service_request.hotel_id:
            raise ValidationError(
                {'assigned_staff': 'Staff member is assigned to a different hotel.'}
            )
        if service_request.status in ('completed', 'cancelled', 'rejected'):
            raise ValidationError({'status': 'Cannot assign a closed request.'})
        old_status = service_request.status
        if old_status == 'assigned':
            # Reassignment of an already assigned request does not change status.
            service_request.assigned_staff = staff
            service_request.save(update_fields=['assigned_staff', 'updated_at'])
        else:
            if 'assigned' not in ALLOWED_TRANSITIONS.get(old_status, set()):
                raise ValidationError({
                    'status': f'Cannot assign a request in status {old_status}.'
                })
            try:
                service_request = GuestServiceManager.update_status(
                    service_request,
                    'assigned',
                    user=request.user,
                    assigned_staff=staff,
                )
            except ValueError as exc:
                raise ValidationError({'status': str(exc)})
        ServiceRequestStatusLog.objects.create(
            request=service_request,
            from_status=old_status,
            to_status='assigned',
            changed_by=request.user,
            notes=f'Assigned to {staff.username}',
        )
        log_event(
            request,
            action='service_request_assign',
            target=service_request,
            target_user=staff,
            hotel=service_request.hotel,
            description=f'{service_request.service_name} assigned to {staff.username}',
        )
        return Response(ServiceRequestSerializer(service_request).data)

    @action(detail=True, methods=['post'])
    def charge_to_booking(self, request, pk=None):
        service_request = self.get_object()
        self._require_staff_access(service_request)
        if service_request.payment_status != 'unpaid':
            raise ValidationError({'detail': 'Request has already been settled.'})
        if service_request.total_price <= 0:
            raise ValidationError({'detail': 'No chargeable amount for this request.'})
        if service_request.booking is None:
            raise ValidationError({'booking': 'Request is not linked to a booking.'})
        if service_request.booking.status not in ('confirmed', 'checked_in'):
            raise ValidationError({'booking': 'Booking is not active.'})
        if service_request.booking.hotel_id != service_request.hotel_id:
            raise ValidationError({'booking': 'Booking belongs to a different hotel.'})
        try:
            GuestServiceManager._charge_to_room(service_request, user=request.user)
        except ValueError as exc:
            raise ValidationError({'detail': str(exc)})
        log_event(
            request,
            action='service_charge_to_booking',
            target=service_request,
            hotel=service_request.hotel,
            description=(
                f'Service request {service_request.request_reference} charged to booking '
                f'{service_request.booking.booking_reference}'
            ),
            metadata={'amount': str(service_request.total_price)},
        )
        return Response(ServiceRequestSerializer(service_request).data)


# ============== Facilities (Jacuzzi, Transport, Tours, Entertainment) ==============

from .models import (
    Facility, FacilityBooking, LaundryItemPrice, LaundryOrder,
)
from .serializers import (
    FacilitySerializer, FacilityBookingSerializer, FacilityBookingCreateSerializer,
    LaundryItemPriceSerializer, LaundryOrderSerializer,
    LaundryOrderCreateSerializer,
)
from .services import FacilityBookingService, LaundryService


def _guest_visible_hotels(user):
    from hotels.models import Hotel
    return Hotel.objects.filter(bookings__user=user).distinct()


class FacilityViewSet(viewsets.ModelViewSet):
    serializer_class = FacilitySerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        if is_staff_role(user):
            qs = Facility.objects.filter(hotel__in=accessible_hotels(user))
        else:
            qs = Facility.objects.filter(
                hotel__in=_guest_visible_hotels(user), is_active=True
            )
        qs = qs.select_related('hotel')
        for param, field in (('hotel', 'hotel_id'), ('facility_type', 'facility_type')):
            value = self.request.query_params.get(param)
            if value:
                qs = qs.filter(**{field: value})
        is_active = self.request.query_params.get('is_active')
        if is_active is not None and is_staff_role(user):
            qs = qs.filter(is_active=is_active.lower() == 'true')
        return qs

    def _require_manager(self, hotel):
        if not can_manage_hotel(self.request.user, hotel, allow_front_desk=False):
            raise PermissionDenied('Manager or administrator access required.')

    def perform_create(self, serializer):
        self._require_manager(serializer.validated_data['hotel'])
        facility = serializer.save()
        log_event(
            self.request, action='facility_create', target=facility,
            hotel=facility.hotel,
            description=f'Facility {facility.name} created',
        )

    def perform_update(self, serializer):
        self._require_manager(serializer.instance.hotel)
        serializer.save()

    def perform_destroy(self, instance):
        self._require_manager(instance.hotel)
        instance.delete()


class FacilityBookingViewSet(viewsets.ModelViewSet):
    serializer_class = FacilityBookingSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        qs = FacilityBooking.objects.select_related(
            'facility', 'hotel', 'booking', 'guest', 'created_by'
        )
        if is_staff_role(user):
            qs = qs.filter(hotel__in=accessible_hotels(user))
        else:
            from django.db.models import Q
            qs = qs.filter(Q(guest=user) | Q(booking__user=user)).distinct()
        for param, field in (
            ('hotel', 'hotel_id'), ('facility', 'facility_id'),
            ('booking', 'booking_id'), ('status', 'status'),
            ('payment_status', 'payment_status'), ('facility_type', 'facility__facility_type'),
        ):
            value = self.request.query_params.get(param)
            if value:
                qs = qs.filter(**{field: value})
        return qs

    def create(self, request, *args, **kwargs):
        serializer = FacilityBookingCreateSerializer(
            data=request.data, context=self.get_serializer_context()
        )
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            facility_booking = FacilityBookingService.create_booking(
                facility=data['facility_obj'],
                start_time=data['start_time'],
                end_time=data.get('end_time'),
                booking=data.get('booking_obj'),
                guest=(data.get('booking_obj').user if data.get('booking_obj') else request.user),
                user=request.user,
                participants=data.get('participants', 1),
                notes=data.get('notes', ''),
            )
        except ValueError as exc:
            raise ValidationError({'detail': str(exc)})
        log_event(
            request, action='facility_booking_create', target=facility_booking,
            hotel=facility_booking.hotel,
            description=(
                f'Facility booking {facility_booking.booking_reference} created '
                f'for {facility_booking.facility.name}'
            ),
            metadata={'total_price': str(facility_booking.total_price)},
        )
        return Response(
            FacilityBookingSerializer(facility_booking).data,
            status=status.HTTP_201_CREATED,
        )

    def update(self, request, *args, **kwargs):
        raise PermissionDenied('Use the status endpoints to manage facility bookings.')

    def partial_update(self, request, *args, **kwargs):
        return self.update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        facility_booking = self.get_object()
        if not is_staff_role(request.user) or not can_manage_hotel(
            request.user, facility_booking.hotel, allow_front_desk=False
        ):
            raise PermissionDenied('Only managers can delete facility bookings.')
        if facility_booking.payment_status in ('charged_to_room', 'paid'):
            raise ValidationError({'detail': 'Charged/paid bookings cannot be deleted.'})
        facility_booking.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    def _require_staff_access(self, booking_obj):
        if not is_staff_role(self.request.user) or not can_manage_hotel(
            self.request.user, booking_obj.hotel
        ):
            raise PermissionDenied('You do not have permission for this hotel.')

    def _transition(self, request, new_status, *, notes=''):
        facility_booking = self.get_object()
        self._require_staff_access(facility_booking)
        old_status = facility_booking.status
        try:
            facility_booking = FacilityBookingService.update_status(
                facility_booking, new_status, user=request.user, notes=notes,
            )
        except ValueError as exc:
            raise ValidationError({'status': str(exc)})
        log_event(
            request, action='facility_booking_status', target=facility_booking,
            hotel=facility_booking.hotel,
            description=(
                f'Facility booking {facility_booking.booking_reference}: '
                f'{old_status} -> {new_status}'
            ),
            metadata={'from': old_status, 'to': new_status},
        )
        return Response(FacilityBookingSerializer(facility_booking).data)

    @action(detail=True, methods=['post'])
    def confirm(self, request, pk=None):
        return self._transition(request, 'confirmed')

    @action(detail=True, methods=['post'])
    def complete(self, request, pk=None):
        return self._transition(request, 'completed', notes=str(request.data.get('notes', '') or ''))

    @action(detail=True, methods=['post'])
    def no_show(self, request, pk=None):
        return self._transition(request, 'no_show')

    @action(detail=True, methods=['post'])
    def cancel(self, request, pk=None):
        facility_booking = self.get_object()
        if is_staff_role(request.user):
            self._require_staff_access(facility_booking)
        else:
            if facility_booking.guest_id != request.user.id and (
                facility_booking.booking and facility_booking.booking.user_id != request.user.id
            ):
                raise PermissionDenied('You cannot cancel this booking.')
            if facility_booking.status not in ('pending', 'confirmed'):
                raise ValidationError({'status': 'This facility booking can no longer be cancelled.'})
            if facility_booking.payment_status != 'unpaid':
                raise PermissionDenied('Charged or paid bookings must be cancelled by staff.')
        old_status = facility_booking.status
        try:
            facility_booking = FacilityBookingService.update_status(
                facility_booking, 'cancelled', user=request.user,
                notes=str(request.data.get('reason', '') or ''),
            )
        except ValueError as exc:
            raise ValidationError({'status': str(exc)})
        log_event(
            request, action='facility_booking_cancel', target=facility_booking,
            hotel=facility_booking.hotel,
            description=(
                f'Facility booking {facility_booking.booking_reference} cancelled '
                f'({old_status} -> cancelled)'
            ),
        )
        return Response(FacilityBookingSerializer(facility_booking).data)

    @action(detail=True, methods=['post'])
    def charge_to_booking(self, request, pk=None):
        facility_booking = self.get_object()
        self._require_staff_access(facility_booking)
        try:
            facility_booking = FacilityBookingService.charge_to_room(
                facility_booking, user=request.user
            )
        except ValueError as exc:
            raise ValidationError({'detail': str(exc)})
        log_event(
            request, action='facility_booking_charge', target=facility_booking,
            hotel=facility_booking.hotel,
            description=(
                f'Facility booking {facility_booking.booking_reference} charged '
                f'to room ({facility_booking.total_price})'
            ),
        )
        return Response(FacilityBookingSerializer(facility_booking).data)

    @action(detail=False, methods=['get'])
    def availability(self, request):
        from datetime import datetime, timedelta
        from django.utils import timezone
        from django.utils.dateparse import parse_datetime

        facility_id = request.query_params.get('facility')
        start_raw = request.query_params.get('start')
        if not facility_id or not start_raw:
            raise ValidationError({'detail': 'facility and start query parameters are required.'})
        try:
            facility = Facility.objects.get(pk=facility_id, is_active=True)
        except (Facility.DoesNotExist, ValueError, TypeError):
            raise ValidationError({'facility': 'Facility not found.'})
        if not is_staff_role(request.user) and not _guest_visible_hotels(
            request.user
        ).filter(id=facility.hotel_id).exists():
            raise PermissionDenied('You do not have access to this facility.')
        start = parse_datetime(start_raw)
        if start is None:
            raise ValidationError({'start': 'Invalid ISO datetime.'})
        if timezone.is_naive(start):
            start = timezone.make_aware(start, timezone.get_current_timezone())
        end_raw = request.query_params.get('end')
        end = parse_datetime(end_raw) if end_raw else start + timedelta(
            minutes=facility.duration_minutes
        )
        if end is None:
            raise ValidationError({'end': 'Invalid ISO datetime.'})
        if timezone.is_naive(end):
            end = timezone.make_aware(end, timezone.get_current_timezone())
        if end <= start:
            raise ValidationError({'end': 'End must be after start.'})
        overlapping = FacilityBooking.objects.filter(
            facility=facility, status__in=['pending', 'confirmed'],
            start_time__lt=end, end_time__gt=start,
        )
        used = sum(item.participants for item in overlapping)
        remaining = max(facility.capacity - used, 0)
        return Response({
            'facility': facility.id,
            'start_time': start,
            'end_time': end,
            'capacity': facility.capacity,
            'reserved': used,
            'remaining_capacity': remaining,
            'available': remaining > 0,
            'price': str(facility.calculate_price(max(remaining, 1))),
        })


# ============== Laundry Service ==============

class LaundryItemPriceViewSet(viewsets.ModelViewSet):
    serializer_class = LaundryItemPriceSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        if is_staff_role(user):
            qs = LaundryItemPrice.objects.filter(hotel__in=accessible_hotels(user))
        else:
            qs = LaundryItemPrice.objects.filter(
                hotel__in=_guest_visible_hotels(user), is_active=True
            )
        qs = qs.select_related('hotel')
        hotel_id = self.request.query_params.get('hotel')
        if hotel_id:
            qs = qs.filter(hotel_id=hotel_id)
        return qs

    def _require_manager(self, hotel):
        if not can_manage_hotel(self.request.user, hotel, allow_front_desk=False):
            raise PermissionDenied('Manager or administrator access required.')

    def perform_create(self, serializer):
        self._require_manager(serializer.validated_data['hotel'])
        serializer.save()

    def perform_update(self, serializer):
        self._require_manager(serializer.instance.hotel)
        serializer.save()

    def perform_destroy(self, instance):
        self._require_manager(instance.hotel)
        instance.delete()


class LaundryOrderViewSet(viewsets.ModelViewSet):
    serializer_class = LaundryOrderSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        qs = LaundryOrder.objects.select_related(
            'hotel', 'booking', 'guest', 'created_by'
        ).prefetch_related('items')
        if is_staff_role(user):
            qs = qs.filter(hotel__in=accessible_hotels(user))
        else:
            from django.db.models import Q
            qs = qs.filter(Q(guest=user) | Q(booking__user=user)).distinct()
        for param, field in (
            ('hotel', 'hotel_id'), ('booking', 'booking_id'),
            ('status', 'status'), ('payment_status', 'payment_status'),
            ('express', 'express'),
        ):
            value = self.request.query_params.get(param)
            if value:
                if field == 'express':
                    value = value.lower() == 'true'
                qs = qs.filter(**{field: value})
        return qs

    def create(self, request, *args, **kwargs):
        serializer = LaundryOrderCreateSerializer(
            data=request.data, context=self.get_serializer_context()
        )
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            order = LaundryService.create_order(
                hotel=data['hotel_obj'],
                items=data['prepared_items'],
                pickup_at=data['pickup_at'],
                delivery_at=data['delivery_at'],
                booking=data.get('booking_obj'),
                guest=(data.get('booking_obj').user if data.get('booking_obj') else request.user),
                user=request.user,
                express=data.get('express', False),
                notes=data.get('notes', ''),
            )
        except ValueError as exc:
            raise ValidationError({'detail': str(exc)})
        log_event(
            request, action='laundry_order_create', target=order, hotel=order.hotel,
            description=(
                f'Laundry order {order.request_reference} created '
                f'({order.total_price})'
            ),
            metadata={'total_price': str(order.total_price)},
        )
        return Response(
            LaundryOrderSerializer(order).data, status=status.HTTP_201_CREATED
        )

    def update(self, request, *args, **kwargs):
        raise PermissionDenied('Use the status endpoints to manage laundry orders.')

    def partial_update(self, request, *args, **kwargs):
        return self.update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        order = self.get_object()
        if not is_staff_role(request.user) or not can_manage_hotel(
            request.user, order.hotel, allow_front_desk=False
        ):
            raise PermissionDenied('Only managers can delete laundry orders.')
        if order.payment_status in ('charged_to_room', 'paid'):
            raise ValidationError({'detail': 'Charged/paid laundry orders cannot be deleted.'})
        order.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    def _require_staff_access(self, order):
        if not is_staff_role(self.request.user) or not can_manage_hotel(
            self.request.user, order.hotel
        ):
            raise PermissionDenied('You do not have permission for this hotel.')

    @action(detail=True, methods=['post'])
    def update_status(self, request, pk=None):
        order = self.get_object()
        self._require_staff_access(order)
        new_status = request.data.get('status')
        if new_status not in dict(LaundryOrder.STATUS_CHOICES):
            raise ValidationError({'status': 'Invalid laundry order status.'})
        old_status = order.status
        try:
            order = LaundryService.update_status(
                order, new_status, user=request.user,
                notes=str(request.data.get('notes', '') or ''),
            )
        except ValueError as exc:
            raise ValidationError({'status': str(exc)})
        log_event(
            request, action='laundry_order_status', target=order, hotel=order.hotel,
            description=f'Laundry order {order.request_reference}: {old_status} -> {new_status}',
            metadata={'from': old_status, 'to': new_status},
        )
        return Response(LaundryOrderSerializer(order).data)

    @action(detail=True, methods=['post'])
    def cancel(self, request, pk=None):
        order = self.get_object()
        if is_staff_role(request.user):
            self._require_staff_access(order)
        else:
            if order.guest_id != request.user.id and (
                order.booking and order.booking.user_id != request.user.id
            ):
                raise PermissionDenied('You cannot cancel this laundry order.')
            if order.status not in ('requested', 'picked_up'):
                raise ValidationError({'status': 'This laundry order can no longer be cancelled.'})
            if order.payment_status != 'unpaid':
                raise PermissionDenied('Charged or paid orders must be cancelled by staff.')
        old_status = order.status
        try:
            order = LaundryService.update_status(
                order, 'cancelled', user=request.user,
                notes=str(request.data.get('reason', '') or ''),
            )
        except ValueError as exc:
            raise ValidationError({'status': str(exc)})
        log_event(
            request, action='laundry_order_cancel', target=order, hotel=order.hotel,
            description=f'Laundry order {order.request_reference} cancelled ({old_status})',
        )
        return Response(LaundryOrderSerializer(order).data)

    @action(detail=True, methods=['post'])
    def charge_to_booking(self, request, pk=None):
        order = self.get_object()
        self._require_staff_access(order)
        try:
            order = LaundryService.charge_to_room(order, user=request.user)
        except ValueError as exc:
            raise ValidationError({'detail': str(exc)})
        log_event(
            request, action='laundry_order_charge', target=order, hotel=order.hotel,
            description=f'Laundry order {order.request_reference} charged to room',
        )
        return Response(LaundryOrderSerializer(order).data)
