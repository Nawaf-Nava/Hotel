from decimal import Decimal

from rest_framework import serializers

from core.permissions import can_manage_hotel, is_staff_role
from .models import ServiceRequest, ServiceRequestStatusLog


class ServiceRequestStatusLogSerializer(serializers.ModelSerializer):
    changed_by_name = serializers.CharField(
        source='changed_by.username', read_only=True, allow_null=True
    )

    class Meta:
        model = ServiceRequestStatusLog
        fields = ['id', 'from_status', 'to_status', 'changed_by', 'changed_by_name', 'notes', 'created_at']
        read_only_fields = fields


class ServiceRequestSerializer(serializers.ModelSerializer):
    booking_reference = serializers.CharField(
        source='booking.booking_reference', read_only=True, allow_null=True
    )
    guest_name = serializers.CharField(
        source='guest.username', read_only=True, allow_null=True
    )
    assigned_staff_name = serializers.CharField(
        source='assigned_staff.username', read_only=True, allow_null=True
    )
    status_logs = ServiceRequestStatusLogSerializer(many=True, read_only=True)

    class Meta:
        model = ServiceRequest
        fields = [
            'id', 'request_reference', 'hotel', 'booking', 'booking_reference',
            'service', 'service_name', 'service_type', 'description', 'guest',
            'guest_name', 'quantity', 'persons', 'days', 'scheduled_for',
            'location', 'notes', 'staff_notes', 'status', 'priority',
            'assigned_staff', 'assigned_staff_name', 'unit_price',
            'total_price', 'payment_status', 'created_by', 'created_at',
            'updated_at', 'completed_at', 'status_logs',
        ]
        read_only_fields = [
            'request_reference', 'service_type', 'guest', 'status',
            'assigned_staff', 'unit_price', 'total_price', 'payment_status',
            'created_by', 'completed_at', 'created_at', 'updated_at',
        ]


class ServiceRequestCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = ServiceRequest
        fields = [
            'hotel', 'booking', 'service', 'service_name', 'quantity',
            'persons', 'days', 'scheduled_for', 'location', 'notes', 'priority',
        ]
        extra_kwargs = {
            'hotel': {'required': False, 'allow_null': True},
            'booking': {'required': False, 'allow_null': True},
            'service': {'required': False, 'allow_null': True},
            'service_name': {'required': False, 'allow_blank': True},
            'quantity': {'required': False, 'min_value': 1, 'max_value': 100},
            'persons': {'required': False, 'min_value': 1, 'max_value': 100},
            'days': {'required': False, 'min_value': 1, 'max_value': 365},
        }

    def validate(self, attrs):
        request = self.context['request']
        user = request.user
        booking = attrs.get('booking')
        service = attrs.get('service')
        hotel = attrs.get('hotel')

        if not is_staff_role(user):
            if booking is None or booking.user_id != user.id:
                raise serializers.ValidationError(
                    {'booking': 'A booking owned by you is required.'}
                )
            if booking.status not in ('confirmed', 'checked_in'):
                raise serializers.ValidationError({'booking': 'Booking is not active.'})
            attrs['hotel'] = booking.hotel
            hotel = booking.hotel
            attrs.pop('priority', None)
        elif hotel is not None and not can_manage_hotel(user, hotel):
            raise serializers.ValidationError({'hotel': 'You do not have access to this hotel.'})

        if booking is not None:
            if hotel is None:
                hotel = booking.hotel
                attrs['hotel'] = hotel
            if booking.hotel_id != hotel.id:
                raise serializers.ValidationError(
                    {'booking': 'Booking does not belong to this hotel.'}
                )

        if service is not None:
            if hotel is None:
                hotel = service.hotel
                attrs['hotel'] = hotel
            if service.hotel_id != hotel.id:
                raise serializers.ValidationError(
                    {'service': 'Service does not belong to this hotel.'}
                )
            if not service.is_active:
                raise serializers.ValidationError({'service': 'Service is not active.'})
            attrs['service_name'] = service.name
            attrs['service_type'] = service.service_type
        else:
            attrs.setdefault('service_name', 'Special request')
            attrs.setdefault('service_type', 'special_request')

        if hotel is None:
            raise serializers.ValidationError({'hotel': 'Hotel is required.'})

        attrs['guest'] = booking.user if booking else user
        attrs['created_by'] = user
        attrs['status'] = 'requested'
        attrs['payment_status'] = 'unpaid'

        try:
            quantity = int(attrs.get('quantity') or 1)
            persons = int(attrs.get('persons') or 1)
            days = int(attrs.get('days') or 1)
        except (TypeError, ValueError):
            raise serializers.ValidationError(
                {'quantity': 'Quantity, persons and days must be integers.'}
            )
        if not (1 <= quantity <= 100):
            raise serializers.ValidationError({'quantity': 'Quantity must be between 1 and 100.'})
        if not (1 <= persons <= 100):
            raise serializers.ValidationError({'persons': 'Persons must be between 1 and 100.'})
        if not (1 <= days <= 365):
            raise serializers.ValidationError({'days': 'Days must be between 1 and 365.'})
        attrs['quantity'], attrs['persons'], attrs['days'] = quantity, persons, days

        if service:
            total = Decimal(str(service.calculate_charge(
                quantity=quantity, days=days, persons=persons
            ))).quantize(Decimal('0.01'))
            attrs['unit_price'] = service.price
            attrs['total_price'] = total
        else:
            attrs['unit_price'] = Decimal('0.00')
            attrs['total_price'] = Decimal('0.00')
        return attrs


