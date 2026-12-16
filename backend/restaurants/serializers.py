from django.db import transaction
from rest_framework import serializers

from .models import (
    Restaurant, MenuCategory, MenuItem, InventoryItem, RestaurantTable,
    RestaurantOrder, RestaurantOrderItem,
)
from core.permissions import is_staff_role
from .services import RestaurantOrderService


class RestaurantSerializer(serializers.ModelSerializer):
    hotel_name = serializers.CharField(source='hotel.name', read_only=True)

    class Meta:
        model = Restaurant
        fields = [
            'id', 'hotel', 'hotel_name', 'name', 'description', 'location',
            'capacity', 'phone', 'opening_time', 'closing_time', 'is_active',
            'created_at', 'updated_at',
        ]
        read_only_fields = ['created_at', 'updated_at']

    def validate_hotel(self, value):
        request = self.context.get('request')
        from core.permissions import can_manage_hotel
        if request and not can_manage_hotel(request.user, value):
            raise serializers.ValidationError('You do not have access to this hotel.')
        return value


class MenuCategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = MenuCategory
        fields = ['id', 'restaurant', 'name', 'description', 'sort_order', 'is_active']

    def validate_restaurant(self, value):
        request = self.context.get('request')
        from core.permissions import can_manage_hotel
        if request and not can_manage_hotel(request.user, value.hotel):
            raise serializers.ValidationError('You do not have access to this restaurant.')
        return value


class MenuItemSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source='category.name', read_only=True, allow_null=True)
    is_low_stock = serializers.BooleanField(read_only=True)

    class Meta:
        model = MenuItem
        fields = [
            'id', 'restaurant', 'category', 'category_name', 'name',
            'description', 'price', 'currency', 'is_available', 'is_active',
            'stock_item', 'stock_quantity', 'low_stock_threshold', 'is_low_stock',
            'preparation_time_minutes', 'dietary_tags', 'created_at', 'updated_at',
        ]
        read_only_fields = ['created_at', 'updated_at']

    def validate(self, attrs):
        request = self.context.get('request')
        from core.permissions import can_manage_hotel
        restaurant = attrs.get('restaurant') or getattr(self.instance, 'restaurant', None)
        if request and restaurant and not can_manage_hotel(request.user, restaurant.hotel):
            raise serializers.ValidationError('You do not have access to this restaurant.')
        category = attrs.get('category', getattr(self.instance, 'category', None))
        if category and restaurant and category.restaurant_id != restaurant.id:
            raise serializers.ValidationError(
                {'category': 'Category must belong to the same restaurant.'}
            )
        if attrs.get('price') is not None and attrs['price'] < 0:
            raise serializers.ValidationError({'price': 'Price cannot be negative.'})
        return attrs


class RestaurantScopedSerializerMixin:
    def validate_restaurant(self, value):
        request = self.context.get('request')
        from core.permissions import can_manage_hotel
        if request and not can_manage_hotel(request.user, value.hotel):
            raise serializers.ValidationError('You do not have access to this restaurant.')
        return value


class InventoryItemSerializer(RestaurantScopedSerializerMixin, serializers.ModelSerializer):
    needs_reorder = serializers.BooleanField(read_only=True)

    class Meta:
        model = InventoryItem
        fields = [
            'id', 'restaurant', 'name', 'unit', 'quantity', 'reorder_level',
            'cost_price', 'needs_reorder', 'updated_at',
        ]
        read_only_fields = ['updated_at']


