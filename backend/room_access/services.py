"""Smart-lock credential lifecycle and audited event recording."""

from datetime import datetime, time, timedelta

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from core.audit import log_event
from hotels.models import Room
from .models import LockEvent, RoomAccessCredential, SmartLock
from .providers import SmartLockProviderError, get_smart_lock_provider_for, sync_lock


def _ensure_aware(value):
    if value is None:
        return None
    if timezone.is_naive(value):
        return timezone.make_aware(value, timezone.get_current_timezone())
    return value


def _coerce_time(value, fallback):
    if isinstance(value, time):
        return value
    if isinstance(value, str):
        for fmt in ('%H:%M:%S', '%H:%M'):
            try:
                return datetime.strptime(value, fmt).time()
            except ValueError:
                continue
    return fallback


def _default_validity(booking):
    hotel = booking.hotel
    check_in_time = _coerce_time(
        getattr(hotel, 'default_checkin_time', None), time(14, 0)
    )
    check_out_time = _coerce_time(
        getattr(hotel, 'default_checkout_time', None), time(12, 0)
    )
    valid_from = _ensure_aware(datetime.combine(booking.check_in_date, check_in_time))
    valid_until = _ensure_aware(datetime.combine(booking.check_out_date, check_out_time))
    if valid_until <= valid_from:
        valid_until = valid_from + timedelta(days=1)
    return valid_from, valid_until


def _get_or_create_lock(room):
    lock, _ = SmartLock.objects.get_or_create(
        room=room,
        defaults={'hotel': room.hotel, 'provider': 'virtual'},
    )
    return lock


def issue_access_credential(
    *,
    booking,
    room=None,
    actor=None,
    credential_type='pin',
    label='',
    valid_from=None,
    valid_until=None,
    request=None,
):
    """Issue a time-limited credential on the room's smart lock."""
    if credential_type not in dict(RoomAccessCredential.CREDENTIAL_TYPE_CHOICES):
        raise ValidationError({'credential_type': 'Invalid credential type.'})
    if booking.status not in ('confirmed', 'checked_in'):
        raise ValidationError({'booking': 'Access can only be issued for active bookings.'})

    room = room or booking.room
    if room is None:
        raise ValidationError({'room': 'A room must be assigned before issuing access.'})
    if room.hotel_id != booking.hotel_id:
        raise ValidationError({'room': 'Room does not belong to the booking hotel.'})

    default_from, default_until = _default_validity(booking)
    valid_from = _ensure_aware(valid_from) or default_from
    valid_until = _ensure_aware(valid_until) or default_until
    if valid_until <= valid_from:
        raise ValidationError({'valid_until': 'Credential expiry must be after its start.'})

    lock = _get_or_create_lock(room)
    if not lock.is_active:
        raise ValidationError({'room': 'The room lock is disabled.'})
    provider = get_smart_lock_provider_for(lock)

    with transaction.atomic():
        credential = RoomAccessCredential(
            booking=booking,
            room=room,
            hotel=booking.hotel,
            guest=booking.user,
            lock=lock,
            credential_type=credential_type,
            label=label or f'Room {room.room_number} {credential_type}',
            code='',
            valid_from=valid_from,
            valid_until=valid_until,
            issued_by=actor,
        )
        try:
            issued = provider.issue_credential(
                lock=lock,
                credential_type=credential_type,
                valid_from=valid_from,
                valid_until=valid_until,
            ) or {}
        except SmartLockProviderError as exc:
            raise ValidationError({'provider': str(exc)})
        code = str(issued.get('code') or '').strip()
        if not code:
            raise ValidationError({'provider': 'The lock provider returned no credential.'})
        credential.code = code
        credential.provider_ref = str(issued.get('provider_ref') or '')[:200]
        credential.save()

        LockEvent.objects.create(
            lock=lock,
            hotel=lock.hotel,
            room=room,
            credential=credential,
            actor=actor,
            event_type='sync',
            source='system',
            metadata={
                'action': 'credential_issued',
                'credential_type': credential_type,
                'valid_until': valid_until.isoformat(),
            },
        )
        log_event(
            request,
            action='room_access_issue',
            target=credential,
            hotel=booking.hotel,
            description=(
                f'{credential_type} access issued for room {room.room_number} '
                f'booking {booking.booking_reference}'
            ),
            metadata={
                'booking_id': booking.id,
                'room_id': room.id,
                'credential_type': credential_type,
            },
        )
    return credential


def revoke_credential(credential, *, actor=None, reason='', request=None):
    if credential.status != 'active':
        return credential
    lock = credential.lock
    if lock is not None:
        provider = get_smart_lock_provider_for(lock)
        provider.revoke_credential(
            lock=lock, credential=credential, reason=reason,
        )
        LockEvent.objects.create(
            lock=lock,
            hotel=lock.hotel,
            room=credential.room,
            credential=credential,
            actor=actor,
            event_type='sync',
            source='system',
            metadata={'action': 'credential_revoked', 'reason': reason[:200]},
        )
    credential.status = 'revoked'
    credential.revoked_at = timezone.now()
    credential.revoked_by = actor if getattr(actor, 'pk', None) else None
    credential.revoke_reason = (reason or '')[:255]
    credential.save(update_fields=[
        'status', 'revoked_at', 'revoked_by', 'revoke_reason',
    ])
    log_event(
        request,
        action='room_access_revoke',
        target=credential,
        hotel=credential.hotel,
        description=(
            f'Access revoked for room {credential.room.room_number} '
            f'booking {credential.booking.booking_reference}'
        ),
        metadata={'reason': reason[:200]},
    )
    return credential


