from django.utils import timezone
from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from core.audit import log_event
from core.permissions import (
    HasModuleRole, accessible_hotels, can_manage_hotel, is_admin, is_manager,
    is_staff_role,
)
from .models import Department, Position, StaffShift
from .serializers import (
    DepartmentSerializer, PositionSerializer, StaffShiftSerializer,
)

ALLOWED_SHIFT_TRANSITIONS = {
    'scheduled': {'checked_in', 'absent', 'cancelled'},
    'checked_in': {'completed'},
    'completed': set(),
    'absent': set(),
    'cancelled': set(),
}


class StaffAdminViewSet(viewsets.ModelViewSet):
    module = 'staff'
    permission_classes = [IsAuthenticated, HasModuleRole]

    def get_queryset(self):
        return self.queryset.model.objects.filter(
            hotel__in=accessible_hotels(self.request.user)
        )

    def _require_manager(self, hotel):
        if not can_manage_hotel(self.request.user, hotel, allow_front_desk=False):
            raise PermissionDenied('Manager access required for this hotel.')

    def perform_create(self, serializer):
        self._require_manager(serializer.validated_data['hotel'])
        serializer.save()

    def perform_update(self, serializer):
        self._require_manager(serializer.instance.hotel)
        serializer.save()

    def perform_destroy(self, instance):
        self._require_manager(instance.hotel)
        instance.delete()


class DepartmentViewSet(StaffAdminViewSet):
    queryset = Department.objects.select_related('hotel')
    serializer_class = DepartmentSerializer

    def get_queryset(self):
        qs = super().get_queryset().select_related('hotel')
        hotel_id = self.request.query_params.get('hotel')
        if hotel_id:
            qs = qs.filter(hotel_id=hotel_id)
        return qs


class PositionViewSet(StaffAdminViewSet):
    queryset = Position.objects.select_related('hotel', 'department')
    serializer_class = PositionSerializer

    def get_queryset(self):
        qs = super().get_queryset().select_related('hotel', 'department')
        for param, field in (('hotel', 'hotel_id'), ('department', 'department_id')):
            value = self.request.query_params.get(param)
            if value:
                qs = qs.filter(**{field: value})
        return qs


class StaffShiftViewSet(viewsets.ModelViewSet):
    serializer_class = StaffShiftSerializer
    module = 'staff'
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        qs = StaffShift.objects.select_related(
            'hotel', 'staff', 'department', 'position'
        )
        if is_admin(user):
            qs = qs.all()
        elif is_manager(user):
            qs = qs.filter(hotel__in=accessible_hotels(user))
        elif is_staff_role(user):
            qs = qs.filter(staff=user)
        else:
            return StaffShift.objects.none()

        for param, field in (
            ('hotel', 'hotel_id'),
            ('staff', 'staff_id'),
            ('status', 'status'),
            ('date', 'shift_date'),
            ('date_from', 'shift_date__gte'),
            ('date_to', 'shift_date__lte'),
        ):
            value = self.request.query_params.get(param)
            if value:
                qs = qs.filter(**{field: value})
        return qs

    def _require_manager(self, hotel=None):
        user = self.request.user
        if not (is_admin(user) or is_manager(user)):
            raise PermissionDenied('Manager access required.')
        if hotel is not None and not can_manage_hotel(user, hotel, allow_front_desk=False):
            raise PermissionDenied('You do not have access to this hotel.')

    def create(self, request, *args, **kwargs):
        self._require_manager()
        hotel = request.data.get('hotel')
        if hotel:
            from hotels.models import Hotel
            try:
                hotel_obj = Hotel.objects.get(pk=hotel)
            except (Hotel.DoesNotExist, ValueError):
                raise ValidationError({'hotel': 'Hotel not found.'})
            self._require_manager(hotel_obj)
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        shift = serializer.save(created_by=request.user)
        log_event(
            request,
            action='shift_create',
            target=shift,
            target_user=shift.staff,
            hotel=shift.hotel,
            description=f'Shift scheduled for {shift.staff.username} on {shift.shift_date}',
        )
        return Response(self.get_serializer(shift).data, status=status.HTTP_201_CREATED)

    def update(self, request, *args, **kwargs):
        shift = self.get_object()
        self._require_manager(shift.hotel)
        allowed = {'department', 'position', 'shift_date', 'start_time', 'end_time', 'notes', 'staff'}
        data = {k: v for k, v in request.data.items() if k in allowed}
        serializer = self.get_serializer(shift, data=data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)

    def partial_update(self, request, *args, **kwargs):
        return self.update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        shift = self.get_object()
        self._require_manager(shift.hotel)
        shift.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    def _can_operate_shift(self, shift, own_only=False):
        user = self.request.user
        if is_admin(user):
            return True
        if is_staff_role(user) and shift.staff_id == user.id:
            return True
        if not own_only and is_manager(user):
            return can_manage_hotel(user, shift.hotel, allow_front_desk=False)
        return False

    @action(detail=True, methods=['post'])
    def check_in(self, request, pk=None):
        shift = self.get_object()
        if not self._can_operate_shift(shift, own_only=True):
            raise PermissionDenied('You can only check in to your own shift.')
        if shift.status != 'scheduled':
            raise ValidationError({'status': 'Only scheduled shifts can be checked in.'})
        shift.status = 'checked_in'
        shift.checked_in_at = timezone.now()
        shift.save(update_fields=['status', 'checked_in_at', 'updated_at'])
        log_event(
            request,
            action='shift_check_in',
            target=shift,
            hotel=shift.hotel,
            description=f'{shift.staff.username} checked in for shift #{shift.id}',
        )
        return Response(self.get_serializer(shift).data)

    @action(detail=True, methods=['post'])
    def check_out(self, request, pk=None):
        shift = self.get_object()
        if not self._can_operate_shift(shift, own_only=True):
            raise PermissionDenied('You can only check out of your own shift.')
        if shift.status != 'checked_in':
            raise ValidationError({'status': 'Only checked-in shifts can be checked out.'})
        shift.status = 'completed'
        shift.checked_out_at = timezone.now()
        shift.save(update_fields=['status', 'checked_out_at', 'updated_at'])
        log_event(
            request,
            action='shift_check_out',
            target=shift,
            hotel=shift.hotel,
            description=f'{shift.staff.username} checked out of shift #{shift.id}',
        )
        return Response(self.get_serializer(shift).data)

    @action(detail=True, methods=['post'])
    def update_status(self, request, pk=None):
        shift = self.get_object()
        self._require_manager(shift.hotel)
        new_status = request.data.get('status')
        if new_status not in dict(StaffShift.STATUS_CHOICES):
            raise ValidationError({'status': 'Invalid status.'})
        if new_status not in ALLOWED_SHIFT_TRANSITIONS.get(shift.status, set()):
            raise ValidationError(
                {'status': f'Cannot change status from {shift.status} to {new_status}.'}
            )
        old_status = shift.status
        shift.status = new_status
        if new_status == 'completed':
            shift.checked_out_at = timezone.now()
        shift.save()
        log_event(
            request,
            action='shift_status',
            target=shift,
            hotel=shift.hotel,
            description=f'Shift #{shift.id}: {old_status} -> {new_status}',
            metadata={'from': old_status, 'to': new_status},
        )
        return Response(self.get_serializer(shift).data)
