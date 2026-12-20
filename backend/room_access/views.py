from django.db import transaction
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from bookings.models import Booking
from core.audit import log_event
from core.permissions import accessible_hotels, can_manage_hotel, is_staff_role
from hotels.models import Room
from .models import LockEvent, RoomAccessCredential, SmartLock
from .serializers import (
    LockEventCreateSerializer, LockEventSerializer,
    RoomAccessCredentialCreateSerializer, RoomAccessCredentialSerializer,
    SmartLockSerializer,
)
from .services import (
    issue_access_credential, record_lock_event, revoke_credential,
    rotate_credential, sync_room_lock, unlock_lock,
)


class SmartLockViewSet(viewsets.ModelViewSet):
    serializer_class = SmartLockSerializer
    permission_classes = [IsAuthenticated]
    module = 'rooms'

    def get_queryset(self):
        user = self.request.user
        if not is_staff_role(user):
            return SmartLock.objects.none()
        qs = SmartLock.objects.select_related('hotel', 'room').filter(
            hotel__in=accessible_hotels(user)
        )
        for param, field in (('hotel', 'hotel_id'), ('room', 'room_id'),
                             ('status', 'status')):
            value = self.request.query_params.get(param)
            if value:
                qs = qs.filter(**{field: value})
        return qs

    def _require_manager(self, hotel):
        if not can_manage_hotel(self.request.user, hotel, allow_front_desk=False):
            raise PermissionDenied('Manager or administrator access required.')

    def perform_create(self, serializer):
        self._require_manager(serializer.validated_data['hotel'])
        serializer.save()

    def perform_update(self, serializer):
        self._require_manager(serializer.instance.hotel)
        serializer.save()

    def perform_destroy(self, instance):
        self._require_manager(instance.hotel)
        instance.delete()

    @action(detail=True, methods=['post'])
    def sync(self, request, pk=None):
        lock = self.get_object()
        self._require_manager(lock.hotel)
        updated = sync_room_lock(lock=lock, actor=request.user, request=request)
        return Response(SmartLockSerializer(updated).data)

    @action(detail=True, methods=['post'])
    def unlock(self, request, pk=None):
        lock = self.get_object()
        if not can_manage_hotel(request.user, lock.hotel):
            raise PermissionDenied('You do not have access to this lock.')
        credential = None
        credential_id = request.data.get('credential')
        if credential_id:
            credential = RoomAccessCredential.objects.filter(
                pk=credential_id, lock=lock
            ).first()
            if credential is None:
                raise ValidationError({'credential': 'Credential not found for this lock.'})
        unlock_lock(lock=lock, actor=request.user, credential=credential, request=request)
        return Response({'detail': 'Unlock command accepted.'})


class RoomAccessCredentialViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = RoomAccessCredentialSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        qs = RoomAccessCredential.objects.select_related(
            'booking', 'room', 'hotel', 'guest', 'lock', 'issued_by', 'revoked_by'
        )
        if is_staff_role(user):
            qs = qs.filter(hotel__in=accessible_hotels(user))
        else:
            qs = qs.filter(booking__user=user)
        for param, field in (
            ('hotel', 'hotel_id'), ('room', 'room_id'), ('booking', 'booking_id'),
            ('status', 'status'), ('credential_type', 'credential_type'),
        ):
            value = self.request.query_params.get(param)
            if value:
                qs = qs.filter(**{field: value})
        return qs

    @action(detail=False, methods=['post'])
    def issue(self, request):
        if not is_staff_role(request.user):
            raise PermissionDenied('Staff access required to issue credentials.')
        serializer = RoomAccessCredentialCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            booking = Booking.objects.select_related('hotel', 'room', 'user').get(
                pk=data['booking']
            )
        except Booking.DoesNotExist:
            raise ValidationError({'booking': 'Booking not found.'})
        if not can_manage_hotel(request.user, booking.hotel):
            raise PermissionDenied('You do not have access to this hotel.')
        room = None
        if data.get('room'):
            try:
                room = Room.objects.get(pk=data['room'], hotel=booking.hotel)
            except Room.DoesNotExist:
                raise ValidationError({'room': 'Room not found in the booking hotel.'})
        credential = issue_access_credential(
            booking=booking,
            room=room,
            actor=request.user,
            credential_type=data.get('credential_type') or 'pin',
            label=data.get('label', ''),
            valid_from=data.get('valid_from'),
            valid_until=data.get('valid_until'),
            request=request,
        )
        return Response(
            RoomAccessCredentialSerializer(credential).data,
            status=status.HTTP_201_CREATED,
        )

    def _require_manage_credential(self, credential, manager_only=False):
        if not is_staff_role(self.request.user) or not can_manage_hotel(
            self.request.user, credential.hotel,
            allow_front_desk=not manager_only,
        ):
            raise PermissionDenied('You do not have permission for this credential.')

    @action(detail=True, methods=['post'])
    def revoke(self, request, pk=None):
        credential = self.get_object()
        self._require_manage_credential(credential)
        if credential.status != 'active':
            raise ValidationError({'status': 'Only active credentials can be revoked.'})
        revoke_credential(
            credential, actor=request.user,
            reason=str(request.data.get('reason', '') or 'Revoked by staff'),
            request=request,
        )
        return Response(RoomAccessCredentialSerializer(credential).data)

    @action(detail=True, methods=['post'])
    def rotate(self, request, pk=None):
        credential = self.get_object()
        self._require_manage_credential(credential)
        if credential.status != 'active':
            raise ValidationError({'status': 'Only active credentials can be rotated.'})
        replacement = rotate_credential(credential, actor=request.user, request=request)
        return Response(
            RoomAccessCredentialSerializer(replacement).data,
            status=status.HTTP_201_CREATED,
        )

    @action(detail=False, methods=['get'])
    def mine(self, request):
        credentials = self.get_queryset().filter(
            booking__user=request.user, status='active'
        )
        return Response(RoomAccessCredentialSerializer(credentials, many=True).data)


class LockEventViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = LockEventSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        if not is_staff_role(user):
            return LockEvent.objects.none()
        qs = LockEvent.objects.select_related(
            'lock', 'hotel', 'room', 'credential', 'actor'
        ).filter(hotel__in=accessible_hotels(user))
        for param, field in (
            ('hotel', 'hotel_id'), ('lock', 'lock_id'), ('room', 'room_id'),
            ('event_type', 'event_type'), ('source', 'source'),
        ):
            value = self.request.query_params.get(param)
            if value:
                qs = qs.filter(**{field: value})
        return qs

    @action(detail=False, methods=['post'])
    def record(self, request):
        if not is_staff_role(request.user):
            raise PermissionDenied('Staff access required.')
        serializer = LockEventCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            lock = SmartLock.objects.select_related('hotel', 'room').get(
                pk=data['lock']
            )
        except SmartLock.DoesNotExist:
            raise ValidationError({'lock': 'Lock not found.'})
        if not can_manage_hotel(request.user, lock.hotel):
            raise PermissionDenied('You do not have access to this lock.')
        credential = None
        if data.get('credential'):
            credential = RoomAccessCredential.objects.filter(
                pk=data['credential'], lock=lock
            ).first()
            if credential is None:
                raise ValidationError({'credential': 'Credential not found for this lock.'})
        event = record_lock_event(
            lock=lock,
            event_type=data['event_type'],
            source=data.get('source') or 'staff',
            actor=request.user,
            credential=credential,
            success=data.get('success', True),
            metadata=data.get('metadata') or {},
            occurred_at=data.get('occurred_at'),
            request=request,
        )
        log_event(
            request,
            action='smart_lock_event',
            target=event,
            hotel=lock.hotel,
            description=f'Lock {lock.device_id} event {event.event_type}',
            metadata={'event_type': event.event_type, 'source': event.source},
        )
        return Response(LockEventSerializer(event).data, status=status.HTTP_201_CREATED)
