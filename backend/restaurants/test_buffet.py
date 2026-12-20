"""Tests for buffet sessions, seat capacity, room charging and access control."""

from datetime import time
from decimal import Decimal

import pytest
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from core.models import AuditLog
from payments.models import BookingServiceCharge
from restaurants.models import BuffetBooking, BuffetSession, Restaurant


@pytest.fixture
def manager_user(create_user, sample_hotel):
    user = create_user(
        username='buffet_manager', email='bm@example.com',
        role='manager', assigned_hotel=sample_hotel,
    )
    sample_hotel.manager = user
    sample_hotel.save(update_fields=['manager'])
    return user


@pytest.fixture
def staff_member(create_user, sample_hotel):
    return create_user(
        username='buffet_staff', email='bs@example.com',
        role='staff', assigned_hotel=sample_hotel,
    )


@pytest.fixture
def restaurant(sample_hotel):
    return Restaurant.objects.create(
        hotel=sample_hotel, name='Buffet Hall', capacity=120,
    )


@pytest.fixture
def buffet_session(restaurant, sample_hotel):
    return BuffetSession.objects.create(
        restaurant=restaurant,
        hotel=sample_hotel,
        name='Friday Seafood Buffet',
        date=timezone.localdate(),
        start_time=time(18, 0),
        end_time=time(22, 0),
        price_per_person=Decimal('35.00'),
        capacity=4,
    )


