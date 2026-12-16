# Edited By
# -> Ahmed Looth Adam, UWE ID: 24050761

from decimal import Decimal
from rest_framework import serializers
from .models import Booking, BookingGuest, RoomReassignment, CheckInRecord, BookingRoom, Order


class BookingGuestSerializer(serializers.ModelSerializer):
    """Serializer for booking guests"""
    class Meta:
        model = BookingGuest
        fields = [
            'id', 'booking', 'guest_type', 'full_name', 'email', 'phone',
            'date_of_birth', 'nationality', 'id_type', 'id_number',
            'relationship_to_primary', 'special_requirements',
            'created_at', 'updated_at'
        ]
        read_only_fields = ['created_at', 'updated_at']


class RoomReassignmentSerializer(serializers.ModelSerializer):
    """Serializer for room reassignments"""
    old_room_number = serializers.CharField(source='old_room.room_number', read_only=True, allow_null=True)
    new_room_number = serializers.CharField(source='new_room.room_number', read_only=True, allow_null=True)
    reassigned_by_name = serializers.SerializerMethodField()

    class Meta:
        model = RoomReassignment
        fields = [
            'id', 'booking', 'old_room', 'old_room_number',
            'new_room', 'new_room_number', 'reassigned_by',
            'reassigned_by_name', 'reason', 'reassigned_at'
        ]
        read_only_fields = ['reassigned_at']

    def get_reassigned_by_name(self, obj):
        if obj.reassigned_by:
            return obj.reassigned_by.get_full_name() or obj.reassigned_by.username
        return None


class CheckInRecordSerializer(serializers.ModelSerializer):
    """Serializer for check-in records"""
    verified_by_name = serializers.SerializerMethodField()

    class Meta:
        model = CheckInRecord
        fields = [
            'id', 'booking', 'guest_type', 'full_name', 'date_of_birth',
            'nationality', 'id_type', 'id_number', 'id_expiry_date',
            'address', 'phone', 'email', 'verified_by', 'verified_by_name',
            'verified_at', 'notes'
        ]
        read_only_fields = ['verified_at', 'verified_by']

    def get_verified_by_name(self, obj):
        if obj.verified_by:
            return obj.verified_by.get_full_name() or obj.verified_by.username
        return None


class BookingRoomSerializer(serializers.ModelSerializer):
    """Serializer for rooms in a booking"""
    room_number = serializers.SerializerMethodField()
    room_type_label = serializers.SerializerMethodField()
    room_image = serializers.SerializerMethodField()
    hotel_id = serializers.SerializerMethodField()
    hotel_name = serializers.SerializerMethodField()
    hotel_city = serializers.SerializerMethodField()
    hotel_country = serializers.SerializerMethodField()
    number_of_nights = serializers.ReadOnlyField()
    ancillary_services_display = serializers.SerializerMethodField()

    class Meta:
        model = BookingRoom
        fields = [
            'id', 'room', 'room_number', 'room_type_category', 'room_type_label',
            'room_image', 'hotel_id', 'hotel_name', 'hotel_city', 'hotel_country',
            'guests_count', 'check_in_date', 'check_out_date', 'number_of_nights',
            'price_per_night', 'total_price', 'services_total', 'ancillary_services',
            'ancillary_services_display', 'special_requests', 'is_checked_in',
            'checked_in_at', 'is_checked_out', 'checked_out_at', 'created_at'
        ]
        read_only_fields = ['created_at']

    def get_room_number(self, obj):
        if obj.room:
            return obj.room.room_number
        return None

    def get_hotel_id(self, obj):
        if obj.room and obj.room.hotel:
            return obj.room.hotel.id
        # Fallback to booking's hotel
        if obj.booking and obj.booking.hotel:
            return obj.booking.hotel.id
        return None

    def get_hotel_name(self, obj):
        if obj.room and obj.room.hotel:
            return obj.room.hotel.name
        if obj.booking and obj.booking.hotel:
            return obj.booking.hotel.name
        return None

    def get_hotel_city(self, obj):
        if obj.room and obj.room.hotel:
            return obj.room.hotel.city
        if obj.booking and obj.booking.hotel:
            return obj.booking.hotel.city
        return None

    def get_hotel_country(self, obj):
        if obj.room and obj.room.hotel:
            return obj.room.hotel.country
        if obj.booking and obj.booking.hotel:
            return obj.booking.hotel.country
        return None

    def get_room_type_label(self, obj):
        room_type_labels = {
            'standard': 'Standard Double',
            'deluxe': 'Deluxe King',
            'suite': 'Family Suite',
            'penthouse': 'Penthouse',
        }
        return room_type_labels.get(obj.room_type_category, obj.room_type_category or 'Room')

    def get_room_image(self, obj):
        if obj.room and obj.room.gallery:
            images = obj.room.gallery.images.all()
            if images.exists():
                request = self.context.get('request')
                if request:
                    return request.build_absolute_uri(images.first().image.url)
                return images.first().image.url
        return None

    def get_ancillary_services_display(self, obj):
        """Return human-readable service names"""
        service_labels = {
            'airport_transfer': 'Airport Transfer',
            'breakfast': 'Full English Breakfast',
            'spa': 'Spa Access',
            'late_checkout': 'Late Check-out',
        }
        if not obj.ancillary_services:
            return []
        return [service_labels.get(s, s) for s in obj.ancillary_services]


