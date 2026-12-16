"""
Core Module Tests
Basic tests for utility functions and shared functionality
"""
import pytest


@pytest.mark.django_db
class TestCoreUtilities:
    """Test core utility functions"""

    def test_database_connection(self, db):
        """Test database connection works"""
        # Database fixture enables DB access
        assert True

    def test_encrypted_field_import(self):
        """Test encrypted field is available"""
        from core.fields import EncryptedCharField
        assert EncryptedCharField is not None


@pytest.mark.django_db
class TestAuditLogAndSecurityControls:
    def test_health_endpoint_is_public(self, api_client):
        from django.urls import reverse
        from rest_framework import status
        response = api_client.get(reverse('health-check'))
        assert response.status_code == status.HTTP_200_OK
        assert response.json() == {'status': 'ok'}

    def test_audit_log_endpoint_is_admin_only(
        self, api_client, guest_user, staff_user, admin_user, create_user,
        sample_hotel
    ):
        from django.urls import reverse
        from rest_framework import status
        from rest_framework.test import APIClient
        from core.models import AuditLog

        AuditLog.objects.create(
            actor=admin_user, action_type='test:event', description='Test audit',
            hotel=sample_hotel,
        )
        url = reverse('audit-log-list')

        admin_client = APIClient()
        admin_client.force_authenticate(user=admin_user)
        assert admin_client.get(url).status_code == status.HTTP_200_OK

        manager = create_user(
            username='audit_manager', email='am@example.com',
            role='manager', assigned_hotel=sample_hotel,
        )
        for user in (guest_user, staff_user, manager):
            client = APIClient()
            client.force_authenticate(user=user)
            assert client.get(url).status_code == status.HTTP_403_FORBIDDEN

        assert api_client.get(url).status_code == status.HTTP_401_UNAUTHORIZED

    def test_audit_log_cannot_be_modified_by_admin(
        self, api_client, admin_user
    ):
        from django.urls import reverse
        from rest_framework import status
        from core.models import AuditLog
        from rest_framework.test import APIClient

        entry = AuditLog.objects.create(
            actor=admin_user, action_type='test:event', description='Append only'
        )
        admin_client = APIClient()
        admin_client.force_authenticate(user=admin_user)
        assert admin_client.delete(
            reverse('audit-log-detail', args=[entry.id])
        ).status_code == status.HTTP_405_METHOD_NOT_ALLOWED
        assert admin_client.post(
            reverse('audit-log-list'), {'description': 'injected'}, format='json'
        ).status_code == status.HTTP_405_METHOD_NOT_ALLOWED
        assert AuditLog.objects.filter(id=entry.id).exists()

    def test_unassigned_staff_loses_hotel_access_in_multihotel_deployment(
        self, create_user, sample_hotel
    ):
        from hotels.models import Hotel
        from core.permissions import accessible_hotels, can_manage_hotel

        other_hotel = Hotel.objects.create(
            name='Second', location='X', address='X', city='X', country='X',
            star_rating=3,
        )
        unassigned = create_user(
            username='floating_staff', email='float@example.com', role='staff',
        )
        assert not accessible_hotels(unassigned).exists()
        assert not can_manage_hotel(unassigned, sample_hotel)
        assert not can_manage_hotel(unassigned, other_hotel)

    def test_passwords_use_argon2_hasher(self, guest_user):
        from django.conf import settings
        assert settings.PASSWORD_HASHERS[0].endswith('Argon2PasswordHasher')
        assert guest_user.password.startswith('argon2$') or guest_user.password.startswith('argon2')

    def test_csrf_middleware_is_enabled(self):
        from django.conf import settings
        assert 'django.middleware.csrf.CsrfViewMiddleware' in settings.MIDDLEWARE


