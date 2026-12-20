"""Tests for smart-lock access issuance, revocation, events and alerts."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from bookings.models import Booking
from core.models import SecurityAlert
from room_access.models import LockEvent, RoomAccessCredential, SmartLock
from room_access.providers import SmartLockProvider, SmartLockProviderError


@pytest.fixture
def manager_user(create_user, sample_hotel):
    user = create_user(
        username='lock_manager', email='lm@example.com',
        role='manager', assigned_hotel=sample_hotel,
    )
    sample_hotel.manager = user
    sample_hotel.save(update_fields=['manager'])
    return user


@pytest.fixture
def staff_member(create_user, sample_hotel):
    return create_user(
        username='lock_staff', email='ls@example.com',
        role='staff', assigned_hotel=sample_hotel,
    )


def _client(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.mark.django_db
class TestSmartLockCheckInLifecycle:
    def test_check_in_issues_credential_and_check_out_revokes_it(
        self, staff_member, sample_booking, sample_room
    ):
        client = _client(staff_member)
        response = client.post(
            reverse('booking-check-in', args=[sample_booking.id]),
            {
                'room_id': sample_room.id,
                'guests': [{
                    'guest_type': 'primary',
                    'full_name': 'Jane Guest',
                    'date_of_birth': '1990-01-01',
                    'nationality': 'British',
                    'id_type': 'passport',
                    'id_number': 'P1234567',
                    'address': '1 Test Street',
                }],
            },
            format='json',
        )
        assert response.status_code == 200, response.data
        assert response.data['access_credentials']
        credential = RoomAccessCredential.objects.get(booking=sample_booking)
        assert credential.status == 'active'
        assert credential.credential_type == 'pin'
        assert len(credential.code) == 6 and credential.code.isdigit()
        assert credential.lock is not None
        assert LockEvent.objects.filter(
            lock=credential.lock, credential=credential
        ).exists()

        from payments.models import Payment
        Payment.objects.create(
            booking=sample_booking,
            amount=Decimal(str(sample_booking.amount_due)),
            status='completed',
        )

        checkout = client.post(
            reverse('booking-check-out', args=[sample_booking.id]),
            {'notes': 'All good'},
            format='json',
        )
        assert checkout.status_code == 200, checkout.data
        credential.refresh_from_db()
        assert credential.status == 'revoked'
        assert credential.revoked_at is not None
        assert credential.revoke_reason == 'Guest checked out'

    def test_cancelling_booking_revokes_active_credentials(
        self, staff_member, sample_booking, sample_room
    ):
        from room_access.services import issue_access_credential

        credential = issue_access_credential(
            booking=sample_booking, room=sample_room, actor=staff_member,
        )
        sample_booking.check_in_date = timezone.localdate() + timedelta(days=10)
        sample_booking.check_out_date = sample_booking.check_in_date + timedelta(days=2)
        sample_booking.save(update_fields=['check_in_date', 'check_out_date'])
        response = _client(staff_member).post(
            reverse('booking-cancel', args=[sample_booking.id]),
            {'reason': 'Changed plans'},
            format='json',
        )
        assert response.status_code == 200, response.data
        credential.refresh_from_db()
        assert credential.status == 'revoked'
        assert credential.revoke_reason == 'Booking cancelled'

    def test_guest_can_view_only_own_credentials(
        self, guest_user, sample_booking, sample_room, create_user
    ):
        from room_access.services import issue_access_credential

        own = issue_access_credential(
            booking=sample_booking, room=sample_room, actor=None,
        )
        other_booking = Booking.objects.create(
            user=create_user(
                username='other_guest', email='og@example.com',
                role='guest', email_verified=True,
            ),
            hotel=sample_booking.hotel,
            room=sample_room,
            check_in_date=sample_booking.check_in_date,
            check_out_date=sample_booking.check_out_date,
            guests_count=1,
            total_price=Decimal('100.00'),
            status='confirmed',
        )
        issue_access_credential(booking=other_booking, room=sample_room)
        response = _client(guest_user).get(
            reverse('room-access-credential-mine')
        )
        assert response.status_code == 200
        ids = [item['id'] for item in response.data]
        assert own.id in ids
        assert len(ids) == 1


@pytest.mark.django_db
class TestSmartLockOperationsAndAlerts:
    def test_tamper_event_raises_security_alert_and_audit(
        self, manager_user, sample_hotel, sample_room
    ):
        lock = SmartLock.objects.create(hotel=sample_hotel, room=sample_room)
        client = _client(manager_user)
        response = client.post(
            reverse('lock-event-record'),
            {
                'lock': lock.id,
                'event_type': 'tamper',
                'source': 'device',
                'metadata': {'sensor': 'door'},
            },
            format='json',
        )
        assert response.status_code == 201, response.data
        lock_event = LockEvent.objects.get(id=response.data['id'])
        assert lock_event.event_type == 'tamper'
        alert = SecurityAlert.objects.get(category='lock', severity='critical')
        assert 'Tamper' in alert.title
        assert alert.hotel_id == sample_hotel.id

    def test_rotate_and_revoke_credential_endpoints(
        self, manager_user, sample_booking, sample_room
    ):
        from room_access.services import issue_access_credential

        credential = issue_access_credential(
            booking=sample_booking, room=sample_room, actor=manager_user,
        )
        client = _client(manager_user)
        rotated = client.post(
            reverse('room-access-credential-rotate', args=[credential.id]),
            {}, format='json',
        )
        assert rotated.status_code == 201, rotated.data
        credential.refresh_from_db()
        replacement = RoomAccessCredential.objects.get(
            id=rotated.data['id']
        )
        assert credential.status == 'revoked'
        assert credential.revoke_reason == 'Rotated'
        assert replacement.status == 'active'
        assert replacement.code != credential.code

        revoked = client.post(
            reverse('room-access-credential-revoke', args=[replacement.id]),
            {'reason': 'Lost key'}, format='json',
        )
        assert revoked.status_code == 200, revoked.data
        replacement.refresh_from_db()
        assert replacement.status == 'revoked'
        assert replacement.revoke_reason == 'Lost key'

    def test_unlock_offline_lock_denies_and_raises_alert(
        self, manager_user, sample_hotel, sample_room
    ):
        lock = SmartLock.objects.create(
            hotel=sample_hotel, room=sample_room, status='offline',
        )
        response = _client(manager_user).post(
            reverse('smart-lock-unlock', args=[lock.id]),
            {}, format='json',
        )
        assert response.status_code == 400
        assert LockEvent.objects.filter(
            lock=lock, event_type='access_denied', success=False
        ).exists()
        assert SecurityAlert.objects.filter(
            category='lock', title='Smart Lock Access Denied'
        ).exists()

    def test_provider_errors_surface_cleanly(
        self, monkeypatch, settings, manager_user, sample_hotel, sample_room
    ):
        lock = SmartLock.objects.create(hotel=sample_hotel, room=sample_room)

        class BrokenProvider(SmartLockProvider):
            provider_name = 'broken'

            def issue_credential(self, **kwargs):
                return {'code': '123456'}

            def revoke_credential(self, **kwargs):
                return {}

            def unlock(self, **kwargs):
                raise SmartLockProviderError('Hardware offline')

            def sync(self, **kwargs):
                raise SmartLockProviderError('Hardware offline')

        settings.SMART_LOCK_PROVIDER_CLASS = (
            'room_access.tests.BrokenProvider'
        )
        response = _client(manager_user).post(
            reverse('smart-lock-sync', args=[lock.id]), {}, format='json'
        )
        assert response.status_code == 400