class BookingRoomCreateSerializer(serializers.Serializer):
    """Serializer for creating a room entry in a multi-room booking"""
    room_id = serializers.IntegerField()
    guests_count = serializers.IntegerField(min_value=1, default=2)
    check_in_date = serializers.DateField(required=False, allow_null=True)
    check_out_date = serializers.DateField(required=False, allow_null=True)
    price_per_night = serializers.DecimalField(max_digits=10, decimal_places=2, required=False)
    ancillary_services = serializers.ListField(
        child=serializers.CharField(),
        required=False,
        default=list
    )
    special_requests = serializers.CharField(required=False, allow_blank=True, default='')


class BookingListSerializer(serializers.ModelSerializer):
    """Serializer for booking list view"""
    user_name = serializers.SerializerMethodField()
    user_profile_picture = serializers.SerializerMethodField()
    hotel_name = serializers.CharField(source='hotel.name', read_only=True, allow_null=True)
    hotel_city = serializers.CharField(source='hotel.city', read_only=True, allow_null=True)
    hotel_country = serializers.CharField(source='hotel.country', read_only=True, allow_null=True)
    room_type = serializers.SerializerMethodField()
    room_type_label = serializers.SerializerMethodField()
    room_image = serializers.SerializerMethodField()
    number_of_nights = serializers.ReadOnlyField()
    cancellation_fee_amount = serializers.SerializerMethodField()
    booking_rooms = BookingRoomSerializer(many=True, read_only=True)

    class Meta:
        model = Booking
        fields = [
            'id', 'booking_reference', 'user', 'user_name', 'user_profile_picture',
            'hotel', 'hotel_name', 'hotel_city', 'hotel_country',
            'room', 'room_number', 'room_type', 'room_type_label', 'room_image',
            'room_type_requested', 'check_in_date', 'check_out_date', 'number_of_nights',
            'guests_count', 'number_of_rooms', 'status', 'payment_status',
            'total_price', 'cancellation_fee_amount', 'booking_rooms', 'created_at'
        ]

    def get_user_name(self, obj):
        return obj.user.get_full_name() or obj.user.username

    def get_user_profile_picture(self, obj):
        """Get user's profile picture URL"""
        if obj.user and obj.user.profile_picture:
            request = self.context.get('request')
            if request:
                return request.build_absolute_uri(obj.user.profile_picture.url)
            return obj.user.profile_picture.url
        return None

    def get_room_type(self, obj):
        # Return room's type if assigned, otherwise return requested type
        if obj.room and hasattr(obj.room, 'room_type_category'):
            return obj.room.room_type_category
        return obj.room_type_requested

    def get_room_type_label(self, obj):
        # Return human-readable room type label
        room_type_labels = {
            'standard': 'Standard Double',
            'deluxe': 'Deluxe King',
            'suite': 'Family Suite',
            'penthouse': 'Penthouse',
        }
        room_type = self.get_room_type(obj)
        return room_type_labels.get(room_type, room_type or 'Room')

    def get_room_image(self, obj):
        # Try to get image from room's gallery first
        if obj.room and obj.room.gallery:
            images = obj.room.gallery.images.all()
            if images.exists():
                request = self.context.get('request')
                if request:
                    return request.build_absolute_uri(images.first().image.url)
                return images.first().image.url
        # Fall back to hotel's gallery
        if obj.hotel:
            from hotels.models import Gallery
            hotel_gallery = Gallery.objects.filter(hotel=obj.hotel, gallery_type='hotel').first()
            if hotel_gallery:
                images = hotel_gallery.images.all()
                if images.exists():
                    request = self.context.get('request')
                    if request:
                        return request.build_absolute_uri(images.first().image.url)
                    return images.first().image.url
        return None

    def get_cancellation_fee_amount(self, obj):
        """Get cancellation fee amount if booking was cancelled"""
        if obj.status == 'cancelled':
            try:
                from payments.models import CancellationFee
                fee = CancellationFee.objects.filter(booking=obj, waived=False).first()
                if fee:
                    return float(fee.fee_amount)
            except Exception:
                pass
        return 0


