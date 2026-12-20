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
    amount_due = serializers.DecimalField(
        max_digits=10, decimal_places=2, read_only=True
    )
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
            'total_price', 'amount_due', 'subtotal_price', 'discount_amount', 'additional_charges', 'promo_code',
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
    promotion_code = serializers.CharField(write_only=True, required=False, allow_blank=True, max_length=50)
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
        from django.utils import timezone
        if (
            check_in and check_in < timezone.localdate()
            and (self.instance is None or 'check_in_date' in attrs)
        ):
            raise serializers.ValidationError(
                {'check_in_date': 'Check-in date cannot be in the past.'}
            )
        if 'guests_count' in attrs and attrs['guests_count'] < 1:
            raise serializers.ValidationError(
                {'guests_count': 'Guests count must be at least 1.'}
            )
        if self.instance is not None:
            protected_fields = {
                'check_in_date': 'Changing stay dates requires a new availability and price quote.',
                'check_out_date': 'Changing stay dates requires a new availability and price quote.',
                'guests_count': 'Changing guest count requires capacity and price revalidation.',
                'room': 'Room reassignment must be performed through the authorized hotel workflow.',
                'hotel': 'A booking cannot be moved to another hotel through this endpoint.',
                'number_of_rooms': 'Changing room count requires a new availability and price quote.',
                'room_type_requested': 'Changing room type requires a new availability and price quote.',
                'room_type': 'Changing room type requires a new availability and price quote.',
            }
            errors = {}
            for field, message in protected_fields.items():
                if field not in attrs:
                    continue
                current = (
                    getattr(self.instance, 'room_type_requested', None)
                    if field == 'room_type'
                    else getattr(self.instance, field, None)
                )
                requested = attrs[field]
                if field in ('room', 'hotel'):
                    current = getattr(current, 'pk', current)
                    requested = getattr(requested, 'pk', requested)
                if requested != current:
                    errors[field] = message
            for field in ('rooms', 'ancillary_services', 'promotion_code'):
                if field in attrs:
                    errors[field] = (
                        'Room, service and promotion changes require the booking quote workflow.'
                    )
            if errors:
                raise serializers.ValidationError(errors)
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
                promo_code = room_data.get('promo_code')
                if promo_code is not None and (
                    not isinstance(promo_code, str) or len(promo_code) > 50
                ):
                    raise serializers.ValidationError(
                        {'rooms': f'Room {idx + 1}: promo_code must be a string of at most 50 characters.'}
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
        from django.db import transaction
        from hotels.models import Room
        from payments.models import BookingServiceCharge
        from .pricing import calculate_room_stay_price, get_service_charge_details

        room_type = validated_data.pop('room_type', None)
        if room_type:
            validated_data['room_type_requested'] = room_type

        ancillary_services = validated_data.pop('ancillary_services', []) or []
        rooms_data = validated_data.pop('rooms', []) or []
        promotion_code = (validated_data.pop('promotion_code', '') or '').strip()

        check_in = validated_data.get('check_in_date')
        check_out = validated_data.get('check_out_date')
        if not check_in or not check_out or check_out <= check_in:
            raise serializers.ValidationError(
                {'check_out_date': 'Check-out date must be after check-in date.'}
            )

        hotel = validated_data.get('hotel')
        room = validated_data.get('room')
        if room and hotel and room.hotel_id != hotel.id:
            raise serializers.ValidationError(
                {'room': 'Room does not belong to the selected hotel.'}
            )
        if room and not hotel:
            hotel = room.hotel
            validated_data['hotel'] = hotel
        if not hotel:
            raise serializers.ValidationError(
                {'hotel': 'A hotel is required for a booking.'}
            )

        # Normalise single-room bookings into the same room-entry pipeline.
        if not rooms_data:
            if not room:
                raise serializers.ValidationError(
                    {'room': 'A room or rooms list is required.'}
                )
            rooms_data = [{
                'room_id': room.id,
                'guests_count': validated_data.get('guests_count', 1),
                'check_in_date': check_in,
                'check_out_date': check_out,
                'ancillary_services': ancillary_services,
                'special_requests': validated_data.get('special_requests', ''),
                'promo_code': promotion_code,
            }]
            ancillary_services = []
        else:
            validated_data['room'] = None

        with transaction.atomic():
            normalised = []
            assigned_room_ids = set()
            booking_total = 0

            for idx, room_info in enumerate(rooms_data):
                room_id = room_info.get('room_id') or room_info.get('id')
                try:
                    entry_room = Room.objects.select_for_update().select_related('hotel').get(id=room_id)
                except (Room.DoesNotExist, ValueError, TypeError):
                    raise serializers.ValidationError(
                        {'rooms': f'Room {idx + 1}: room not found.'}
                    )

                if entry_room.hotel_id != hotel.id:
                    raise serializers.ValidationError(
                        {'rooms': f'Room {idx + 1}: room does not belong to the selected hotel.'}
                    )
                if not entry_room.is_active or not entry_room.is_available:
                    raise serializers.ValidationError(
                        {'rooms': f'Room {idx + 1}: room is not available.'}
                    )
                if entry_room.id in assigned_room_ids:
                    raise serializers.ValidationError(
                        {'rooms': f'Room {idx + 1}: room selected more than once.'}
                    )

                try:
                    guests_count = int(room_info.get('guests_count', 1))
                except (TypeError, ValueError):
                    raise serializers.ValidationError(
                        {'rooms': f'Room {idx + 1}: invalid guests_count.'}
                    )
                if guests_count < 1:
                    raise serializers.ValidationError(
                        {'rooms': f'Room {idx + 1}: guests_count must be at least 1.'}
                    )
                if entry_room.max_occupancy and guests_count > entry_room.max_occupancy:
                    raise serializers.ValidationError(
                        {'rooms': f'Room {idx + 1}: guest count exceeds room capacity.'}
                    )

                r_check_in = self._parse_date(
                    room_info.get('check_in_date') or check_in, 'check_in_date'
                )
                r_check_out = self._parse_date(
                    room_info.get('check_out_date') or check_out, 'check_out_date'
                )
                if r_check_out <= r_check_in:
                    raise serializers.ValidationError(
                        {'rooms': f'Room {idx + 1}: check-out date must be after check-in date.'}
                    )
                if not entry_room.is_available_for_dates(r_check_in, r_check_out):
                    raise serializers.ValidationError(
                        {'rooms': f'Room {idx + 1}: room is not available for the selected dates.'}
                    )

                try:
                    room_total, avg_nightly = calculate_room_stay_price(
                        entry_room, r_check_in, r_check_out
                    )
                except ValueError as exc:
                    raise serializers.ValidationError({'rooms': str(exc)})

                services = room_info.get('ancillary_services', []) or []
                if not isinstance(services, list):
                    raise serializers.ValidationError(
                        {'rooms': f'Room {idx + 1}: ancillary_services must be a list.'}
                    )
                nights = (r_check_out - r_check_in).days
                service_details = []
                services_total = Decimal('0.00')
                for service_id in services:
                    if service_id not in self.SERVICE_ID_MAP:
                        raise serializers.ValidationError(
                            {'rooms': f'Room {idx + 1}: unsupported ancillary service: {service_id}.'}
                        )
                    details = get_service_charge_details(
                        hotel,
                        self.SERVICE_ID_MAP[service_id],
                        days=nights,
                        persons=guests_count,
                        quantity=1,
                    )
                    if details:
                        service_details.append(details)
                        services_total += Decimal(str(details['total_price']))

                assigned_room_ids.add(entry_room.id)
                normalised.append({
                    'room': entry_room,
                    'guests_count': guests_count,
                    'check_in': r_check_in,
                    'check_out': r_check_out,
                    'room_total': room_total,
                    'avg_nightly': avg_nightly,
                    'services': services,
                    'services_total': services_total,
                    'service_details': service_details,
                    'special_requests': room_info.get('special_requests', '') or '',
                })
                booking_total += room_total + services_total

            validated_data['number_of_rooms'] = len(normalised)
            validated_data['guests_count'] = sum(n['guests_count'] for n in normalised)
            validated_data['subtotal_price'] = booking_total
            validated_data['discount_amount'] = Decimal('0.00')
            validated_data['total_price'] = booking_total
            if not validated_data.get('hotel'):
                validated_data['hotel'] = hotel
            if not validated_data.get('room_type_requested'):
                validated_data['room_type_requested'] = (
                    normalised[0]['room'].room_type_category or ''
                )

            booking = Booking.objects.create(**validated_data)
            code_values = {str(item.get('promo_code', '') or '').strip().upper() for item in rooms_data if str(item.get('promo_code', '') or '').strip()}
            if promotion_code:
                code_values.add(promotion_code.upper())
            if len(code_values) > 1:
                raise serializers.ValidationError({'promotion_code': 'Use only one promotion code per hotel booking.'})
            selected_code = next(iter(code_values), '')
            if selected_code:
                from .promotions import apply_promotion
                discount = apply_promotion(
                    code=selected_code, hotel=hotel, user=booking.user,
                    booking=booking, subtotal=Decimal(str(booking_total)),
                )
                booking.discount_amount = discount
                booking.promo_code = selected_code
                booking.total_price = Decimal(str(booking_total)) - discount
                booking.save(update_fields=['discount_amount', 'promo_code', 'total_price'])

            for item in normalised:
                BookingRoom.objects.create(
                    booking=booking,
                    room=item['room'],
                    room_type_category=item['room'].room_type_category or '',
                    guests_count=item['guests_count'],
                    check_in_date=item['check_in'],
                    check_out_date=item['check_out'],
                    price_per_night=item['avg_nightly'],
                    total_price=item['room_total'],
                    services_total=item['services_total'],
                    ancillary_services=item['services'],
                    special_requests=item['special_requests'],
                )
                for details in item['service_details']:
                    BookingServiceCharge.objects.create(
                        booking=booking,
                        service=details['service'],
                        service_name=details['service_name'],
                        quantity=details['quantity'],
                        persons=details['persons'],
                        days=details['days'],
                        unit_price=details['unit_price'],
                        total_price=details['total_price'],
                        source_type='booking_selection',
                    )

        return booking


class BookingCreateSerializer(serializers.Serializer):
    """Serializer for creating bookings"""
    hotel_id = serializers.IntegerField()
    room_id = serializers.IntegerField()
    check_in_date = serializers.DateField()
    check_out_date = serializers.DateField()
    guests_count = serializers.IntegerField(min_value=1, default=1)
    special_requests = serializers.CharField(required=False, allow_blank=True, default='')
    promo_code = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    guests_info = serializers.ListField(
        child=serializers.DictField(),
        required=False,
        default=list
    )

    def validate(self, data):
        if data['check_out_date'] <= data['check_in_date']:
            raise serializers.ValidationError("Check-out date must be after check-in date")
        return data


class CheckInGuestSerializer(serializers.Serializer):
    """Serializer for guest data during check-in"""
    guest_type = serializers.ChoiceField(choices=['primary', 'additional'], default='primary')
    full_name = serializers.CharField(max_length=200)
    date_of_birth = serializers.DateField()
    nationality = serializers.CharField(max_length=100)
    id_type = serializers.ChoiceField(
        choices=['passport', 'national_id', 'drivers_license', 'other'],
        default='passport'
    )
    id_number = serializers.CharField(max_length=100)
    id_expiry_date = serializers.DateField(required=False, allow_null=True)
    address = serializers.CharField()
    phone = serializers.CharField(max_length=20, required=False, allow_blank=True, default='')
    email = serializers.EmailField(required=False, allow_blank=True, default='')


class CheckInSerializer(serializers.Serializer):
    """Serializer for check-in operations"""
    room_id = serializers.IntegerField(required=True, help_text="ID of the room to assign")
    guests = CheckInGuestSerializer(many=True, required=True, help_text="List of guests checking in")
    notes = serializers.CharField(required=False, allow_blank=True, default='')

    def validate_guests(self, value):
        if not value:
            raise serializers.ValidationError("At least one guest is required for check-in")

        # Ensure there's exactly one primary guest
        primary_guests = [g for g in value if g.get('guest_type') == 'primary']
        if len(primary_guests) != 1:
            raise serializers.ValidationError("Exactly one primary guest is required")

        return value


class CheckOutSerializer(serializers.Serializer):
    """Serializer for check-out operations"""
    notes = serializers.CharField(required=False, allow_blank=True, default='')
    room_condition = serializers.CharField(required=False, allow_blank=True, default='')
    additional_charges = serializers.DecimalField(
        max_digits=10, decimal_places=2,
        required=False, default=0
    )


class RoomReassignmentCreateSerializer(serializers.Serializer):
    """Serializer for creating room reassignments"""
    new_room_id = serializers.IntegerField()
    reason = serializers.CharField()


class CancelBookingSerializer(serializers.Serializer):
    """Serializer for cancelling bookings"""
    reason = serializers.CharField(required=False, allow_blank=True, default='')


class OrderSerializer(serializers.ModelSerializer):
    """Serializer for Order model"""
    user_name = serializers.SerializerMethodField()
    user_email = serializers.CharField(source='user.email', read_only=True)
    booking_count = serializers.ReadOnlyField()
    room_count = serializers.ReadOnlyField()
    bookings = BookingListSerializer(many=True, read_only=True)

    class Meta:
        model = Order
        fields = [
            'id', 'order_reference', 'user', 'user_name', 'user_email',
            'status', 'total_amount', 'booking_count', 'room_count',
            'bookings', 'created_at', 'updated_at'
        ]
        read_only_fields = [
            'order_reference', 'user', 'status', 'total_amount',
            'created_at', 'updated_at'
        ]

    def get_user_name(self, obj):
        return obj.user.get_full_name() or obj.user.username


class OrderCreateSerializer(serializers.Serializer):
    """
    Serializer for creating orders with multiple rooms from different hotels.
    Accepts room TYPE (not specific room ID) - backend assigns specific rooms at booking time.
    Prices are computed on the server; client-supplied prices are ignored.
    """
    rooms = serializers.ListField(
        child=serializers.DictField(),
        min_length=1,
        help_text="List of rooms to book: hotel_id, room_type_category, dates, services"
    )

    SERVICE_TYPES = {'airport_transfer', 'breakfast', 'spa', 'late_checkout'}
    ROOM_TYPES = {'standard', 'deluxe', 'suite', 'penthouse'}

    @staticmethod
    def _parse_date(value, label):
        from datetime import date, datetime

        if isinstance(value, datetime):
            return value.date()
        if isinstance(value, date):
            return value
        try:
            return datetime.strptime(str(value), '%Y-%m-%d').date()
        except (TypeError, ValueError):
            raise serializers.ValidationError(f"{label}: date must be in YYYY-MM-DD format")

    def validate_rooms(self, value):
        """Validate each room in the cart"""
        from hotels.models import Room, Hotel

        for i, room_data in enumerate(value):
            label = f"Room {i+1}"
            if not isinstance(room_data, dict):
                raise serializers.ValidationError(f"{label}: invalid room entry")
            for required in ('hotel_id', 'room_type_category', 'check_in_date', 'check_out_date'):
                if required not in room_data or room_data.get(required) in (None, ''):
                    raise serializers.ValidationError(f"{label}: {required} is required")

            try:
                hotel_id = int(room_data['hotel_id'])
            except (TypeError, ValueError):
                raise serializers.ValidationError(f"{label}: invalid hotel_id")

            try:
                hotel = Hotel.objects.get(id=hotel_id)
            except Hotel.DoesNotExist:
                raise serializers.ValidationError(f"{label}: hotel not found")
            if not hotel.is_active:
                raise serializers.ValidationError(f"{label}: hotel is not accepting bookings")

            room_type = room_data['room_type_category']
            if room_type not in self.ROOM_TYPES:
                raise serializers.ValidationError(f"{label}: invalid room_type_category")

            try:
                guests_count = int(room_data.get('guests_count', 2))
            except (TypeError, ValueError):
                raise serializers.ValidationError(f"{label}: invalid guests_count")
            if guests_count < 1:
                raise serializers.ValidationError(f"{label}: guests_count must be at least 1")

            services = room_data.get('ancillary_services', []) or []
            if not isinstance(services, list):
                raise serializers.ValidationError(f"{label}: ancillary_services must be a list")
            for service_id in services:
                if service_id not in self.SERVICE_TYPES:
                    raise serializers.ValidationError(
                        f"{label}: unsupported ancillary service: {service_id}"
                    )

            if not isinstance(room_data.get('special_requests', ''), str):
                raise serializers.ValidationError(f"{label}: special_requests must be a string")
            promo_code = room_data.get('promo_code', '') or ''
            if not isinstance(promo_code, str) or len(promo_code.strip()) > 50:
                raise serializers.ValidationError(f"{label}: promo_code must be a string of at most 50 characters")

            check_in = self._parse_date(room_data['check_in_date'], label)
            check_out = self._parse_date(room_data['check_out_date'], label)
            from django.utils import timezone
            if check_in < timezone.localdate():
                raise serializers.ValidationError(
                    f"{label}: check-in date cannot be in the past"
                )
            if check_out <= check_in:
                raise serializers.ValidationError(
                    f"{label}: check-out date must be after check-in date"
                )

            # Confirm at least one room of the requested type exists and is
            # active. Exact assignment and locking happen atomically in create().
            has_candidate = any(
                room.is_available_for_dates(check_in, check_out)
                for room in Room.objects.filter(
                    hotel_id=hotel_id,
                    room_type_category=room_type,
                    is_active=True,
                )
            )
            if not has_candidate:
                raise serializers.ValidationError(
                    f"{label}: No available {room_type} rooms at this hotel for the selected dates"
                )

        return value

    def create(self, validated_data):
        from hotels.models import Room, Hotel
        from .pricing import (
            calculate_room_stay_price,
            create_service_charges_for_booking,
        )
        from .promotions import apply_promotion
        from django.db import transaction

        request_user = self.context['request'].user
        user = self.context.get('booking_user') or request_user
        actor_user = request_user
        rooms_data = validated_data['rooms']
        hotel_rooms = {}
        for room_data in rooms_data:
            hotel_id = int(room_data['hotel_id'])
            hotel_rooms.setdefault(hotel_id, {
                'hotel': Hotel.objects.get(id=hotel_id), 'rooms': [],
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
                    order=order, user=user, hotel=hotel,
                    check_in_date=booking_check_in,
                    check_out_date=booking_check_out,
                    guests_count=0, number_of_rooms=len(parsed_rooms),
                    total_price=Decimal('0.00'),
                    subtotal_price=Decimal('0.00'),
                    discount_amount=Decimal('0.00'),
                    status='confirmed', payment_status='pending',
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
                        hotel_id=hotel_id, room_type_category=room_type,
                        is_active=True, status='available',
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
                        booking, services, days=nights,
                        guests=guests_count, added_by=actor_user,
                    )
                    booking_subtotal += room_total + services_total
                    BookingRoom.objects.create(
                        booking=booking, room=available_room,
                        room_type_category=room_type, guests_count=guests_count,
                        check_in_date=check_in, check_out_date=check_out,
                        price_per_night=avg_nightly, total_price=room_total,
                        services_total=services_total, ancillary_services=services,
                        special_requests=data.get('special_requests', '') or '',
                    )

                discount = apply_promotion(
                    code=promo_code, hotel=hotel, user=user,
                    booking=booking, subtotal=booking_subtotal,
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


from .models import PromoCode


class PromoCodeSerializer(serializers.ModelSerializer):
    hotel_name = serializers.CharField(source='hotel.name', read_only=True, allow_null=True)
    discount_type_display = serializers.CharField(
        source='get_discount_type_display', read_only=True
    )
    redemption_count = serializers.SerializerMethodField()

    class Meta:
        model = PromoCode
        fields = [
            'id', 'code', 'description', 'hotel', 'hotel_name',
            'discount_type', 'discount_type_display', 'discount_value',
            'max_discount', 'minimum_booking_amount', 'starts_at', 'expires_at',
            'usage_limit', 'usage_limit_per_user', 'is_active',
            'redemption_count', 'created_at', 'updated_at',
        ]
        read_only_fields = ['created_at', 'updated_at', 'redemption_count']

    def get_redemption_count(self, obj):
        return obj.redemptions.count()

    def validate_code(self, value):
        code = (value or '').strip().upper()
        if not code:
            raise serializers.ValidationError('Promo code is required.')
        qs = PromoCode.objects.filter(code__iexact=code)
        if self.instance is not None:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError('A promotion with this code already exists.')
        return code

    def validate(self, attrs):
        request = self.context.get('request')
        user = getattr(request, 'user', None)
        from core.permissions import can_manage_hotel, is_admin, is_manager
        hotel = attrs.get('hotel', getattr(self.instance, 'hotel', None))
        if user is not None and not is_admin(user):
            if not is_manager(user):
                raise serializers.ValidationError(
                    {'detail': 'Manager or administrator access required.'}
                )
            if hotel is None or not can_manage_hotel(user, hotel):
                raise serializers.ValidationError(
                    {'hotel': 'Managers must select a hotel they manage.'}
                )
            if self.instance is not None and self.instance.hotel_id != hotel.id:
                raise serializers.ValidationError(
                    {'hotel': 'A promotion cannot be moved to another hotel.'}
                )
        discount_type = attrs.get(
            'discount_type', getattr(self.instance, 'discount_type', 'percentage')
        )
        discount_value = attrs.get(
            'discount_value',
            getattr(self.instance, 'discount_value', Decimal('0')),
        )
        if discount_value is not None and discount_value <= 0:
            raise serializers.ValidationError(
                {'discount_value': 'Discount value must be positive.'}
            )
        if discount_type == 'percentage' and discount_value is not None and discount_value > 100:
            raise serializers.ValidationError(
                {'discount_value': 'Percentage discount cannot exceed 100.'}
            )
        starts_at = attrs.get('starts_at', getattr(self.instance, 'starts_at', None))
        expires_at = attrs.get('expires_at', getattr(self.instance, 'expires_at', None))
        if starts_at and expires_at and expires_at <= starts_at:
            raise serializers.ValidationError(
                {'expires_at': 'Expiry must be after the start date.'}
            )
        max_discount = attrs.get(
            'max_discount', getattr(self.instance, 'max_discount', None)
        )
        if max_discount is not None and max_discount <= 0:
            raise serializers.ValidationError(
                {'max_discount': 'Maximum discount must be positive.'}
            )
        return attrs
