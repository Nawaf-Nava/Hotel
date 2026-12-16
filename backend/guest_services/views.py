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
