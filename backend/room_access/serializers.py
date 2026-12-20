from rest_framework import serializers

from .models import LockEvent, RoomAccessCredential, SmartLock


class SmartLockSerializer(serializers.ModelSerializer):
    room_number = serializers.CharField(source='room.room_number', read_only=True)
    hotel_name = serializers.CharField(source='hotel.name', read_only=True)
    active_credentials = serializers.SerializerMethodField()

    class Meta:
        model = SmartLock
        fields = [
            'id', 'hotel', 'hotel_name', 'room', 'room_number', 'name',
            'device_id', 'provider', 'status', 'battery_level',
            'firmware_version', 'last_synced_at', 'is_active',
            'active_credentials', 'created_at', 'updated_at',
        ]
        read_only_fields = [
            'device_id', 'last_synced_at', 'created_at', 'updated_at',
        ]

    def get_active_credentials(self, obj):
        return obj.credentials.filter(status='active').count()

    def validate(self, attrs):
        room = attrs.get('room') or getattr(self.instance, 'room', None)
        hotel = attrs.get('hotel') or getattr(self.instance, 'hotel', None)
        if room is not None and hotel is not None and room.hotel_id != hotel.id:
            raise serializers.ValidationError(
                {'room': 'Room does not belong to the selected hotel.'}
            )
        if self.instance is not None:
            if attrs.get('room') and attrs['room'].id != self.instance.room_id:
                raise serializers.ValidationError(
                    {'room': 'A lock cannot be moved to a different room.'}
                )
            if attrs.get('hotel') and attrs['hotel'].id != self.instance.hotel_id:
                raise serializers.ValidationError(
                    {'hotel': 'A lock cannot be moved to a different hotel.'}
                )
        return attrs


class RoomAccessCredentialSerializer(serializers.ModelSerializer):
    booking_reference = serializers.CharField(
        source='booking.booking_reference', read_only=True
    )
    room_number = serializers.CharField(source='room.room_number', read_only=True)
    hotel_name = serializers.CharField(source='hotel.name', read_only=True)
    guest_name = serializers.CharField(
        source='guest.username', read_only=True, allow_null=True
    )
    lock_device_id = serializers.CharField(
        source='lock.device_id', read_only=True, allow_null=True
    )
    is_current = serializers.BooleanField(read_only=True)

    class Meta:
        model = RoomAccessCredential
        fields = [
            'id', 'booking', 'booking_reference', 'room', 'room_number',
            'hotel', 'hotel_name', 'guest', 'guest_name', 'lock',
            'lock_device_id', 'credential_type', 'label', 'code',
            'provider_ref', 'valid_from', 'valid_until', 'status',
            'is_current', 'issued_by', 'issued_at', 'revoked_at',
            'revoked_by', 'revoke_reason',
        ]
        read_only_fields = fields


class RoomAccessCredentialCreateSerializer(serializers.Serializer):
    booking = serializers.IntegerField()
    room = serializers.IntegerField(required=False, allow_null=True)
    credential_type = serializers.ChoiceField(
        choices=[choice[0] for choice in RoomAccessCredential.CREDENTIAL_TYPE_CHOICES],
        required=False,
    )
    label = serializers.CharField(max_length=100, required=False, allow_blank=True)
    valid_from = serializers.DateTimeField(required=False, allow_null=True)
    valid_until = serializers.DateTimeField(required=False, allow_null=True)


class LockEventSerializer(serializers.ModelSerializer):
    lock_device_id = serializers.CharField(source='lock.device_id', read_only=True)
    room_number = serializers.CharField(
        source='room.room_number', read_only=True, allow_null=True
    )
    actor_name = serializers.CharField(
        source='actor.username', read_only=True, allow_null=True
    )
    credential_label = serializers.CharField(
        source='credential.label', read_only=True, allow_null=True
    )

    class Meta:
        model = LockEvent
        fields = [
            'id', 'lock', 'lock_device_id', 'hotel', 'room', 'room_number',
            'credential', 'credential_label', 'actor', 'actor_name',
            'event_type', 'source', 'success', 'occurred_at', 'metadata',
            'created_at',
        ]
        read_only_fields = [
            'id', 'lock', 'hotel', 'credential', 'actor', 'success',
            'occurred_at', 'created_at',
        ]


class LockEventCreateSerializer(serializers.Serializer):
    lock = serializers.IntegerField()
    event_type = serializers.ChoiceField(
        choices=[choice[0] for choice in LockEvent.EVENT_TYPE_CHOICES]
    )
    source = serializers.ChoiceField(
        choices=[choice[0] for choice in LockEvent.SOURCE_CHOICES],
        required=False,
    )
    credential = serializers.IntegerField(required=False, allow_null=True)
    success = serializers.BooleanField(required=False)
    metadata = serializers.JSONField(required=False)
    occurred_at = serializers.DateTimeField(required=False, allow_null=True)