@pytest.mark.django_db
class TestSeedDataCommand:
    def test_resolve_password_uses_env_or_strong_random(self, monkeypatch):
        from io import StringIO
        from core.management.commands.seed_data import Command

        monkeypatch.setenv('SEED_ADMIN_PASSWORD', 'ProvidedSecret123!')
        cmd = Command(stdout=StringIO())
        assert cmd._resolve_password('SEED_ADMIN_PASSWORD', 'admin') == 'ProvidedSecret123!'

        monkeypatch.delenv('SEED_ADMIN_PASSWORD', raising=False)
        generated = cmd._resolve_password('SEED_ADMIN_PASSWORD', 'admin')
        assert len(generated) >= 16
        assert any(c.isupper() for c in generated)
        assert any(c.islower() for c in generated)
        assert any(c.isdigit() for c in generated)
        assert any(not c.isalnum() for c in generated)
        assert generated != 'admin@123'

    def test_clear_data_removes_new_module_rows_and_dependencies(
        self, sample_hotel, guest_user, staff_user, sample_booking
    ):
        from io import StringIO
        from django.utils import timezone
        from datetime import time
        from core.management.commands.seed_data import Command
        from core.models import AuditLog
        from payments.models import Payment
        from restaurants.models import (
            Restaurant, MenuCategory, MenuItem, InventoryItem,
            RestaurantTable, RestaurantOrder, RestaurantOrderItem,
            StockTransaction,
        )
        from guest_services.models import ServiceRequest, ServiceRequestStatusLog
        from staff.models import Department, Position, StaffShift

        restaurant = Restaurant.objects.create(hotel=sample_hotel, name='Seed Bistro')
        category = MenuCategory.objects.create(restaurant=restaurant, name='Mains')
        inventory = InventoryItem.objects.create(
            restaurant=restaurant, name='Beef', quantity=10,
        )
        menu_item = MenuItem.objects.create(
            restaurant=restaurant, category=category, name='Steak',
            price=25, stock_item=inventory,
        )
        table = RestaurantTable.objects.create(restaurant=restaurant, number='A1')
        order = RestaurantOrder.objects.create(
            hotel=sample_hotel, restaurant=restaurant, booking=sample_booking,
            guest=guest_user,
        )
        RestaurantOrderItem.objects.create(
            order=order, menu_item=menu_item, item_name='Steak',
            quantity=1, unit_price=25, total_price=25,
        )
        StockTransaction.objects.create(
            inventory_item=inventory, order=order, change=-1, reason='order_usage',
        )
        request = ServiceRequest.objects.create(
            hotel=sample_hotel, booking=sample_booking, guest=guest_user,
            service_name='Spa', total_price=10,
        )
        ServiceRequestStatusLog.objects.create(
            request=request, from_status='', to_status='requested',
        )
        department = Department.objects.create(hotel=sample_hotel, name='Front Desk')
        position = Position.objects.create(
            hotel=sample_hotel, department=department, title='Receptionist',
        )
        StaffShift.objects.create(
            hotel=sample_hotel, staff=staff_user, department=department,
            position=position, shift_date=timezone.localdate(),
            start_time=time(9, 0), end_time=time(17, 0),
        )
        Payment.objects.create(
            booking=sample_booking, amount=100, status='completed',
        )
        AuditLog.objects.create(actor=guest_user, action_type='test', description='test')

        Command(stdout=StringIO()).clear_data()

        assert not Payment.objects.filter(booking_id=sample_booking.id).exists()
        assert not Restaurant.objects.filter(id=restaurant.id).exists()
        assert not RestaurantOrder.objects.filter(id=order.id).exists()
        assert not ServiceRequest.objects.filter(id=request.id).exists()
        assert not Department.objects.filter(id=department.id).exists()
        assert not StaffShift.objects.exists()
        assert not sample_hotel.__class__.objects.filter(id=sample_hotel.id).exists()

    def test_seed_command_uses_strong_env_passwords_and_creates_data(
        self, monkeypatch
    ):
        from io import StringIO
        from django.core.management import call_command
        from authentication.models import User
        from payments.models import Payment
        from bookings.models import Booking

        secrets_by_user = {
            'admin': 'SeedAdminPass123!',
            'manager': 'SeedManagerPass123!',
            'staff': 'SeedStaffPass123!',
            'john.doe': 'SeedGuestPass123!',
        }
        monkeypatch.setenv('SEED_ADMIN_PASSWORD', secrets_by_user['admin'])
        monkeypatch.setenv('SEED_MANAGER_PASSWORD', secrets_by_user['manager'])
        monkeypatch.setenv('SEED_STAFF_PASSWORD', secrets_by_user['staff'])
        monkeypatch.setenv('SEED_GUEST_PASSWORD', secrets_by_user['john.doe'])

        out = StringIO()
        call_command('seed_data', '--clear', stdout=out)

        for username, password in secrets_by_user.items():
            user = User.objects.get(username=username)
            assert user.check_password(password)
            assert not user.check_password('admin@123')
            assert not user.check_password('guest@123')
        assert Booking.objects.exists()
        assert Payment.objects.exists()
        assert User.objects.get(username='admin').is_superuser
