"""Tests for security alert APIs, login lockout alerts and monitoring."""

from decimal import Decimal

import pytest
from django.core.cache import cache
from django.urls import reverse
from rest_framework.test import APIClient

from core.alerts import raise_security_alert
from core.models import Notification, SecurityAlert
from hotels.models import Hotel


@pytest.fixture(autouse=True)
def clear_cache():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def manager_user(create_user, sample_hotel):
    user = create_user(
        username='alert_manager', email='am@example.com',
        role='manager', assigned_hotel=sample_hotel,
    )
    sample_hotel.manager = user
    sample_hotel.save(update_fields=['manager'])
    return user


def _client(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.mark.django_db
class TestSecurityAlertApi:
    def test_raise_alert_creates_notification_and_audit(
        self, sample_hotel
    ):
        alert = raise_security_alert(
            title='Suspicious Door Event',
            message='Door 101 was forced open.',
            category='lock',
            severity='critical',
            hotel=sample_hotel,
            source='room_access.test',
            metadata={'room': '101'},
        )
        assert alert.severity == 'critical'
        assert Notification.objects.filter(
            notification_type='security_alert',
            target_role='admin',
            target_hotel=sample_hotel,
            title__contains='Suspicious Door Event',
        ).exists()
        assert Notification.objects.filter(
            notification_type='security_alert',
            target_role='manager',
            target_hotel=sample_hotel,
        ).exists()
        assert alert.hotel_id == sample_hotel.id

    def test_manager_sees_only_own_hotel_and_can_acknowledge(
        self, manager_user, sample_hotel, admin_user
    ):
        own = raise_security_alert(
            title='Own Hotel Alert', message='Inspect lock',
            category='lock', hotel=sample_hotel, source='test',
        )
        other_hotel = Hotel.objects.create(
            name='Other Alert Hotel', location='X', address='Y',
            city='Z', country='W', star_rating=3,
        )
        other = raise_security_alert(
            title='Other Hotel Alert', message='Should be hidden',
            category='lock', hotel=other_hotel, source='test',
        )
        global_alert = raise_security_alert(
            title='Global System Alert', message='No hotel scope',
            category='system', severity='warning', source='test',
        )

        manager_client = _client(manager_user)
        listed = manager_client.get(reverse('security-alert-list'))
        assert listed.status_code == 200, listed.data
        ids = {row['id'] for row in listed.data['results']}
        assert own.id in ids
        assert other.id not in ids
        assert global_alert.id not in ids

        count = manager_client.get(
            reverse('security-alert-unacknowledged-count')
        )
        assert count.status_code == 200
        assert count.data['unacknowledged_count'] == 1

        ack = manager_client.post(
            reverse('security-alert-acknowledge', args=[own.id]),
            {}, format='json',
        )
        assert ack.status_code == 200, ack.data
        assert ack.data['is_acknowledged'] is True
        own.refresh_from_db()
        assert own.acknowledged_by_id == manager_user.id
        assert own.acknowledged_at is not None

        denied = manager_client.post(
            reverse('security-alert-acknowledge', args=[other.id]),
            {}, format='json',
        )
        assert denied.status_code == 404

        admin_client = _client(admin_user)
        admin_list = admin_client.get(reverse('security-alert-list'))
        assert admin_list.status_code == 200
        admin_ids = {row['id'] for row in admin_list.data['results']}
        assert {own.id, other.id, global_alert.id}.issubset(admin_ids)
        admin_count = admin_client.get(
            reverse('security-alert-unacknowledged-count')
        )
        assert admin_count.data['unacknowledged_count'] == 2

    def test_filter_and_guest_cannot_access_alerts(
        self, manager_user, guest_user, sample_hotel
    ):
        raise_security_alert(
            title='Filter Warning', message='Warning only',
            category='payment', severity='warning', source='test',
            hotel=sample_hotel,
        )
        raise_security_alert(
            title='Filter Critical', message='Critical only',
            category='payment', severity='critical', source='test',
            hotel=sample_hotel,
        )
        manager_client = _client(manager_user)
        filtered = manager_client.get(
            reverse('security-alert-list'), {'severity': 'critical'}
        )
        assert filtered.status_code == 200
        assert len(filtered.data['results']) == 1
        assert filtered.data['results'][0]['title'] == 'Filter Critical'

        guest_response = _client(guest_user).get(
            reverse('security-alert-list')
        )
        assert guest_response.status_code == 200
        assert guest_response.data['results'] == []
        ack = _client(guest_user).post(
            reverse(
                'security-alert-acknowledge',
                args=[SecurityAlert.objects.first().id],
            ),
            {}, format='json',
        )
        assert ack.status_code in (403, 404)

    def test_generate_invoice_failure_alert_reverse_exists(self):
        assert reverse('security-alert-list').startswith('/api/security-alerts/')


@pytest.mark.django_db
class TestLoginLockoutAlert:
    def test_repeated_failed_logins_raise_auth_security_alert(
        self, guest_user
    ):
        client = APIClient()
        url = reverse('login-api')
        last = None
        for _ in range(5):
            last = client.post(
                url,
                {'username': guest_user.username, 'password': 'WrongPass123!'},
                format='json',
            )
        assert last.status_code == 403
        alert = SecurityAlert.objects.get(
            category='auth', source='authentication.login'
        )
        assert alert.title == 'Account Lockout Triggered'
        assert alert.related_user_id == guest_user.id
        assert alert.metadata['username'] == guest_user.username
        assert alert.metadata['failed_attempts'] >= 5
        guest_user.refresh_from_db()
        assert guest_user.is_account_locked()


@pytest.mark.django_db
class TestMonitoringOverview:
    def test_admin_gets_monitoring_snapshot(
        self, admin_user, manager_user, guest_user, sample_booking
    ):
        raise_security_alert(
            title='Monitor Alert', message='Visible in snapshot',
            category='lock', severity='critical',
            hotel=sample_booking.hotel, source='test',
        )
        client = _client(admin_user)
        response = client.get(reverse('monitoring-overview'))
        assert response.status_code == 200, response.data
        data = response.data
        assert data['status'] == 'healthy'
        assert data['database']['ok'] is True
        assert data['cache']['ok'] is True
        assert data['counts']['hotels'] >= 1
        assert data['counts']['users'] >= 3
        assert data['security']['open_alerts'] >= 1
        assert data['security']['critical_alerts_24h'] >= 1
        assert any(
            row['title'] == 'Monitor Alert'
            for row in data['security']['recent_alerts']
        )
        assert data['response_time_ms'] >= 0
        assert data['uptime_seconds'] >= 0

    def test_non_admin_cannot_view_monitoring(
        self, manager_user, guest_user
    ):
        assert _client(manager_user).get(
            reverse('monitoring-overview')
        ).status_code == 403
        assert _client(guest_user).get(
            reverse('monitoring-overview')
        ).status_code == 403

    def test_anonymous_cannot_view_monitoring(self):
        assert APIClient().get(
            reverse('monitoring-overview')
        ).status_code in (401, 403)
