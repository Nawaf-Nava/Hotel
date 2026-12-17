"""Tests for guest extra-service requests, pricing, assignment and charging."""

from decimal import Decimal

import pytest
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from core.models import AuditLog
from guest_services.models import ServiceRequest, ServiceRequestStatusLog
from hotels.models import AncillaryService, Hotel
from payments.models import BookingServiceCharge, Invoice, InvoiceItem


@pytest.fixture
def manager_user(create_user, sample_hotel):
    user = create_user(
        username='service_manager', email='sm@example.com',
        role='manager', assigned_hotel=sample_hotel,
    )
    sample_hotel.manager = user
    sample_hotel.save(update_fields=['manager'])
    return user


@pytest.fixture
def hotel_staff(create_user, sample_hotel):
    return create_user(
        username='service_staff', email='ss@example.com',
        role='staff', assigned_hotel=sample_hotel,
    )


@pytest.fixture
def service(sample_hotel):
    return AncillaryService.objects.create(
        hotel=sample_hotel,
        name='Spa Access',
        service_type='spa',
        price=Decimal('10.00'),
        pricing_type='per_person_per_day',
    )


@pytest.fixture
def second_hotel_data(db, create_user):
    hotel = Hotel.objects.create(
        name='Second Hotel', location='Second', address='2 St',
        city='City', country='Country', star_rating=4,
    )
    manager = create_user(
        username='second_manager', email='second@example.com',
        role='manager', assigned_hotel=hotel,
    )
    hotel.manager = manager
    hotel.save(update_fields=['manager'])
    service = AncillaryService.objects.create(
        hotel=hotel, name='Other Spa', service_type='spa',
        price=Decimal('50.00'), pricing_type='one_time',
    )
    return {'hotel': hotel, 'manager': manager, 'service': service}


