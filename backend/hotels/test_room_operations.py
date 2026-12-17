import pytest
from rest_framework.test import APIClient
from django.urls import reverse
from datetime import date, timedelta
from rest_framework.exceptions import ValidationError, PermissionDenied

from bookings.models import Booking
from hotels.models import Hotel, Room
from hotels.services.room_operations import change_room_status
from django.contrib.auth import get_user_model


@pytest.mark.django_db
def test_room_housekeeping_transitions_are_audited_and_sync_availability():
    User = get_user_model()
    hotel = Hotel.objects.create(
        name='Operations Hotel', location='Central', address='Main Road',
        city='Sanaa', country='Yemen'
    )
    manager = User.objects.create_user(
        username='room_manager', email='manager@example.test',
        password='StrongTestPassword123!', role='manager'
    )
    hotel.manager = manager
    hotel.save(update_fields=['manager'])
    room = Room.objects.create(
        hotel=hotel, room_number='R-101', floor=1, status='available'
    )

    updated = change_room_status(
        room_id=room.pk, new_status='cleaning', actor=manager
    )
    assert updated.status == 'cleaning'
    assert updated.is_available is False

    updated = change_room_status(
        room_id=room.pk, new_status='available', actor=manager
    )
    assert updated.status == 'available'
    assert updated.is_available is True


@pytest.mark.django_db
def test_staff_cannot_place_room_out_of_service():
    User = get_user_model()
    hotel = Hotel.objects.create(
        name='Staff Hotel', location='Central', address='Main Road',
        city='Sanaa', country='Yemen'
    )
    staff = User.objects.create_user(
        username='frontdesk_room', email='staff@example.test',
        password='StrongTestPassword123!', role='staff',
        assigned_hotel=hotel
    )
    room = Room.objects.create(hotel=hotel, room_number='R-102', floor=1)

    with pytest.raises(PermissionDenied):
        change_room_status(
            room_id=room.pk, new_status='out_of_service', actor=staff
        )


@pytest.mark.django_db
def test_room_cannot_be_marked_available_while_guest_is_checked_in():
    User = get_user_model()
    hotel = Hotel.objects.create(
        name='Occupied Hotel', location='Central', address='Main Road',
        city='Sanaa', country='Yemen'
    )
    manager = User.objects.create_user(
        username='occupied_manager', email='occupied@example.test',
        password='StrongTestPassword123!', role='manager'
    )
    hotel.manager = manager
    hotel.save(update_fields=['manager'])
    guest = User.objects.create_user(
        username='room_guest', email='guest@example.test',
        password='StrongTestPassword123!', role='guest'
    )
    room = Room.objects.create(hotel=hotel, room_number='R-103', floor=1, status='cleaning')
    Booking.objects.create(
        user=guest, hotel=hotel, room=room,
        check_in_date=date.today(),
        check_out_date=date.today() + timedelta(days=1),
        status='checked_in', guests_count=1, total_price='100.00'
    )

    with pytest.raises(ValidationError):
        change_room_status(
            room_id=room.pk, new_status='available', actor=manager
        )


@pytest.mark.django_db
def test_room_cannot_be_manually_marked_occupied():
    User = get_user_model()
    hotel = Hotel.objects.create(
        name='State Hotel', location='Central', address='Main Road',
        city='Sanaa', country='Yemen'
    )
    manager = User.objects.create_user(
        username='state_manager', email='state@example.test',
        password='StrongTestPassword123!', role='manager'
    )
    hotel.manager = manager
    hotel.save(update_fields=['manager'])
    room = Room.objects.create(hotel=hotel, room_number='R-104', floor=1)

    with pytest.raises(ValidationError):
        change_room_status(
            room_id=room.pk, new_status='occupied', actor=manager
        )



@pytest.mark.django_db
def test_room_status_api_uses_audited_transition_and_blocks_direct_patch():
    User = get_user_model()
    hotel = Hotel.objects.create(
        name='API Operations Hotel', location='Central', address='Main Road',
        city='Sanaa', country='Yemen'
    )
    manager = User.objects.create_user(
        username='api_room_manager', email='api-manager@example.test',
        password='StrongTestPassword123!', role='manager'
    )
    hotel.manager = manager
    hotel.save(update_fields=['manager'])
    room = Room.objects.create(hotel=hotel, room_number='R-105', floor=1)
    client = APIClient()
    client.force_authenticate(user=manager)

    direct_patch = client.patch(
        reverse('room-detail', args=[room.pk]),
        {'status': 'occupied', 'is_available': False},
        format='json',
    )
    assert direct_patch.status_code == 200
    room.refresh_from_db()
    assert room.status == 'available'
    assert room.is_available is True

    response = client.post(
        reverse('room-set-status', args=[room.pk]),
        {'status': 'cleaning', 'reason': 'Scheduled housekeeping'},
        format='json',
    )
    assert response.status_code == 200
    room.refresh_from_db()
    assert room.status == 'cleaning'
    assert room.is_available is False