from .models import (
    Facility, FacilityBooking, LaundryItemPrice, LaundryOrder, LaundryOrderItem,
)


class FacilitySerializer(serializers.ModelSerializer):
    hotel_name = serializers.CharField(source='hotel.name', read_only=True)

    class Meta:
        model = Facility
        fields = [
            'id', 'hotel', 'hotel_name', 'name', 'facility_type',
            'description', 'location', 'capacity', 'price', 'currency',
            'pricing_type', 'duration_minutes', 'is_active',
            'created_at', 'updated_at',
        ]
        read_only_fields = ['created_at', 'updated_at']


class FacilityBookingSerializer(serializers.ModelSerializer):
    facility_name = serializers.CharField(source='facility.name', read_only=True)
    facility_type = serializers.CharField(source='facility.facility_type', read_only=True)
    booking_reference = serializers.CharField(
        source='booking.booking_reference', read_only=True, allow_null=True
    )
    guest_name = serializers.CharField(
        source='guest.username', read_only=True, allow_null=True
    )

    class Meta:
        model = FacilityBooking
        fields = [
            'id', 'booking_reference', 'facility', 'facility_name',
            'facility_type', 'hotel', 'booking', 'guest', 'guest_name',
            'start_time', 'end_time', 'participants', 'total_price',
            'status', 'payment_status', 'notes', 'created_by',
            'created_at', 'updated_at', 'cancelled_at',
        ]
        read_only_fields = fields