class RestaurantTableSerializer(RestaurantScopedSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = RestaurantTable
        fields = ['id', 'restaurant', 'number', 'capacity', 'section', 'status', 'is_active']


class RestaurantOrderItemInputSerializer(serializers.Serializer):
    menu_item = serializers.PrimaryKeyRelatedField(
        queryset=MenuItem.objects.select_related('restaurant__hotel')
    )
    quantity = serializers.IntegerField(min_value=1, max_value=100)
    notes = serializers.CharField(required=False, allow_blank=True, max_length=255)


class RestaurantOrderItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = RestaurantOrderItem
        fields = [
            'id', 'menu_item', 'item_name', 'quantity', 'unit_price',
            'total_price', 'notes',
        ]
        read_only_fields = fields


class RestaurantOrderSerializer(serializers.ModelSerializer):
    items = RestaurantOrderItemSerializer(many=True, read_only=True)
    booking_reference = serializers.CharField(source='booking.booking_reference', read_only=True, allow_null=True)
    restaurant_name = serializers.CharField(source='restaurant.name', read_only=True)

    class Meta:
        model = RestaurantOrder
        fields = [
            'id', 'order_reference', 'hotel', 'restaurant', 'restaurant_name',
            'booking', 'booking_reference', 'guest', 'table', 'table_number',
            'room_number', 'order_type', 'status', 'payment_status',
            'total_amount', 'notes', 'created_by', 'served_by', 'processed_by',
            'served_at', 'completed_at', 'items', 'created_at', 'updated_at',
        ]
        read_only_fields = [
            'order_reference', 'hotel', 'guest', 'status', 'payment_status',
            'total_amount', 'created_by', 'served_by', 'processed_by',
            'served_at', 'completed_at', 'created_at', 'updated_at',
        ]


class RestaurantOrderCreateSerializer(serializers.ModelSerializer):
    items = RestaurantOrderItemInputSerializer(many=True)

    class Meta:
        model = RestaurantOrder
        fields = [
            'restaurant', 'booking', 'table', 'order_type', 'notes', 'items',
        ]

    def validate(self, attrs):
        request = self.context['request']
        user = request.user
        restaurant = attrs['restaurant']
        order_type = attrs.get('order_type', 'dine_in')
        booking = attrs.get('booking')
        table = attrs.get('table')

        from core.permissions import can_manage_hotel, is_staff_role
        staff_access = is_staff_role(user) and can_manage_hotel(user, restaurant.hotel)

        if not staff_access:
            # Guests may only place room-service orders for their own booking.
            if order_type != 'room_service':
                raise serializers.ValidationError(
                    {'order_type': 'Guests can only place room_service orders.'}
                )
            if table is not None:
                raise serializers.ValidationError(
                    {'table': 'Guests cannot assign restaurant tables.'}
                )
            if booking is None or booking.user_id != user.id:
                raise serializers.ValidationError(
                    {'booking': 'Room service orders require your own booking.'}
                )
            if booking.status not in ('confirmed', 'checked_in'):
                raise serializers.ValidationError(
                    {'booking': 'Booking is not active.'}
                )
            if booking.hotel_id != restaurant.hotel_id:
                raise serializers.ValidationError(
                    {'restaurant': 'Restaurant does not belong to the booking hotel.'}
                )

        if not restaurant.is_active:
            raise serializers.ValidationError({'restaurant': 'Restaurant is not active.'})
        if order_type not in dict(RestaurantOrder.ORDER_TYPE_CHOICES):
            raise serializers.ValidationError({'order_type': 'Unsupported order type.'})

        if booking and booking.hotel_id != restaurant.hotel_id:
            raise serializers.ValidationError(
                {'booking': 'Booking must belong to the same hotel as the restaurant.'}
            )

        if table:
            if table.restaurant_id != restaurant.id:
                raise serializers.ValidationError(
                    {'table': 'Table does not belong to this restaurant.'}
                )
            if order_type not in ('dine_in', 'pos'):
                raise serializers.ValidationError(
                    {'table': 'Tables are only valid for dine_in or POS orders.'}
                )

        items = attrs.get('items') or []
        if not items:
            raise serializers.ValidationError({'items': 'At least one item is required.'})

        for entry in items:
            menu_item = entry['menu_item']
            if menu_item.restaurant_id != restaurant.id:
                raise serializers.ValidationError(
                    {'items': f'{menu_item.name} does not belong to this restaurant.'}
                )
            if not menu_item.is_active or not menu_item.is_available:
                raise serializers.ValidationError(
                    {'items': f'{menu_item.name} is currently unavailable.'}
                )
            if not menu_item.is_in_stock(entry['quantity']):
                raise serializers.ValidationError(
                    {'items': f'Insufficient stock for {menu_item.name}.'}
                )
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        request = self.context['request']
        items_data = validated_data.pop('items')
        restaurant = validated_data['restaurant']
        table = validated_data.pop('table', None)
        booking = validated_data.get('booking')
        order_type = validated_data.get('order_type', 'dine_in')

        try:
            order = RestaurantOrderService.create_order(
                restaurant=restaurant,
                items=[
                    {
                        'menu_item_id': entry['menu_item'].pk,
                        'quantity': entry['quantity'],
                        'notes': entry.get('notes', ''),
                    }
                    for entry in items_data
                ],
                user=request.user,
                order_type=order_type,
                booking=booking,
                notes=validated_data.get('notes', ''),
                table_number=table.number if table else '',
                guest=(
                    booking.user if booking
                    else (None if is_staff_role(request.user) else request.user)
                ),
            )
        except ValueError as exc:
            raise serializers.ValidationError({'detail': str(exc)})

        if table is not None:
            order.table = table
            order.save(update_fields=['table'])
            table.status = 'occupied'
            table.save(update_fields=['status'])
        return order
