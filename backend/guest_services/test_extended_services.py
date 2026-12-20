"""Tests for facility scheduling, laundry pricing and room-charge reversal."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from bookings.models import Booking
from guest_services.models import (
    Facility, FacilityBooking, LaundryItemPrice, LaundryOrder, LaundryOrderItem,
)
from payments.models import BookingServiceCharge


@pytest.fixture
def manager_user(create_user, sample_hotel):
    user = create_user(
        username='facility_manager', email='fm@example.com',
        role='manager', assigned_hotel=sample_hotel,
    )
    sample_hotel.manager = user
    sample_hotel.save(update_fields=['manager'])
    return user


@pytest.fixture
def staff_member(create_user, sample_hotel):
    return create_user(
        username='facility_staff', email='fs@example.com',
        role='staff', assigned_hotel=sample_hotel,
    )


@pytest.fixture
def facility(sample_hotel):
    return Facility.objects.create(
        hotel=sample_hotel,
        name='Private Jacuzzi',
        facility_type='jacuzzi',
        capacity=2,
        price=Decimal('25.00'),
        pricing_type='per_person',
        duration_minutes=60,
    )


@pytest.fixture
def laundry_price(sample_hotel):
    return LaundryItemPrice.objects.create(
        hotel=sample_hotel, name='Shirt', price=Decimal('4.00')
    )


def _client(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.mark.django_db
class TestFacilityBookings:
    def test_guest_creates_priced_booking_and_capacity_is_enforced(
        self, guest_user, sample_booking, facility
    ):
        client = _client(guest_user)
        start = (timezone.now() + timedelta(days=1)).replace(
            second=0, microsecond=0
        )
        response = client.post(
            reverse('facility-booking-list'),
            {
                'facility': facility.id,
                'booking': sample_booking.id,
                'start_time': start.isoformat(),
                'participants': 2,
                'total_price': '0.01',
            },
            format='json',
        )
        assert response.status_code == 201, response.data
        booking_obj = FacilityBooking.objects.get(id=response.data['id'])
        assert booking_obj.total_price == Decimal('50.00')
        assert booking_obj.payment_status == 'unpaid'
        assert booking_obj.guest_id == guest_user.id

        overflow = client.post(
            reverse('facility-booking-list'),
            {
                'facility': facility.id,
                'booking': sample_booking.id,
                'start_time': start.isoformat(),
                'participants': 1,
            },
            format='json',
        )
        assert overflow.status_code == 400
        assert 'capacity' in str(overflow.data).lower()

    def test_guest_cannot_book_against_someone_elses_booking(
        self, create_user, sample_booking, facility
    ):
        other = create_user(
            username='other_facility_guest', email='ofg@example.com',
            role='guest', email_verified=True,
        )
        response = _client(other).post(
            reverse('facility-booking-list'),
            {
                'facility': facility.id,
                'booking': sample_booking.id,
                'start_time': (timezone.now() + timedelta(days=1)).isoformat(),
                'participants': 1,
            },
            format='json',
        )
        assert response.status_code == 400
        assert not FacilityBooking.objects.exists()

    def test_completion_charges_room_and_cancellation_reverses(
        self, staff_member, guest_user, sample_booking, facility
    ):
        from guest_services.services import FacilityBookingService

        facility_booking = FacilityBookingService.create_booking(
            facility=facility,
            start_time=timezone.now() + timedelta(days=1),
            booking=sample_booking,
            user=guest_user,
            participants=2,
        )
        staff_client = _client(staff_member)
        confirmed = staff_client.post(
            reverse('facility-booking-confirm', args=[facility_booking.id]),
            {}, format='json',
        )
        assert confirmed.status_code == 200, confirmed.data
        completed = staff_client.post(
            reverse('facility-booking-complete', args=[facility_booking.id]),
            {}, format='json',
        )
        assert completed.status_code == 200, completed.data
        facility_booking.refresh_from_db()
        assert facility_booking.payment_status == 'charged_to_room'
        charge = BookingServiceCharge.objects.get(
            source_type='facility_booking', source_id=facility_booking.id
        )
        assert charge.total_price == Decimal('50.00')

        # A new booking can be cancelled after being manually charged.
        second = FacilityBookingService.create_booking(
            facility=facility,
            start_time=timezone.now() + timedelta(days=2),
            booking=sample_booking,
            user=guest_user,
            participants=1,
        )
        staff_client.post(
            reverse('facility-booking-confirm', args=[second.id]),
            {}, format='json',
        )
        charged = staff_client.post(
            reverse('facility-booking-charge-to-booking', args=[second.id]),
            {}, format='json',
        )
        assert charged.status_code == 200, charged.data
        cancelled = staff_client.post(
            reverse('facility-booking-cancel', args=[second.id]),
            {'reason': 'Guest request'}, format='json',
        )
        assert cancelled.status_code == 200, cancelled.data
        second.refresh_from_db()
        assert second.status == 'cancelled'
        assert second.payment_status == 'refunded'
        assert not BookingServiceCharge.objects.filter(
            source_type='facility_booking', source_id=second.id
        ).exists()


@pytest.mark.django_db
class TestLaundryOrders:
    def test_guest_order_uses_server_price_and_express_surcharge(
        self, guest_user, sample_booking, laundry_price
    ):
        response = _client(guest_user).post(
            reverse('laundry-order-list'),
            {
                'booking': sample_booking.id,
                'pickup_at': (timezone.now() + timedelta(hours=1)).isoformat(),
                'delivery_at': (timezone.now() + timedelta(hours=6)).isoformat(),
                'express': True,
                'items': [
                    {'item': laundry_price.id, 'quantity': 3, 'unit_price': '0.01'}
                ],
            },
            format='json',
        )
        assert response.status_code == 201, response.data
        order = LaundryOrder.objects.get(id=response.data['id'])
        assert order.subtotal == Decimal('12.00')
        assert order.express_surcharge == Decimal('6.00')
        assert order.total_price == Decimal('18.00')
        assert order.items.get().unit_price == Decimal('4.00')

    def test_delivery_charges_room_and_cancellation_reverses(
        self, staff_member, guest_user, sample_booking, laundry_price
    ):
        from guest_services.services import LaundryService

        order = LaundryService.create_order(
            hotel=sample_booking.hotel,
            booking=sample_booking,
            guest=guest_user,
            pickup_at=timezone.now() + timedelta(hours=1),
            delivery_at=timezone.now() + timedelta(hours=5),
            items=[{'item': laundry_price, 'quantity': 2}],
            user=guest_user,
        )
        client = _client(staff_member)
        for new_status in ('picked_up', 'processing', 'ready'):
            response = client.post(
                reverse('laundry-order-update-status', args=[order.id]),
                {'status': new_status}, format='json',
            )
            assert response.status_code == 200, response.data
        delivered = client.post(
            reverse('laundry-order-update-status', args=[order.id]),
            {'status': 'delivered'}, format='json',
        )
        assert delivered.status_code == 200, delivered.data
        order.refresh_from_db()
        assert order.payment_status == 'charged_to_room'
        assert BookingServiceCharge.objects.filter(
            source_type='laundry_order', source_id=order.id
        ).exists()

        second = LaundryService.create_order(
            hotel=sample_booking.hotel,
            booking=sample_booking,
            guest=guest_user,
            pickup_at=timezone.now() + timedelta(hours=1),
            delivery_at=timezone.now() + timedelta(hours=5),
            items=[{'item': laundry_price, 'quantity': 1}],
            user=guest_user,
        )
        charged = client.post(
            reverse('laundry-order-charge-to-booking', args=[second.id]),
            {}, format='json',
        )
        assert charged.status_code == 200, charged.data
        cancelled = client.post(
            reverse('laundry-order-cancel', args=[second.id]),
            {'reason': 'Not needed'}, format='json',
        )
        assert cancelled.status_code == 200, cancelled.data
        second.refresh_from_db()
        assert second.payment_status == 'refunded'
        assert not BookingServiceCharge.objects.filter(
            source_type='laundry_order', source_id=second.id
        ).exists()

    def test_guest_cannot_order_laundry_for_other_booking(
        self, create_user, sample_booking, laundry_price
    ):
        other = create_user(
            username='other_laundry_guest', email='olg@example.com',
            role='guest', email_verified=True,
        )
        response = _client(other).post(
            reverse('laundry-order-list'),
            {
                'booking': sample_booking.id,
                'pickup_at': (timezone.now() + timedelta(hours=1)).isoformat(),
                'delivery_at': (timezone.now() + timedelta(hours=4)).isoformat(),
                'items': [{'item': laundry_price.id, 'quantity': 1}],
            },
            format='json',
        )
        assert response.status_code == 400
        assert not LaundryOrder.objects.exists()