class ServiceChargeSerializer(serializers.Serializer):
    """Serializer for booking service charges"""
    id = serializers.IntegerField()
    service_name = serializers.CharField()
    quantity = serializers.IntegerField()
    unit_price = serializers.DecimalField(max_digits=10, decimal_places=2)
    total_price = serializers.DecimalField(max_digits=10, decimal_places=2)


class BookingDetailSerializer(serializers.ModelSerializer):
    """Serializer for booking detail view"""
    user_name = serializers.SerializerMethodField()
    user_email = serializers.CharField(source='user.email', read_only=True)
    hotel_name = serializers.CharField(source='hotel.name', read_only=True, allow_null=True)
    room_type = serializers.SerializerMethodField()
    room_view = serializers.CharField(source='room.view.name', read_only=True, allow_null=True)
    number_of_nights = serializers.ReadOnlyField()
    booking_guests = BookingGuestSerializer(many=True, read_only=True)
    booking_rooms = BookingRoomSerializer(many=True, read_only=True)
    room_reassignments = RoomReassignmentSerializer(many=True, read_only=True)
    check_in_records = serializers.SerializerMethodField()
    checked_in_by_name = serializers.SerializerMethodField()
    checked_out_by_name = serializers.SerializerMethodField()
    no_show_by_name = serializers.SerializerMethodField()
    service_charges = serializers.SerializerMethodField()

    class Meta:
        model = Booking
        fields = [
            'id', 'booking_reference', 'user', 'user_name', 'user_email',
            'hotel', 'hotel_name', 'room', 'room_number', 'room_type', 'room_type_requested', 'room_view',
            'check_in_date', 'check_out_date', 'number_of_nights',
            'guests_count', 'actual_guests_checked_in', 'number_of_rooms',
            'status', 'payment_status',
            'total_price', 'subtotal_price', 'discount_amount', 'additional_charges', 'promo_code',
            'special_requests',
            'cancelled_at', 'cancellation_reason',
            'checked_in_at', 'checked_in_by', 'checked_in_by_name', 'check_in_notes',
            'checked_out_at', 'checked_out_by', 'checked_out_by_name', 'check_out_notes', 'room_condition',
            'no_show_at', 'no_show_by', 'no_show_by_name', 'no_show_notes',
            'booking_guests', 'booking_rooms', 'room_reassignments', 'check_in_records', 'service_charges',
            'created_at', 'updated_at'
        ]
        read_only_fields = [
            'created_at', 'updated_at', 'booking_reference',
            'total_price', 'subtotal_price', 'discount_amount', 'promo_code',
        ]

    def get_user_name(self, obj):
        return obj.user.get_full_name() or obj.user.username

    def get_room_type(self, obj):
        # Return room's type if assigned, otherwise return requested type
        if obj.room and hasattr(obj.room, 'room_type_category'):
            return obj.room.room_type_category
        return obj.room_type_requested

    def get_checked_in_by_name(self, obj):
        if obj.checked_in_by:
            return obj.checked_in_by.get_full_name() or obj.checked_in_by.username
        return None

    def get_checked_out_by_name(self, obj):
        if obj.checked_out_by:
            return obj.checked_out_by.get_full_name() or obj.checked_out_by.username
        return None

    def get_no_show_by_name(self, obj):
        if obj.no_show_by:
            return obj.no_show_by.get_full_name() or obj.no_show_by.username
        return None

    def get_check_in_records(self, obj):
        """Get check-in records for this booking"""
        records = obj.check_in_records.all()
        return CheckInRecordSerializer(records, many=True).data

    def get_service_charges(self, obj):
        """Get service charges from the payments app"""
        try:
            from payments.models import BookingServiceCharge
            charges = BookingServiceCharge.objects.filter(booking=obj)
            return ServiceChargeSerializer(charges, many=True).data
        except Exception:
            return []


