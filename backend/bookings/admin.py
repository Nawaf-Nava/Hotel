# Edited By
# -> Ahmed Looth Adam, UWE ID: 24050761

from django.contrib import admin
from .models import Booking, PromoCode, PromoCodeRedemption

@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = ('id', 'user', 'room_number', 'check_in_date', 'check_out_date', 'status', 'total_price')
    list_filter = ('status', 'check_in_date', 'check_out_date')
    search_fields = ('user__username', 'room_number')

@admin.register(PromoCode)
class PromoCodeAdmin(admin.ModelAdmin):
    list_display = (
        'code', 'hotel', 'discount_type', 'discount_value',
        'is_active', 'starts_at', 'expires_at', 'usage_limit',
    )
    list_filter = ('is_active', 'discount_type', 'hotel')
    search_fields = ('code', 'description')
    readonly_fields = ('created_at', 'updated_at')


@admin.register(PromoCodeRedemption)
class PromoCodeRedemptionAdmin(admin.ModelAdmin):
    list_display = ('code_snapshot', 'booking', 'user', 'subtotal', 'discount_amount', 'created_at')
    list_filter = ('created_at',)
    search_fields = ('code_snapshot', 'booking__booking_reference', 'user__username')
    readonly_fields = (
        'promo', 'booking', 'user', 'code_snapshot',
        'subtotal', 'discount_amount', 'created_at',
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
