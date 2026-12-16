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
