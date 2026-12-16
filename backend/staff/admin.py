from django.contrib import admin

from .models import Department, Position, StaffShift


@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ['name', 'hotel', 'is_active']
    list_filter = ['hotel', 'is_active']


@admin.register(Position)
class PositionAdmin(admin.ModelAdmin):
    list_display = ['title', 'hotel', 'department', 'level', 'is_active']
    list_filter = ['hotel', 'department', 'level']


@admin.register(StaffShift)
class StaffShiftAdmin(admin.ModelAdmin):
    list_display = [
        'staff', 'hotel', 'shift_date', 'start_time', 'end_time', 'status',
    ]
    list_filter = ['hotel', 'status', 'shift_date']
    search_fields = ['staff__username']
