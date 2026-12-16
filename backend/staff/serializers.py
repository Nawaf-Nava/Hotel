from rest_framework import serializers

from core.permissions import can_manage_hotel, is_staff_role
from .models import Department, Position, StaffShift


class HotelScopedStaffSerializerMixin:
    def validate_hotel(self, value):
        request = self.context.get('request')
        if request and not can_manage_hotel(request.user, value, allow_front_desk=False):
            raise serializers.ValidationError('You do not have access to this hotel.')
        return value


class DepartmentSerializer(HotelScopedStaffSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = Department
        fields = ['id', 'hotel', 'name', 'description', 'is_active', 'created_at', 'updated_at']
        read_only_fields = ['created_at', 'updated_at']


class PositionSerializer(HotelScopedStaffSerializerMixin, serializers.ModelSerializer):
    department_name = serializers.CharField(
        source='department.name', read_only=True, allow_null=True
    )

    class Meta:
        model = Position
        fields = [
            'id', 'hotel', 'department', 'department_name', 'title',
            'description', 'level', 'is_active', 'created_at', 'updated_at',
        ]
        read_only_fields = ['created_at', 'updated_at']

    def validate(self, attrs):
        hotel = attrs.get('hotel') or getattr(self.instance, 'hotel', None)
        department = attrs.get('department') or getattr(self.instance, 'department', None)
        if department and hotel and department.hotel_id != hotel.id:
            raise serializers.ValidationError(
                {'department': 'Department must belong to the same hotel.'}
            )
        return attrs


class StaffShiftSerializer(HotelScopedStaffSerializerMixin, serializers.ModelSerializer):
    staff_name = serializers.CharField(source='staff.username', read_only=True)
    department_name = serializers.CharField(
        source='department.name', read_only=True, allow_null=True
    )
    position_title = serializers.CharField(
        source='position.title', read_only=True, allow_null=True
    )

    class Meta:
        model = StaffShift
        fields = [
            'id', 'hotel', 'staff', 'staff_name', 'department',
            'department_name', 'position', 'position_title', 'shift_date',
            'start_time', 'end_time', 'status', 'notes', 'checked_in_at',
            'checked_out_at', 'created_by', 'created_at', 'updated_at',
        ]
        read_only_fields = [
            'status', 'checked_in_at', 'checked_out_at', 'created_by',
            'created_at', 'updated_at',
        ]

    def validate(self, attrs):
        hotel = attrs.get('hotel') or getattr(self.instance, 'hotel', None)
        staff = attrs.get('staff') or getattr(self.instance, 'staff', None)
        department = attrs.get('department') or getattr(self.instance, 'department', None)
        position = attrs.get('position') or getattr(self.instance, 'position', None)
        shift_date = attrs.get('shift_date') or getattr(self.instance, 'shift_date', None)
        start = attrs.get('start_time') or getattr(self.instance, 'start_time', None)
        end = attrs.get('end_time') or getattr(self.instance, 'end_time', None)

        if staff and not is_staff_role(staff):
            raise serializers.ValidationError({'staff': 'Selected user is not a staff member.'})
        if hotel and staff and staff.assigned_hotel_id and staff.assigned_hotel_id != hotel.id:
            raise serializers.ValidationError(
                {'staff': 'Staff member is assigned to a different hotel.'}
            )
        if department and hotel and department.hotel_id != hotel.id:
            raise serializers.ValidationError(
                {'department': 'Department must belong to the same hotel.'}
            )
        if position and hotel and position.hotel_id != hotel.id:
            raise serializers.ValidationError(
                {'position': 'Position must belong to the same hotel.'}
            )
        if department and position and position.department_id and position.department_id != department.id:
            raise serializers.ValidationError(
                {'position': 'Position does not belong to the selected department.'}
            )
        if start and end and end <= start:
            raise serializers.ValidationError(
                {'end_time': 'End time must be after start time.'}
            )
        if staff and shift_date and start and end:
            overlapping = StaffShift.objects.filter(
                staff=staff,
                shift_date=shift_date,
                start_time__lt=end,
                end_time__gt=start,
            ).exclude(status='cancelled')
            if self.instance:
                overlapping = overlapping.exclude(pk=self.instance.pk)
            if overlapping.exists():
                raise serializers.ValidationError(
                    {'shift_date': 'This shift overlaps an existing shift for the staff member.'}
                )
        return attrs
