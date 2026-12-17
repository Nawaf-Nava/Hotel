"""Transactional room housekeeping and maintenance state transitions."""

from django.db import transaction
from django.db.models import Q
from rest_framework.exceptions import PermissionDenied, ValidationError

from bookings.models import Booking
from core.audit import log_event
from core.permissions import can_manage_hotel, is_admin, is_manager
from hotels.models import Room


ALLOWED_TRANSITIONS = {
    'available': {'cleaning', 'out_of_service'},
    'cleaning': {'available', 'out_of_service'},
    'out_of_service': {'cleaning'},
    # Occupied is controlled exclusively by booking check-in/check-out.
    'occupied': set(),
}


@transaction.atomic
def change_room_status(*, room_id, new_status, actor, request=None, reason=''):
    """Apply a permitted status transition while locking the room row."""
    room = Room.objects.select_for_update().select_related('hotel').get(pk=room_id)

    if not can_manage_hotel(actor, room.hotel):
        raise PermissionDenied('You do not have access to this hotel.')

    if new_status == 'occupied':
        raise ValidationError({
            'status': 'A room becomes occupied only through a successful guest check-in.'
        })

    if new_status not in ALLOWED_TRANSITIONS.get(room.status, set()):
        raise ValidationError({
            'status': f'Invalid room status transition: {room.status} -> {new_status}.'
        })

    privileged_transition = (
        new_status == 'out_of_service' or room.status == 'out_of_service'
    )
    if privileged_transition and not (is_admin(actor) or (
        is_manager(actor) and can_manage_hotel(actor, room.hotel)
    )):
        raise PermissionDenied(
            'Only the hotel manager or an administrator may change maintenance status.'
        )

    if new_status == 'available':
        active_stays = Booking.objects.filter(status='checked_in').filter(
            Q(room=room) |
            Q(booking_rooms__room=room, booking_rooms__is_checked_out=False)
        ).distinct()
        if active_stays.exists():
            raise ValidationError({
                'status': 'A room assigned to an active stay cannot be marked available.'
            })

    previous_status = room.status
    room.status = new_status
    room.is_available = new_status == 'available'
    room.save(update_fields=['status', 'is_available', 'updated_at'])

    log_event(
        request,
        action='room_status_changed',
        target=room,
        hotel=room.hotel,
        description=(
            f'Room {room.room_number} status changed from '
            f'{previous_status} to {new_status}.'
        ),
        metadata={
            'previous_status': previous_status,
            'new_status': new_status,
            'reason': reason[:500],
        },
        severity='warning' if new_status == 'out_of_service' else 'info',
    )
    return room