def revoke_booking_access(booking, *, actor=None, reason='', request=None):
    """Revoke all active credentials for a booking (check-out/cancel/no-show)."""
    credentials = RoomAccessCredential.objects.filter(
        booking=booking, status='active'
    ).select_related('lock', 'room', 'hotel', 'booking')
    revoked = []
    for credential in credentials:
        revoked.append(revoke_credential(
            credential, actor=actor, reason=reason, request=request,
        ))
    return revoked


def issue_access_for_booking_on_checkin(booking, *, actor=None, request=None):
    """Issue the default stay PIN when a guest checks in (idempotent)."""
    if booking.room_id is None:
        return None
    existing = RoomAccessCredential.objects.filter(
        booking=booking,
        room_id=booking.room_id,
        status='active',
        credential_type='pin',
    ).first()
    if existing is not None and existing.valid_until > timezone.now():
        return existing
    return issue_access_credential(
        booking=booking, room=booking.room, actor=actor,
        credential_type='pin', label=f'Room {booking.room.room_number} stay PIN',
        request=request,
    )


def rotate_credential(credential, *, actor=None, request=None):
    """Revoke an active credential and issue a replacement for the same stay."""
    revoke_credential(
        credential, actor=actor, reason='Rotated', request=request,
    )
    return issue_access_credential(
        booking=credential.booking,
        room=credential.room,
        actor=actor,
        credential_type=credential.credential_type,
        label=credential.label,
        valid_from=credential.valid_from,
        valid_until=credential.valid_until,
        request=request,
    )


def record_lock_event(
    *,
    lock,
    event_type,
    source='system',
    actor=None,
    credential=None,
    success=True,
    metadata=None,
    occurred_at=None,
    request=None,
):
    if event_type not in dict(LockEvent.EVENT_TYPE_CHOICES):
        raise ValidationError({'event_type': 'Invalid lock event type.'})
    if source not in dict(LockEvent.SOURCE_CHOICES):
        raise ValidationError({'source': 'Invalid event source.'})
    metadata = dict(metadata or {})
    event = LockEvent.objects.create(
        lock=lock,
        hotel=lock.hotel,
        room=lock.room,
        credential=credential,
        actor=actor if getattr(actor, 'pk', None) else None,
        event_type=event_type,
        source=source,
        success=success,
        occurred_at=occurred_at or timezone.now(),
        metadata=metadata,
    )
    if event_type in ('access_denied', 'tamper', 'battery_low'):
        from core.alerts import raise_security_alert

        severity = 'critical' if event_type == 'tamper' else 'warning'
        titles = {
            'access_denied': 'Smart Lock Access Denied',
            'tamper': 'Smart Lock Tamper Detected',
            'battery_low': 'Smart Lock Battery Low',
        }
        raise_security_alert(
            title=titles[event_type],
            message=(
                f'Lock {lock.device_id} in room {lock.room.room_number} at '
                f'{lock.hotel.name} reported {event.event_type}.'
            ),
            category='lock',
            severity=severity,
            hotel=lock.hotel,
            source='room_access',
            metadata={'lock_id': lock.id, 'event_type': event_type, **metadata},
            actor=actor if getattr(actor, 'pk', None) else None,
            request=request,
        )
    return event


def unlock_lock(*, lock, actor=None, credential=None, request=None):
    provider = get_smart_lock_provider_for(lock)
    try:
        result = provider.unlock(lock=lock, credential=credential, actor=actor) or {}
    except SmartLockProviderError as exc:
        record_lock_event(
            lock=lock, event_type='access_denied', source='staff',
            actor=actor, credential=credential, success=False,
            metadata={'error': str(exc)}, request=request,
        )
        raise ValidationError({'lock': str(exc)})
    record_lock_event(
        lock=lock, event_type='unlock', source='staff' if actor else 'system',
        actor=actor, credential=credential,
        metadata={'unlocked': bool(result.get('unlocked'))}, request=request,
    )
    log_event(
        request,
        action='smart_lock_unlock',
        target=lock,
        hotel=lock.hotel,
        description=f'Remote unlock requested for room {lock.room.room_number}.',
        metadata={'device_id': lock.device_id},
    )
    return result


def sync_room_lock(*, lock, actor=None, request=None):
    try:
        lock = sync_lock(lock)
    except SmartLockProviderError as exc:
        raise ValidationError({'lock': str(exc)})
    record_lock_event(
        lock=lock, event_type='sync', source='system', actor=actor,
        metadata={'status': lock.status, 'battery_level': lock.battery_level},
        request=request,
    )
    return lock
