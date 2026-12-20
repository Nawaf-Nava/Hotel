"""Tests for hotel-scoped promo code management API."""

from decimal import Decimal

import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from bookings.models import PromoCode, PromoCodeRedemption


@pytest.fixture
def manager_user(create_user, sample_hotel):
    user = create_user(
        username='promo_manager', email='pm@example.com',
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
class TestPromoCodeApi:
    def test_manager_creates_and_updates_hotel_promotion(
        self, manager_user, sample_hotel, guest_user
    ):
        client = _client(manager_user)
        created = client.post(
            reverse('promo-code-list'),
            {
                'code': 'summer25',
                'description': 'Summer sale',
                'hotel': sample_hotel.id,
                'discount_type': 'percentage',
                'discount_value': '25.00',
                'max_discount': '100.00',
                'minimum_booking_amount': '50.00',
                'usage_limit': 50,
                'usage_limit_per_user': 2,
            },
            format='json',
        )
        assert created.status_code == 201, created.data
        promo = PromoCode.objects.get(id=created.data['id'])
        assert promo.code == 'SUMMER25'
        assert promo.hotel_id == sample_hotel.id
        assert created.data['redemption_count'] == 0
        assert AuditLog_exists('promo_code_create')

        updated = client.patch(
            reverse('promo-code-detail', args=[promo.id]),
            {'description': 'Updated summer sale', 'is_active': False},
            format='json',
        )
        assert updated.status_code == 200, updated.data
        promo.refresh_from_db()
        assert promo.description == 'Updated summer sale'
        assert promo.is_active is False
        assert AuditLog_exists('promo_code_update')

        # Guests never see management listings or create promotions.
        guest_client = _client(guest_user)
        assert guest_client.get(reverse('promo-code-list')).data['results'] == []
        denied = guest_client.post(
            reverse('promo-code-list'),
            {
                'code': 'HACK', 'hotel': sample_hotel.id,
                'discount_type': 'fixed', 'discount_value': '10.00',
            },
            format='json',
        )
        assert denied.status_code == 403

    def test_validation_rejects_duplicate_and_invalid_discounts(
        self, manager_user, sample_hotel
    ):
        client = _client(manager_user)
        base = {
            'code': 'WINTER10',
            'hotel': sample_hotel.id,
            'discount_type': 'percentage',
            'discount_value': '10.00',
        }
        assert client.post(
            reverse('promo-code-list'), base, format='json'
        ).status_code == 201
        duplicate = client.post(
            reverse('promo-code-list'),
            {**base, 'code': 'winter10'}, format='json',
        )
        assert duplicate.status_code == 400
        too_high = client.post(
            reverse('promo-code-list'),
            {**base, 'code': 'TOOHIGH', 'discount_value': '150.00'},
            format='json',
        )
        assert too_high.status_code == 400
        zero = client.post(
            reverse('promo-code-list'),
            {**base, 'code': 'ZERO', 'discount_type': 'fixed', 'discount_value': '0.00'},
            format='json',
        )
        assert zero.status_code == 400
        no_hotel = client.post(
            reverse('promo-code-list'),
            {**base, 'code': 'GLOBAL', 'hotel': None}, format='json',
        )
        assert no_hotel.status_code == 400
        assert client.get(
            reverse('promo-code-list'), {'hotel': sample_hotel.id}
        ).data['results'][0]['code'] == 'WINTER10'

    def test_redeemed_promotion_cannot_be_deleted(
        self, manager_user, sample_hotel, guest_user, sample_booking
    ):
        promo = PromoCode.objects.create(
            code='ONCE5', hotel=sample_hotel, discount_type='fixed',
            discount_value=Decimal('5.00'),
        )
        PromoCodeRedemption.objects.create(
            promo=promo,
            booking=sample_booking,
            user=guest_user,
            code_snapshot=promo.code,
            subtotal=Decimal('100.00'),
            discount_amount=Decimal('5.00'),
        )
        client = _client(manager_user)
        blocked = client.delete(
            reverse('promo-code-detail', args=[promo.id])
        )
        assert blocked.status_code == 400
        assert PromoCode.objects.filter(id=promo.id).exists()

        unredeemed = PromoCode.objects.create(
            code='UNUSED5', hotel=sample_hotel, discount_type='fixed',
            discount_value=Decimal('5.00'),
        )
        deleted = client.delete(
            reverse('promo-code-detail', args=[unredeemed.id])
        )
        assert deleted.status_code == 204
        assert not PromoCode.objects.filter(id=unredeemed.id).exists()

    def test_admin_can_manage_global_promotion(self, admin_user):
        client = _client(admin_user)
        response = client.post(
            reverse('promo-code-list'),
            {
                'code': 'GLOBAL10',
                'discount_type': 'percentage',
                'discount_value': '10.00',
            },
            format='json',
        )
        assert response.status_code == 201, response.data
        assert response.data['hotel'] is None


def AuditLog_exists(action_type):
    from core.models import AuditLog
    return AuditLog.objects.filter(action_type=action_type).exists()
