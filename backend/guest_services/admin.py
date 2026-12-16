from django.contrib import admin

from .models import ServiceRequest, ServiceRequestStatusLog


class ServiceRequestStatusLogInline(admin.TabularInline):
    model = ServiceRequestStatusLog
    extra = 0
    readonly_fields = ['from_status', 'to_status', 'changed_by', 'notes', 'created_at']


@admin.register(ServiceRequest)
class ServiceRequestAdmin(admin.ModelAdmin):
    list_display = [
        'id', 'service_name', 'hotel', 'status', 'payment_status',
        'total_price', 'assigned_staff',
    ]
    list_filter = ['hotel', 'status', 'payment_status', 'service_type', 'priority']
    search_fields = ['service_name', 'booking__booking_reference']
    inlines = [ServiceRequestStatusLogInline]
