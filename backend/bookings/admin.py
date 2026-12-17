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

    def _can_manage_promotions(self, user):
        return user.is_superuser or getattr(user, 'role', None) == 'manager'

    def get_queryset(self, request):
        queryset = super().get_queryset(request)
        if request.user.is_superuser:
            return queryset
        if getattr(request.user, 'role', None) == 'manager':
            return queryset.filter(hotel__manager=request.user)
        return queryset.none()

    def has_module_permission(self, request):
        return self._can_manage_promotions(request.user)

    def has_view_permission(self, request, obj=None):
        return self._can_manage_promotions(request.user)

    def has_add_permission(self, request):
        return self._can_manage_promotions(request.user)

    def has_change_permission(self, request, obj=None):
        return self._can_manage_promotions(request.user)

    def has_delete_permission(self, request, obj=None):
        # Deactivate a promotion instead of deleting its audit history.
        return request.user.is_superuser

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == 'hotel' and not request.user.is_superuser:
            from hotels.models import Hotel
            kwargs['queryset'] = Hotel.objects.filter(manager=request.user)
            kwargs['required'] = True
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


@admin.register(PromoCodeRedemption)
class PromoCodeRedemptionAdmin(admin.ModelAdmin):
    list_display = ('code_snapshot', 'booking', 'user', 'subtotal', 'discount_amount', 'created_at')
    list_filter = ('created_at',)
    search_fields = ('code_snapshot', 'booking__booking_reference', 'user__username')
    readonly_fields = (
        'promo', 'booking', 'user', 'code_snapshot',
        'subtotal', 'discount_amount', 'created_at',
    )

    def get_queryset(self, request):
        queryset = super().get_queryset(request).select_related('promo', 'booking', 'user')
        if request.user.is_superuser:
            return queryset
        if getattr(request.user, 'role', None) == 'manager':
            return queryset.filter(promo__hotel__manager=request.user)
        return queryset.none()

    def has_module_permission(self, request):
        return request.user.is_superuser or getattr(request.user, 'role', None) == 'manager'

    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser or getattr(request.user, 'role', None) == 'manager'

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