class BookingSerializer(serializers.ModelSerializer):
    """Default booking serializer for create/update.

    Security-sensitive fields (status, payment status, prices, ownership) are
    read-only. Prices and ancillary service charges are always calculated on
    the server from trusted database pricing rules.
    """
    user = serializers.ReadOnlyField(source='user.username')
    # Accept room_type from frontend and map to room_type_requested
    room_type = serializers.CharField(write_only=True, required=False, allow_blank=True)
    # Ancillary services - list of service IDs from frontend
    ancillary_services = serializers.ListField(
        child=serializers.CharField(),
        write_only=True,
        required=False,
        default=list
    )
    # Multiple rooms support
    rooms = serializers.ListField(
        child=serializers.DictField(),
        write_only=True,
        required=False,
        default=list
    )
    # Include booking_rooms in response
    booking_rooms = BookingRoomSerializer(many=True, read_only=True)

    class Meta:
        model = Booking
        fields = '__all__'
        read_only_fields = [
            'booking_reference', 'order', 'status', 'payment_status',
            'total_price', 'subtotal_price', 'discount_amount', 'promo_code',
            'additional_charges', 'room_number',
            'cancelled_at', 'cancellation_reason',
            'checked_in_at', 'checked_in_by', 'check_in_notes',
            'checked_out_at', 'checked_out_by', 'check_out_notes',
            'room_condition', 'no_show_at', 'no_show_by', 'no_show_notes',
            'created_at', 'updated_at',
        ]
        extra_kwargs = {
            'room': {'required': False, 'allow_null': True},
            'room_number': {'required': False, 'allow_blank': True},
        }

    # Supported ancillary service identifiers (mapped to AncillaryService.service_type)
    SERVICE_ID_MAP = {
        'airport_transfer': 'airport_transfer',
        'breakfast': 'breakfast',
        'spa': 'spa',
        'late_checkout': 'late_checkout',
    }

    @staticmethod
    def _parse_date(value, field_name):
        from datetime import date, datetime

        if isinstance(value, datetime):
            return value.date()
        if isinstance(value, date):
            return value
        try:
            return datetime.strptime(str(value), '%Y-%m-%d').date()
        except (TypeError, ValueError):
            raise serializers.ValidationError(
                {field_name: 'Date must be in YYYY-MM-DD format.'}
            )

    def validate(self, attrs):
        check_in = attrs.get('check_in_date', getattr(self.instance, 'check_in_date', None))
        check_out = attrs.get('check_out_date', getattr(self.instance, 'check_out_date', None))
        if check_in and check_out and check_out <= check_in:
            raise serializers.ValidationError(
                {'check_out_date': 'Check-out date must be after check-in date.'}
            )
        if 'guests_count' in attrs and attrs['guests_count'] < 1:
            raise serializers.ValidationError(
                {'guests_count': 'Guests count must be at least 1.'}
            )
        rooms = attrs.get('rooms')
        if rooms is not None:
            for idx, room_data in enumerate(rooms):
                if not isinstance(room_data, dict):
                    raise serializers.ValidationError(
                        {'rooms': f'Room {idx + 1}: invalid room entry.'}
                    )
                if not (room_data.get('room_id') or room_data.get('id')):
                    raise serializers.ValidationError(
                        {'rooms': f'Room {idx + 1}: room_id is required.'}
                    )
                services = room_data.get('ancillary_services', [])
                if not isinstance(services, list):
                    raise serializers.ValidationError(
                        {'rooms': f'Room {idx + 1}: ancillary_services must be a list.'}
                    )
                for service_id in services:
                    if service_id not in self.SERVICE_ID_MAP:
                        raise serializers.ValidationError(
                            {'rooms': f'Room {idx + 1}: unsupported ancillary service: {service_id}.'}
                        )
        for service_id in attrs.get('ancillary_services', []) or []:
            if service_id not in self.SERVICE_ID_MAP:
                raise serializers.ValidationError(
                    {'ancillary_services': f'Unsupported ancillary service: {service_id}.'}
                )
        return attrs

    def create(self, validated_data):
        from hotels.models import Room, Hotel
        from .pricing import (
            calculate_room_stay_price,
            create_service_charges_for_booking,
        )
        from .promotions import apply_promotion
        from django.db import transaction

        user = self.context['request'].user
        rooms_data = validated_data['rooms']

        hotel_rooms = {}
        for room_data in rooms_data:
            hotel_id = int(room_data['hotel_id'])
            hotel_rooms.setdefault(hotel_id, {
                'hotel': Hotel.objects.get(id=hotel_id),
                'rooms': [],
            })['rooms'].append(room_data)

        with transaction.atomic():
            order = Order.objects.create(user=user, total_amount=Decimal('0.00'))
            total_order_amount = Decimal('0.00')

            for hotel_id, hotel_data in hotel_rooms.items():
                hotel = hotel_data['hotel']
                rooms_list = hotel_data['rooms']
                promo_codes = {
                    str(item.get('promo_code', '') or '').strip().upper()
                    for item in rooms_list
                    if str(item.get('promo_code', '') or '').strip()
                }
                if len(promo_codes) > 1:
                    raise serializers.ValidationError({
                        'promo_code': 'Use one promotion code for all rooms in the same hotel booking.'
                    })
                promo_code = next(iter(promo_codes), '')

                parsed_rooms = []
                for data in rooms_list:
                    check_in = self._parse_date(data['check_in_date'], 'check_in_date')
                    check_out = self._parse_date(data['check_out_date'], 'check_out_date')
                    parsed_rooms.append({
                        'data': data, 'check_in': check_in, 'check_out': check_out,
                    })

                booking_check_in = min(item['check_in'] for item in parsed_rooms)
                booking_check_out = max(item['check_out'] for item in parsed_rooms)
                booking = Booking.objects.create(
                    order=order,
                    user=user,
                    hotel=hotel,
                    check_in_date=booking_check_in,
                    check_out_date=booking_check_out,
                    guests_count=0,
                    number_of_rooms=len(parsed_rooms),
                    total_price=Decimal('0.00'),
                    subtotal_price=Decimal('0.00'),
                    discount_amount=Decimal('0.00'),
                    status='confirmed',
                    payment_status='pending',
                )

                assigned_room_ids = set()
                booking_subtotal = Decimal('0.00')
                total_guests = 0

                for room_info in parsed_rooms:
                    data = room_info['data']
                    check_in = room_info['check_in']
                    check_out = room_info['check_out']
                    room_type = data['room_type_category']
                    guests_count = int(data.get('guests_count', 2))
                    total_guests += guests_count
                    nights = (check_out - check_in).days

                    candidates = Room.objects.select_for_update().filter(
                        hotel_id=hotel_id,
                        room_type_category=room_type,
                        is_active=True,
                        status='available',
                    ).exclude(id__in=assigned_room_ids).order_by('id')

                    available_room = None
                    for candidate in candidates:
                        if candidate.is_available_for_dates(check_in, check_out):
                            available_room = candidate
                            break

                    if not available_room:
                        raise serializers.ValidationError(
                            f"No available {room_type} room found for dates {check_in} to {check_out}"
                        )
                    if guests_count > available_room.max_occupancy:
                        raise serializers.ValidationError(
                            f"Guest count exceeds capacity for {room_type} room"
                        )

                    assigned_room_ids.add(available_room.id)
                    room_total, avg_nightly = calculate_room_stay_price(
                        available_room, check_in, check_out
                    )
                    services = data.get('ancillary_services', []) or []
                    services_total = create_service_charges_for_booking(
                        booking, services, days=nights, guests=guests_count,
                        added_by=user,
                    )
                    booking_subtotal += room_total + services_total

                    BookingRoom.objects.create(
                        booking=booking,
                        room=available_room,
                        room_type_category=room_type,
                        guests_count=guests_count,
                        check_in_date=check_in,
                        check_out_date=check_out,
                        price_per_night=avg_nightly,
                        total_price=room_total,
                        services_total=services_total,
                        ancillary_services=services,
                        special_requests=data.get('special_requests', '') or '',
                    )

                discount = apply_promotion(
                    code=promo_code,
                    hotel=hotel,
                    user=user,
                    booking=booking,
                    subtotal=booking_subtotal,
                ) if promo_code else Decimal('0.00')

                booking.guests_count = total_guests
                booking.subtotal_price = booking_subtotal
                booking.discount_amount = discount
                booking.total_price = booking_subtotal - discount
                booking.promo_code = promo_code
                booking.save(update_fields=[
                    'guests_count', 'subtotal_price', 'discount_amount',
                    'total_price', 'promo_code',
                ])
                total_order_amount += booking.total_price

            order.total_amount = total_order_amount
            order.save(update_fields=['total_amount'])

        return order
