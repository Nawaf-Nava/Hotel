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


from .models import BuffetBooking, BuffetSession


class BuffetSessionSerializer(serializers.ModelSerializer):
    restaurant_name = serializers.CharField(source='restaurant.name', read_only=True)
    hotel_name = serializers.CharField(source='hotel.name', read_only=True)
    seats_reserved = serializers.IntegerField(read_only=True)
    seats_available = serializers.IntegerField(read_only=True)

    class Meta:
        model = BuffetSession
        fields = [
            'id', 'restaurant', 'restaurant_name', 'hotel', 'hotel_name',
            'name', 'description', 'date', 'start_time', 'end_time',
            'price_per_person', 'currency', 'capacity', 'is_active',
            'seats_reserved', 'seats_available', 'created_at', 'updated_at',
        ]
        read_only_fields = [
            'hotel', 'hotel_name', 'restaurant_name', 'seats_reserved',
            'seats_available', 'created_at', 'updated_at',
        ]

    def validate(self, attrs):
        if self.instance is not None:
            if attrs.get('restaurant') and attrs['restaurant'].id != self.instance.restaurant_id:
                raise serializers.ValidationError(
                    {'restaurant': 'A buffet session cannot change restaurant.'}
                )
            new_capacity = attrs.get('capacity', self.instance.capacity)
            if new_capacity < self.instance.seats_reserved:
                raise serializers.ValidationError({
                    'capacity': 'Capacity cannot be below already reserved seats.'
                })
        capacity = attrs.get('capacity', getattr(self.instance, 'capacity', None))
        if capacity is not None and capacity < 1:
            raise serializers.ValidationError(
                {'capacity': 'Capacity must be at least 1.'}
            )
        start = attrs.get('start_time', getattr(self.instance, 'start_time', None))
        end = attrs.get('end_time', getattr(self.instance, 'end_time', None))
        if start is not None and end is not None and end <= start:
            raise serializers.ValidationError(
                {'end_time': 'End time must be after start time.'}
            )
        price = attrs.get(
            'price_per_person', getattr(self.instance, 'price_per_person', None)
        )
        if price is not None and price < 0:
            raise serializers.ValidationError(
                {'price_per_person': 'Price cannot be negative.'}
            )
        return attrs


class BuffetBookingSerializer(serializers.ModelSerializer):
    session_name = serializers.CharField(source='session.name', read_only=True)
    restaurant_name = serializers.CharField(
        source='session.restaurant.name', read_only=True
    )
    booking_reference = serializers.CharField(
        source='booking.booking_reference', read_only=True, allow_null=True
    )
    guest_name = serializers.CharField(
        source='guest.username', read_only=True, allow_null=True
    )

    class Meta:
        model = BuffetBooking
        fields = [
            'id', 'booking_reference', 'session', 'session_name',
            'restaurant_name', 'hotel', 'booking', 'guest', 'guest_name',
            'guests_count', 'total_price', 'status', 'payment_status',
            'notes', 'created_by', 'created_at', 'updated_at',
            'checked_in_at', 'cancelled_at',
        ]
        read_only_fields = fields


class BuffetBookingCreateSerializer(serializers.Serializer):
    session = serializers.IntegerField()
    booking = serializers.IntegerField(required=False, allow_null=True)
    guests_count = serializers.IntegerField(required=False, min_value=1, max_value=100)
    notes = serializers.CharField(required=False, allow_blank=True, max_length=2000)

    def validate(self, attrs):
        request = self.context['request']
        user = request.user
        from core.permissions import can_manage_hotel, is_staff_role
        from .models import BuffetSession
        from bookings.models import Booking

        try:
            session = BuffetSession.objects.select_related(
                'restaurant', 'hotel'
            ).get(pk=attrs['session'], is_active=True)
        except (BuffetSession.DoesNotExist, ValueError, TypeError):
            raise serializers.ValidationError(
                {'session': 'Buffet session not found or inactive.'}
            )
        if not session.restaurant.is_active:
            raise serializers.ValidationError(
                {'session': 'The buffet restaurant is not active.'}
            )

        booking = None
        if attrs.get('booking'):
            booking = Booking.objects.select_related('hotel', 'user').filter(
                pk=attrs['booking']
            ).first()
            if booking is None:
                raise serializers.ValidationError({'booking': 'Booking not found.'})
            if booking.hotel_id != session.hotel_id:
                raise serializers.ValidationError(
                    {'booking': 'Booking does not belong to this hotel.'}
                )

        if is_staff_role(user):
            if not can_manage_hotel(user, session.hotel):
                raise serializers.ValidationError(
                    {'session': 'You do not have access to this hotel.'}
                )
        else:
            if booking is None or booking.user_id != user.id:
                raise serializers.ValidationError(
                    {'booking': 'An active booking owned by you is required.'}
                )
            if booking.status not in ('confirmed', 'checked_in'):
                raise serializers.ValidationError({'booking': 'Booking is not active.'})
        if booking is not None and booking.status not in ('confirmed', 'checked_in'):
            raise serializers.ValidationError({'booking': 'Booking is not active.'})
        attrs['session_obj'] = session
        attrs['booking_obj'] = booking
        return attrs
