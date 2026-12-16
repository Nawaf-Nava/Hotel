from django.contrib import admin

from .models import (
    Restaurant, MenuCategory, MenuItem, InventoryItem, RestaurantTable,
    RestaurantOrder, RestaurantOrderItem,
)


class MenuItemInline(admin.TabularInline):
    model = MenuItem
    extra = 0


@admin.register(Restaurant)
class RestaurantAdmin(admin.ModelAdmin):
    list_display = ['name', 'hotel', 'location', 'capacity', 'is_active']
    list_filter = ['is_active', 'hotel']
    search_fields = ['name', 'hotel__name']


@admin.register(MenuCategory)
class MenuCategoryAdmin(admin.ModelAdmin):
    list_display = ['name', 'restaurant', 'sort_order', 'is_active']
    list_filter = ['restaurant', 'is_active']


@admin.register(MenuItem)
class MenuItemAdmin(admin.ModelAdmin):
    list_display = ['name', 'restaurant', 'category', 'price', 'is_available', 'stock_quantity']
    list_filter = ['restaurant', 'category', 'is_available', 'is_active']
    search_fields = ['name']


@admin.register(InventoryItem)
class InventoryItemAdmin(admin.ModelAdmin):
    list_display = ['name', 'restaurant', 'quantity', 'unit', 'reorder_level']
    list_filter = ['restaurant']


@admin.register(RestaurantTable)
class RestaurantTableAdmin(admin.ModelAdmin):
    list_display = ['number', 'restaurant', 'capacity', 'section', 'status']
    list_filter = ['restaurant', 'status']


class RestaurantOrderItemInline(admin.TabularInline):
    model = RestaurantOrderItem
    extra = 0
    readonly_fields = ['menu_item', 'item_name', 'quantity', 'unit_price', 'total_price']


@admin.register(RestaurantOrder)
class RestaurantOrderAdmin(admin.ModelAdmin):
    list_display = ['order_reference', 'restaurant', 'order_type', 'status', 'payment_status', 'total_amount']
    list_filter = ['restaurant', 'status', 'payment_status', 'order_type']
    search_fields = ['order_reference', 'booking__booking_reference']
    inlines = [RestaurantOrderItemInline]