def _client(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.mark.django_db
class TestServiceRequestCreation:
    def test_guest_creates_request_with_server_side_pricing(
        self, api_client, guest_user, sample_booking, service
    ):
        guest_client = _client(guest_user)
        response = guest_client.post(
            reverse('service-request-list'),
            {
                'booking': sample_booking.id,
                'service': service.id,
                'persons': 2,
                'days': 3,
                'total_price': '0.01',
                'unit_price': '0.01',
                'payment_status': 'paid',
            },
            format='json',
        )
        assert response.status_code == status.HTTP_201_CREATED, response.data
        req = ServiceRequest.objects.get(id=response.data['id'])
        assert req.hotel_id == sample_booking.hotel_id
        assert req.guest_id == guest_user.id
        assert req.created_by_id == guest_user.id
        assert req.status == 'requested'
        assert req.payment_status == 'unpaid'
        assert req.unit_price == Decimal('10.00')
        assert req.total_price == Decimal('60.00')
        assert req.service_name == service.name
        assert ServiceRequestStatusLog.objects.filter(
            request=req, from_status='', to_status='requested'
        ).exists()

    def test_guest_request_fields_are_optional_for_own_booking(
        self, guest_user, sample_booking, service
    ):
        guest_client = _client(guest_user)
        response = guest_client.post(
            reverse('service-request-list'),
            {'booking': sample_booking.id, 'service': service.id, 'quantity': 1},
            format='json',
        )
        assert response.status_code == status.HTTP_201_CREATED, response.data
        req = ServiceRequest.objects.get(id=response.data['id'])
        assert req.hotel_id == sample_booking.hotel_id
        assert req.total_price == Decimal('10.00')  # 10 * 1 person * 1 day

    def test_guest_cannot_request_for_other_users_booking(
        self, create_user, guest_user, sample_room, service
    ):
        from bookings.models import Booking
        from datetime import date, timedelta
        other = create_user(
            username='booking_owner', email='owner@example.com',
            role='guest', email_verified=True,
        )
        booking = Booking.objects.create(
            user=other, hotel=sample_room.hotel, room=sample_room,
            check_in_date=date.today() + timedelta(days=1),
            check_out_date=date.today() + timedelta(days=3),
            guests_count=1, total_price=100, status='confirmed',
        )
        response = _client(guest_user).post(
            reverse('service-request-list'),
            {'booking': booking.id, 'service': service.id},
            format='json',
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert not ServiceRequest.objects.exists()

    def test_cross_hotel_service_and_invalid_quantities_rejected(
        self, guest_user, sample_booking, service, second_hotel_data
    ):
        guest_client = _client(guest_user)
        cross = guest_client.post(
            reverse('service-request-list'),
            {'booking': sample_booking.id, 'service': second_hotel_data['service'].id},
            format='json',
        )
        assert cross.status_code == status.HTTP_400_BAD_REQUEST

        bad_qty = guest_client.post(
            reverse('service-request-list'),
            {'booking': sample_booking.id, 'service': service.id, 'quantity': 0},
            format='json',
        )
        assert bad_qty.status_code == status.HTTP_400_BAD_REQUEST

        too_many_days = guest_client.post(
            reverse('service-request-list'),
            {'booking': sample_booking.id, 'service': service.id, 'days': 999},
            format='json',
        )
        assert too_many_days.status_code == status.HTTP_400_BAD_REQUEST
        assert not ServiceRequest.objects.exists()

    def test_guest_cannot_set_priority(
        self, guest_user, sample_booking, service
    ):
        response = _client(guest_user).post(
            reverse('service-request-list'),
            {
                'booking': sample_booking.id, 'service': service.id,
                'priority': 'urgent',
            },
            format='json',
        )
        assert response.status_code == status.HTTP_201_CREATED
        req = ServiceRequest.objects.get(id=response.data['id'])
        assert req.priority == 'normal'


@pytest.mark.django_db
class TestServiceRequestLifecycle:
    def _create_request(self, guest_user, sample_booking, service):
        response = _client(guest_user).post(
            reverse('service-request-list'),
            {
                'booking': sample_booking.id, 'service': service.id,
                'persons': 1, 'days': 2, 'quantity': 1,
            },
            format='json',
        )
        assert response.status_code == status.HTTP_201_CREATED, response.data
        return ServiceRequest.objects.get(id=response.data['id'])

    def test_staff_assignment_transition_and_complete_charges_room(
        self, guest_user, sample_booking, service, manager_user,
        hotel_staff
    ):
        req = self._create_request(guest_user, sample_booking, service)
        manager_client = _client(manager_user)

        # Cannot complete directly from requested.
        invalid = manager_client.post(
            reverse('service-request-update-status', args=[req.id]),
            {'status': 'completed'}, format='json',
        )
        assert invalid.status_code == status.HTTP_400_BAD_REQUEST

        # Cannot assign before approval.
        cannot_assign = manager_client.post(
            reverse('service-request-assign', args=[req.id]),
            {'assigned_staff': hotel_staff.id}, format='json',
        )
        assert cannot_assign.status_code == status.HTTP_400_BAD_REQUEST

        approved = manager_client.post(
            reverse('service-request-update-status', args=[req.id]),
            {'status': 'approved'}, format='json',
        )
        assert approved.status_code == status.HTTP_200_OK

        assigned = manager_client.post(
            reverse('service-request-assign', args=[req.id]),
            {'assigned_staff': hotel_staff.id}, format='json',
        )
        assert assigned.status_code == status.HTTP_200_OK, assigned.data
        req.refresh_from_db()
        assert req.status == 'assigned'
        assert req.assigned_staff_id == hotel_staff.id

        in_progress = manager_client.post(
            reverse('service-request-update-status', args=[req.id]),
            {'status': 'in_progress'}, format='json',
        )
        assert in_progress.status_code == status.HTTP_200_OK

        completed = manager_client.post(
            reverse('service-request-update-status', args=[req.id]),
            {'status': 'completed', 'notes': 'Completed at spa'},
            format='json',
        )
        assert completed.status_code == status.HTTP_200_OK, completed.data
        req.refresh_from_db()
        assert req.status == 'completed'
        assert req.payment_status == 'charged_to_room'
        assert req.completed_at is not None
        assert req.total_price == Decimal('20.00')

        sample_booking.refresh_from_db()
        assert sample_booking.additional_charges == Decimal('0.00')
        assert sample_booking.amount_due == sample_booking.total_price + Decimal('20.00')
        assert BookingServiceCharge.objects.filter(
            booking=sample_booking, source_type='service_request', source_id=req.id
        ).exists()
        assert ServiceRequestStatusLog.objects.filter(request=req).count() >= 4
        assert AuditLog.objects.filter(
            action_type='financial:guest_service_charged'
        ).exists()

    def test_charge_then_staff_cancel_reverses_charge_and_invoice_item(
        self, guest_user, sample_booking, service, manager_user
    ):
        invoice = Invoice.objects.create(
            booking=sample_booking,
            guest_name='Guest', guest_email='guest@example.com',
            hotel_name='Test Hotel', hotel_address='Test Address',
            subtotal=Decimal('200.00'), total_amount=Decimal('200.00'),
        )
        InvoiceItem.objects.create(
            invoice=invoice, item_type='room_charge', description='Room',
            quantity=2, unit_price=Decimal('100.00'),
            total_price=Decimal('200.00'),
        )
        req = self._create_request(guest_user, sample_booking, service)
        manager_client = _client(manager_user)

        charged = manager_client.post(
            reverse('service-request-charge-to-booking', args=[req.id]),
            {}, format='json',
        )
        assert charged.status_code == status.HTTP_200_OK, charged.data
        req.refresh_from_db()
        assert req.payment_status == 'charged_to_room'
        sample_booking.refresh_from_db()
        assert sample_booking.additional_charges == Decimal('0.00')
        assert sample_booking.amount_due == Decimal('220.00')
        invoice.refresh_from_db()
        assert invoice.subtotal == Decimal('220.00')

        cancelled = manager_client.post(
            reverse('service-request-update-status', args=[req.id]),
            {'status': 'cancelled'}, format='json',
        )
        assert cancelled.status_code == status.HTTP_200_OK, cancelled.data
        req.refresh_from_db()
        assert req.status == 'cancelled'
        assert req.payment_status == 'refunded'
        sample_booking.refresh_from_db()
        assert sample_booking.additional_charges == Decimal('0.00')
        assert sample_booking.amount_due == Decimal('200.00')
        assert not BookingServiceCharge.objects.filter(source_id=req.id).exists()
        assert not InvoiceItem.objects.filter(source_id=req.id).exists()
        invoice.refresh_from_db()
        assert invoice.subtotal == Decimal('200.00')

    def test_guest_cancels_own_request(self, guest_user, sample_booking, service):
        req = self._create_request(guest_user, sample_booking, service)
        response = _client(guest_user).post(
            reverse('service-request-cancel', args=[req.id]), {}, format='json'
        )
        assert response.status_code == status.HTTP_200_OK
        req.refresh_from_db()
        assert req.status == 'cancelled'
        assert req.payment_status == 'unpaid'

    def test_other_hotel_manager_and_other_guest_cannot_access(
        self, guest_user, sample_booking, service, second_hotel_data
    ):
        req = self._create_request(guest_user, sample_booking, service)
        other_manager = _client(second_hotel_data['manager'])
        assert other_manager.get(
            reverse('service-request-detail', args=[req.id])
        ).status_code == status.HTTP_404_NOT_FOUND
        assert other_manager.post(
            reverse('service-request-update-status', args=[req.id]),
            {'status': 'approved'}, format='json',
        ).status_code == status.HTTP_404_NOT_FOUND

        other_user = second_hotel_data['manager']
        # manager is staff role, so use a fresh guest for isolation check
        from django.contrib.auth import get_user_model
        User = get_user_model()
        other_guest = User.objects.create_user(
            username='other_service_guest', email='osg@example.com',
            password='TestPass123!', role='guest', email_verified=True,
        )
        assert _client(other_guest).get(
            reverse('service-request-detail', args=[req.id])
        ).status_code == status.HTTP_404_NOT_FOUND

    def test_guest_cannot_charge_or_update_status(
        self, guest_user, sample_booking, service
    ):
        req = self._create_request(guest_user, sample_booking, service)
        guest_client = _client(guest_user)
        assert guest_client.post(
            reverse('service-request-charge-to-booking', args=[req.id]),
            {}, format='json',
        ).status_code == status.HTTP_403_FORBIDDEN
        assert guest_client.post(
            reverse('service-request-update-status', args=[req.id]),
            {'status': 'approved'}, format='json',
        ).status_code == status.HTTP_403_FORBIDDEN

    def test_assigning_staff_from_other_hotel_rejected(
        self, guest_user, sample_booking, service, manager_user
    ):
        req = self._create_request(guest_user, sample_booking, service)
        manager_client = _client(manager_user)
        manager_client.post(
            reverse('service-request-update-status', args=[req.id]),
            {'status': 'approved'}, format='json',
        )
        from django.contrib.auth import get_user_model
        from hotels.models import Hotel
        User = get_user_model()
        other_hotel = Hotel.objects.create(
            name='Foreign Hotel', location='X', address='X', city='X', country='X',
            star_rating=3,
        )
        foreign_staff = User.objects.create_user(
            username='foreign_staff', email='fs@example.com',
            password='TestPass123!', role='staff', assigned_hotel=other_hotel,
        )
        response = manager_client.post(
            reverse('service-request-assign', args=[req.id]),
            {'assigned_staff': foreign_staff.id}, format='json',
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
class TestServiceChargeValidation:
    def _create_request(self, guest_user, sample_booking, service):
        response = _client(guest_user).post(
            reverse('service-request-list'),
            {
                'booking': sample_booking.id, 'service': service.id,
                'persons': 1, 'days': 1, 'quantity': 1,
            },
            format='json',
        )
        assert response.status_code == status.HTTP_201_CREATED, response.data
        return ServiceRequest.objects.get(id=response.data['id'])

    def test_charge_to_cancelled_booking_is_rejected_without_mutation(
        self, guest_user, sample_booking, service, manager_user
    ):
        req = self._create_request(guest_user, sample_booking, service)
        sample_booking.status = 'cancelled'
        sample_booking.save(update_fields=['status'])
        response = _client(manager_user).post(
            reverse('service-request-charge-to-booking', args=[req.id]),
            {}, format='json',
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        req.refresh_from_db()
        sample_booking.refresh_from_db()
        assert req.payment_status == 'unpaid'
        assert sample_booking.additional_charges == Decimal('0.00')
        assert not BookingServiceCharge.objects.filter(source_id=req.id).exists()

    def test_double_charge_is_rejected(
        self, guest_user, sample_booking, service, manager_user
    ):
        req = self._create_request(guest_user, sample_booking, service)
        client = _client(manager_user)
        first = client.post(
            reverse('service-request-charge-to-booking', args=[req.id]),
            {}, format='json',
        )
        assert first.status_code == status.HTTP_200_OK, first.data
        second = client.post(
            reverse('service-request-charge-to-booking', args=[req.id]),
            {}, format='json',
        )
        assert second.status_code == status.HTTP_400_BAD_REQUEST
        sample_booking.refresh_from_db()
        assert sample_booking.additional_charges == Decimal('0.00')
        assert sample_booking.amount_due == sample_booking.total_price + Decimal('10.00')
        assert BookingServiceCharge.objects.filter(source_id=req.id).count() == 1

    def test_completion_rolls_back_when_booking_inactive_or_hotel_mismatch(
        self, guest_user, sample_booking, service, manager_user
    ):
        from guest_services.services import GuestServiceManager
        req = self._create_request(guest_user, sample_booking, service)
        client = _client(manager_user)
        for status_value in ('approved', 'assigned', 'in_progress'):
            response = client.post(
                reverse('service-request-update-status', args=[req.id]),
                {'status': status_value}, format='json',
            )
            assert response.status_code == status.HTTP_200_OK, response.data
        sample_booking.status = 'cancelled'
        sample_booking.save(update_fields=['status'])
        failed = client.post(
            reverse('service-request-update-status', args=[req.id]),
            {'status': 'completed'}, format='json',
        )
        assert failed.status_code == status.HTTP_400_BAD_REQUEST
        req.refresh_from_db()
        sample_booking.refresh_from_db()
        assert req.status == 'in_progress'
        assert req.payment_status == 'unpaid'
        assert sample_booking.additional_charges == Decimal('0.00')
        assert not BookingServiceCharge.objects.filter(source_id=req.id).exists()

        # Direct service call also defends against mismatched hotel bookings.
        sample_booking.status = 'confirmed'
        sample_booking.save(update_fields=['status'])
        req.hotel = type(req.hotel).objects.create(
            name='Mismatch Hotel', location='X', address='X', city='X',
            country='X', star_rating=3,
        )
        req.status = 'in_progress'
        req.save(update_fields=['hotel', 'status'])
        with pytest.raises(ValueError):
            GuestServiceManager._charge_to_room(req, user=manager_user)

    def test_settle_request_rejects_cancelled_and_already_settled(
        self, guest_user, sample_booking, service
    ):
        from guest_services.services import GuestServiceManager
        req = self._create_request(guest_user, sample_booking, service)
        req.status = 'cancelled'
        req.save(update_fields=['status'])
        with pytest.raises(ValueError):
            GuestServiceManager.settle_request(req, user=guest_user)
        req.status = 'approved'
        req.save(update_fields=['status'])
        settled = GuestServiceManager.settle_request(req, user=guest_user)
        assert settled.payment_status == 'paid'
        with pytest.raises(ValueError):
            GuestServiceManager.settle_request(settled, user=guest_user)