class FacilityBookingCreateSerializer(serializers.Serializer):
    facility = serializers.IntegerField()
    booking = serializers.IntegerField(required=False, allow_null=True)
    start_time = serializers.DateTimeField()
    end_time = serializers.DateTimeField(required=False, allow_null=True)
    participants = serializers.IntegerField(required=False, min_value=1, max_value=100)
    notes = serializers.CharField(required=False, allow_blank=True, max_length=2000)

    def validate(self, attrs):
        request = self.context['request']
        user = request.user
        facility = Facility.objects.select_related('hotel').filter(
            pk=attrs['facility'], is_active=True
        ).first()
        if facility is None:
            raise serializers.ValidationError({'facility': 'Facility not found or inactive.'})
        booking = None
        if attrs.get('booking'):
            from bookings.models import Booking

            booking = Booking.objects.select_related('hotel', 'user').filter(
                pk=attrs['booking']
            ).first()
            if booking is None:
                raise serializers.ValidationError({'booking': 'Booking not found.'})
            if booking.hotel_id != facility.hotel_id:
                raise serializers.ValidationError(
                    {'booking': 'Booking does not belong to this hotel.'}
                )
        if is_staff_role(user):
            if not can_manage_hotel(user, facility.hotel):
                raise serializers.ValidationError(
                    {'facility': 'You do not have access to this hotel.'}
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
        attrs['facility_obj'] = facility
        attrs['booking_obj'] = booking
        return attrs


class LaundryItemPriceSerializer(serializers.ModelSerializer):
    hotel_name = serializers.CharField(source='hotel.name', read_only=True)

    class Meta:
        model = LaundryItemPrice
        fields = [
            'id', 'hotel', 'hotel_name', 'name', 'item_type', 'price',
            'currency', 'is_active', 'created_at', 'updated_at',
        ]
        read_only_fields = ['created_at', 'updated_at']


class LaundryOrderItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = LaundryOrderItem
        fields = [
            'id', 'item', 'item_name', 'quantity', 'unit_price',
            'total_price', 'notes',
        ]
        read_only_fields = fields


class LaundryOrderSerializer(serializers.ModelSerializer):
    items = LaundryOrderItemSerializer(many=True, read_only=True)
    booking_reference = serializers.CharField(
        source='booking.booking_reference', read_only=True, allow_null=True
    )
    guest_name = serializers.CharField(
        source='guest.username', read_only=True, allow_null=True
    )

    class Meta:
        model = LaundryOrder
        fields = [
            'id', 'request_reference', 'hotel', 'booking', 'booking_reference',
            'guest', 'guest_name', 'pickup_at', 'delivery_at', 'express',
            'status', 'payment_status', 'subtotal', 'express_surcharge',
            'total_price', 'notes', 'items', 'created_by', 'created_at',
            'updated_at', 'delivered_at', 'cancelled_at',
        ]
        read_only_fields = fields


class LaundryOrderCreateSerializer(serializers.Serializer):
    hotel = serializers.IntegerField(required=False, allow_null=True)
    booking = serializers.IntegerField(required=False, allow_null=True)
    pickup_at = serializers.DateTimeField()
    delivery_at = serializers.DateTimeField()
    express = serializers.BooleanField(required=False)
    notes = serializers.CharField(required=False, allow_blank=True, max_length=2000)
    items = serializers.ListField(child=serializers.DictField(), allow_empty=False)

    def validate(self, attrs):
        request = self.context['request']
        user = request.user
        from hotels.models import Hotel
        from bookings.models import Booking

        booking = None
        hotel = None
        if attrs.get('booking'):
            booking = Booking.objects.select_related('hotel', 'user').filter(
                pk=attrs['booking']
            ).first()
            if booking is None:
                raise serializers.ValidationError({'booking': 'Booking not found.'})
            hotel = booking.hotel
        if attrs.get('hotel'):
            try:
                requested_hotel = Hotel.objects.get(pk=attrs['hotel'])
            except (Hotel.DoesNotExist, ValueError, TypeError):
                raise serializers.ValidationError({'hotel': 'Hotel not found.'})
            if hotel is not None and requested_hotel.id != hotel.id:
                raise serializers.ValidationError(
                    {'hotel': 'Booking and hotel do not match.'}
                )
            hotel = requested_hotel

        if is_staff_role(user):
            if hotel is None:
                raise serializers.ValidationError({'hotel': 'Hotel or booking is required.'})
            if not can_manage_hotel(user, hotel):
                raise serializers.ValidationError(
                    {'hotel': 'You do not have access to this hotel.'}
                )
        else:
            if booking is None or booking.user_id != user.id:
                raise serializers.ValidationError(
                    {'booking': 'An active booking owned by you is required.'}
                )
            if booking.status not in ('confirmed', 'checked_in'):
                raise serializers.ValidationError({'booking': 'Booking is not active.'})
            hotel = booking.hotel
        if booking is not None and booking.status not in ('confirmed', 'checked_in'):
            raise serializers.ValidationError({'booking': 'Booking is not active.'})

        prepared = []
        for entry in attrs['items']:
            if not isinstance(entry, dict):
                raise serializers.ValidationError({'items': 'Each item must be an object.'})
            raw_item = entry.get('item', entry.get('laundry_item'))
            try:
                item_id = int(raw_item)
            except (TypeError, ValueError):
                raise serializers.ValidationError(
                    {'items': 'Each item must reference a laundry price-list id.'}
                )
            price_item = LaundryItemPrice.objects.filter(
                pk=item_id, hotel=hotel, is_active=True
            ).first()
            if price_item is None:
                raise serializers.ValidationError(
                    {'items': f'Laundry item {item_id} is not available for this hotel.'}
                )
            try:
                quantity = int(entry.get('quantity', 1))
            except (TypeError, ValueError):
                raise serializers.ValidationError(
                    {'items': 'Laundry quantity must be an integer.'}
                )
            if not (1 <= quantity <= 100):
                raise serializers.ValidationError(
                    {'items': 'Laundry quantity must be between 1 and 100.'}
                )
            prepared.append({
                'item': price_item,
                'quantity': quantity,
                'notes': str(entry.get('notes', '') or '')[:255],
            })

        attrs['hotel_obj'] = hotel
        attrs['booking_obj'] = booking
        attrs['prepared_items'] = prepared
        return attrs
