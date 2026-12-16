"""
Reports Module Tests
Basic tests for analytics and reporting functionality
"""
import pytest
from datetime import date, timedelta


@pytest.mark.django_db
class TestReportsModule:
    """Test reports basic functionality"""

    def test_reports_module_exists(self):
        """Test reports module is available"""
        import reports
        assert reports is not None

    def test_occupancy_calculation(self, sample_booking):
        """Test occupancy data can be calculated"""
        assert sample_booking is not None
        assert sample_booking.room is not None


@pytest.mark.django_db
class TestReportsAccessControl:
    @pytest.fixture
    def data(self, create_user):
        from decimal import Decimal
        from hotels.models import Hotel, Room
        from bookings.models import Booking
        from payments.models import BookingServiceCharge

        hotel = Hotel.objects.create(
            name='Report Hotel One', location='London', address='1 Road',
            city='London', country='UK', star_rating=4,
        )
        other_hotel = Hotel.objects.create(
            name='Report Hotel Two', location='Paris', address='2 Rue',
            city='Paris', country='France', star_rating=5,
        )
        manager = create_user(
            username='report_manager', email='rmgr@example.com',
            role='manager', assigned_hotel=hotel,
        )
        hotel.manager = manager
        hotel.save(update_fields=['manager'])
        other_manager = create_user(
            username='other_report_manager', email='ormgr@example.com',
            role='manager', assigned_hotel=other_hotel,
        )
        other_hotel.manager = other_manager
        other_hotel.save(update_fields=['manager'])
        staff = create_user(
            username='report_staff', email='rstaff@example.com',
            role='staff', assigned_hotel=hotel,
        )
        guest = create_user(
            username='report_guest', email='rguest@example.com',
            role='guest', email_verified=True,
        )
        room = Room.objects.create(
            hotel=hotel, room_number='R101', floor=1,
            room_type_category='standard', bed_size='queen', max_occupancy=2,
        )
        other_room = Room.objects.create(
            hotel=other_hotel, room_number='R201', floor=2,
            room_type_category='suite', bed_size='king', max_occupancy=4,
        )
        booking = Booking.objects.create(
            user=guest, hotel=hotel, room=room,
            check_in_date=date.today(), check_out_date=date.today() + timedelta(days=2),
            guests_count=2, total_price=Decimal('300.00'), status='checked_in',
            payment_status='paid',
        )
        other_booking = Booking.objects.create(
            user=guest, hotel=other_hotel, room=other_room,
            check_in_date=date.today(), check_out_date=date.today() + timedelta(days=2),
            guests_count=2, total_price=Decimal('900.00'), status='checked_in',
            payment_status='paid',
        )
        BookingServiceCharge.objects.create(
            booking=booking, service_name='Own Spa', unit_price=20,
            total_price=20, source_type='service_request', source_id=1,
        )
        BookingServiceCharge.objects.create(
            booking=other_booking, service_name='Other Spa', unit_price=50,
            total_price=50, source_type='service_request', source_id=2,
        )
        return {
            'hotel': hotel, 'other_hotel': other_hotel,
            'manager': manager, 'other_manager': other_manager,
            'staff': staff, 'guest': guest,
        }

    @staticmethod
    def _client(user):
        from rest_framework.test import APIClient
        client = APIClient()
        client.force_authenticate(user=user)
        return client

    def test_staff_and_guest_cannot_access_reports(self, data):
        from django.urls import reverse
        from rest_framework import status
        for user in (data['staff'], data['guest']):
            response = self._client(user).get(reverse('reports-occupancy'))
            assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_manager_scope_and_cross_hotel_filter_rejected(self, data):
        from django.urls import reverse
        from rest_framework import status

        client = self._client(data['manager'])
        own = client.get(reverse('reports-occupancy'))
        assert own.status_code == status.HTTP_200_OK
        assert own.data['total_rooms'] == 1
        assert own.data['occupied_rooms'] == 1
        assert own.data['by_hotel'][0]['name'] == 'Report Hotel One'

        cross = client.get(
            reverse('reports-occupancy'),
            {'hotel_id': data['other_hotel'].id},
        )
        assert cross.status_code == status.HTTP_400_BAD_REQUEST

        revenue = client.get(reverse('reports-revenue'))
        assert revenue.status_code == status.HTTP_200_OK
        assert revenue.data['total_revenue'] == 300.0
        assert all(
            row['name'] == 'Report Hotel One' for row in revenue.data['by_hotel']
        )

        cross_revenue = client.get(
            reverse('reports-revenue'),
            {'hotel_id': data['other_hotel'].id},
        )
        assert cross_revenue.status_code == status.HTTP_400_BAD_REQUEST

        popularity = client.get(reverse('reports-service-popularity'))
        assert popularity.status_code == status.HTTP_200_OK
        names = [row['name'] for row in popularity.data['services']]
        assert names == ['Own Spa']

    def test_admin_sees_all_hotels(self, data, admin_user):
        from django.urls import reverse
        from rest_framework import status
        response = self._client(admin_user).get(reverse('reports-occupancy'))
        assert response.status_code == status.HTTP_200_OK
        assert response.data['total_rooms'] == 2
        assert len(response.data['by_hotel']) == 2