def _client(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.mark.django_db
class TestBuffetSessions:
    def test_manager_creates_session_and_guest_sees_it(
        self, manager_user, guest_user, sample_booking, restaurant
    ):
        response = _client(manager_user).post(
            reverse('buffet-session-list'),
            {
                'restaurant': restaurant.id,
                'name': 'Sunday Brunch',
                'date': timezone.localdate().isoformat(),
                'start_time': '10:00',
                'end_time': '14:00',
                'price_per_person': '22.50',
                'capacity': 30,
            },
            format='json',
        )
        assert response.status_code == 201, response.data
        session = BuffetSession.objects.get(id=response.data['id'])
        assert session.hotel_id == restaurant.hotel_id
        assert response.data['seats_available'] == 30

        listed = _client(guest_user).get(reverse('buffet-session-list'))
        assert listed.status_code == 200
        assert any(row['id'] == session.id for row in listed.data['results'])

    def test_guest_and_staff_cannot_create_sessions(
        self, guest_user, staff_member, restaurant
    ):
        payload = {
            'restaurant': restaurant.id,
            'name': 'Unauthorized',
            'date': timezone.localdate().isoformat(),
            'start_time': '10:00',
            'end_time': '11:00',
            'price_per_person': '10.00',
            'capacity': 10,
        }
        assert _client(guest_user).post(
            reverse('buffet-session-list'), payload, format='json'
        ).status_code == 403
        assert _client(staff_member).post(
            reverse('buffet-session-list'), payload, format='json'
        ).status_code == 403

    def test_session_validation_rejects_bad_times_and_capacity(
        self, manager_user, restaurant
    ):
        client = _client(manager_user)
        base = {
            'restaurant': restaurant.id,
            'name': 'Bad Times',
            'date': timezone.localdate().isoformat(),
            'price_per_person': '10.00',
            'capacity': 10,
        }
        bad_time = client.post(
            reverse('buffet-session-list'),
            {**base, 'start_time': '12:00', 'end_time': '11:00'},
            format='json',
        )
        assert bad_time.status_code == 400
        zero_cap = client.post(
            reverse('buffet-session-list'),
            {**base, 'start_time': '10:00', 'end_time': '12:00', 'capacity': 0},
            format='json',
        )
        assert zero_cap.status_code == 400
        assert not BuffetSession.objects.exists()


@pytest.mark.django_db
class TestBuffetBookings:
    def test_guest_booking_uses_server_price_and_enforces_capacity(
        self, guest_user, sample_booking, buffet_session
    ):
        client = _client(guest_user)
        response = client.post(
            reverse('buffet-booking-list'),
            {
                'session': buffet_session.id,
                'booking': sample_booking.id,
                'guests_count': 3,
                'notes': 'Window seat',
                'total_price': '1.00',
            },
            format='json',
        )
        assert response.status_code == 201, response.data
        booking = BuffetBooking.objects.get(id=response.data['id'])
        assert booking.total_price == Decimal('105.00')
        assert booking.guest_id == guest_user.id
        assert booking.status == 'reserved'
        assert booking.payment_status == 'unpaid'
        assert booking.booking_id == sample_booking.id

        overflow = client.post(
            reverse('buffet-booking-list'),
            {
                'session': buffet_session.id,
                'booking': sample_booking.id,
                'guests_count': 2,
            },
            format='json',
        )
        assert overflow.status_code == 400
        assert 'seats' in str(overflow.data).lower()

    def test_guest_cannot_book_other_guests_session(
        self, create_user, sample_booking, buffet_session
    ):
        other = create_user(
            username='other_buffet_guest', email='obg@example.com',
            role='guest', email_verified=True,
        )
        response = _client(other).post(
            reverse('buffet-booking-list'),
            {
                'session': buffet_session.id,
                'booking': sample_booking.id,
                'guests_count': 1,
            },
            format='json',
        )
        assert response.status_code == 400
        assert not BuffetBooking.objects.exists()

    def test_complete_charges_room_and_cancel_reverses_charge(
        self, staff_member, guest_user, sample_booking, buffet_session
    ):
        client = _client(guest_user)
        first = client.post(
            reverse('buffet-booking-list'),
            {
                'session': buffet_session.id,
                'booking': sample_booking.id,
                'guests_count': 2,
            },
            format='json',
        )
        assert first.status_code == 201, first.data
        booking_id = first.data['id']
        staff = _client(staff_member)
        for endpoint in ('confirm', 'check_in', 'complete'):
            result = staff.post(
                reverse('buffet-booking-' + endpoint.replace('_', '-'), args=[booking_id]),
                {}, format='json',
            )
            assert result.status_code == 200, result.data
        buffet_booking = BuffetBooking.objects.get(id=booking_id)
        assert buffet_booking.status == 'completed'
        assert buffet_booking.payment_status == 'charged_to_room'
        charge = BookingServiceCharge.objects.get(
            source_type='buffet_booking', source_id=booking_id
        )
        assert charge.total_price == Decimal('70.00')
        assert AuditLog.objects.filter(
            action_type='financial:buffet_booking_charged', success=True
        ).exists()

        # A second booking charged manually can be cancelled and reversed.
        second = client.post(
            reverse('buffet-booking-list'),
            {
                'session': buffet_session.id,
                'booking': sample_booking.id,
                'guests_count': 1,
            },
            format='json',
        )
        second_id = second.data['id']
        charged = staff.post(
            reverse('buffet-booking-charge-to-booking', args=[second_id]),
            {}, format='json',
        )
        assert charged.status_code == 200, charged.data
        cancelled = staff.post(
            reverse('buffet-booking-cancel', args=[second_id]),
            {'reason': 'Guest changed plans'}, format='json',
        )
        assert cancelled.status_code == 200, cancelled.data
        second_obj = BuffetBooking.objects.get(id=second_id)
        assert second_obj.status == 'cancelled'
        assert second_obj.payment_status == 'refunded'
        assert not BookingServiceCharge.objects.filter(
            source_type='buffet_booking', source_id=second_id
        ).exists()

    def test_invalid_transitions_are_rejected(
        self, staff_member, guest_user, sample_booking, buffet_session
    ):
        created = _client(guest_user).post(
            reverse('buffet-booking-list'),
            {
                'session': buffet_session.id,
                'booking': sample_booking.id,
                'guests_count': 1,
            },
            format='json',
        )
        booking_id = created.data['id']
        staff = _client(staff_member)
        skip = staff.post(
            reverse('buffet-booking-complete', args=[booking_id]),
            {}, format='json',
        )
        assert skip.status_code == 400
        cancel = staff.post(
            reverse('buffet-booking-cancel', args=[booking_id]),
            {}, format='json',
        )
        assert cancel.status_code == 200
        after_cancel = staff.post(
            reverse('buffet-booking-confirm', args=[booking_id]),
            {}, format='json',
        )
        assert after_cancel.status_code == 400

    def test_cross_hotel_manager_is_denied(
        self, create_user, guest_user, sample_booking, buffet_session
    ):
        from hotels.models import Hotel

        other_hotel = Hotel.objects.create(
            name='Other Buffet Hotel', location='X', address='1 X',
            city='Y', country='Z', star_rating=3,
        )
        other_manager = create_user(
            username='other_buffet_manager', email='obm@example.com',
            role='manager', assigned_hotel=other_hotel,
        )
        other_hotel.manager = other_manager
        other_hotel.save(update_fields=['manager'])
        response = _client(other_manager).post(
            reverse('buffet-session-list'),
            {
                'restaurant': buffet_session.restaurant_id,
                'name': 'Hijack',
                'date': timezone.localdate().isoformat(),
                'start_time': '10:00',
                'end_time': '11:00',
                'price_per_person': '5.00',
                'capacity': 5,
            },
            format='json',
        )
        assert response.status_code == 403
        assert BuffetSession.objects.count() == 1

        listed = _client(other_manager).get(reverse('buffet-session-list'))
        assert listed.status_code == 200
        assert listed.data['results'] == []
