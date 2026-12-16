"""Tests for staff departments, positions, shift scheduling and RBAC scoping."""

from datetime import date, time
from decimal import Decimal

import pytest
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from core.models import AuditLog
from hotels.models import Hotel
from staff.models import Department, Position, StaffShift


@pytest.fixture
def manager_user(create_user, sample_hotel):
    user = create_user(
        username='staff_manager', email='stm@example.com',
        role='manager', assigned_hotel=sample_hotel,
    )
    sample_hotel.manager = user
    sample_hotel.save(update_fields=['manager'])
    return user


@pytest.fixture
def hotel_staff(create_user, sample_hotel):
    return create_user(
        username='line_staff', email='line@example.com',
        role='staff', assigned_hotel=sample_hotel,
    )


@pytest.fixture
def other_hotel_data(db, create_user):
    hotel = Hotel.objects.create(
        name='Other Staff Hotel', location='Y', address='Y', city='Y',
        country='Y', star_rating=3,
    )
    manager = create_user(
        username='other_staff_manager', email='osm@example.com',
        role='manager', assigned_hotel=hotel,
    )
    hotel.manager = manager
    hotel.save(update_fields=['manager'])
    staff = create_user(
        username='other_line_staff', email='ols@example.com',
        role='staff', assigned_hotel=hotel,
    )
    department = Department.objects.create(hotel=hotel, name='Housekeeping')
    return {
        'hotel': hotel, 'manager': manager, 'staff': staff,
        'department': department,
    }


def _client(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.mark.django_db
class TestStaffMasterData:
    def test_manager_creates_department_and_position(self, manager_user, sample_hotel):
        client = _client(manager_user)
        response = client.post(
            reverse('staff-department-list'),
            {'hotel': sample_hotel.id, 'name': 'Front Desk'},
            format='json',
        )
        assert response.status_code == status.HTTP_201_CREATED, response.data
        department_id = response.data['id']

        position = client.post(
            reverse('staff-position-list'),
            {
                'hotel': sample_hotel.id, 'department': department_id,
                'title': 'Receptionist', 'level': 'staff',
            },
            format='json',
        )
        assert position.status_code == status.HTTP_201_CREATED, position.data

    def test_manager_cannot_create_department_in_other_hotel(
        self, manager_user, other_hotel_data
    ):
        response = _client(manager_user).post(
            reverse('staff-department-list'),
            {'hotel': other_hotel_data['hotel'].id, 'name': 'Injected'},
            format='json',
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert not Department.objects.filter(name='Injected').exists()

    def test_manager_cannot_move_department_to_other_hotel(
        self, manager_user, sample_hotel, other_hotel_data
    ):
        dept = Department.objects.create(hotel=sample_hotel, name='Ops')
        response = _client(manager_user).patch(
            reverse('staff-department-detail', args=[dept.id]),
            {'hotel': other_hotel_data['hotel'].id}, format='json',
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        dept.refresh_from_db()
        assert dept.hotel_id == sample_hotel.id

    def test_position_department_must_match_hotel(
        self, manager_user, sample_hotel, other_hotel_data
    ):
        response = _client(manager_user).post(
            reverse('staff-position-list'),
            {
                'hotel': sample_hotel.id,
                'department': other_hotel_data['department'].id,
                'title': 'Cross Hotel Position',
            },
            format='json',
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_manager_list_scoped_to_managed_hotels(
        self, manager_user, sample_hotel, other_hotel_data
    ):
        Department.objects.create(hotel=sample_hotel, name='Mine')
        response = _client(manager_user).get(reverse('staff-department-list'))
        assert response.status_code == status.HTTP_200_OK
        results = response.data.get('results', response.data)
        names = {row['name'] for row in results}
        assert 'Mine' in names
        assert 'Housekeeping' not in names

    def test_front_desk_staff_cannot_manage_master_data(self, hotel_staff, sample_hotel):
        client = _client(hotel_staff)
        assert client.post(
            reverse('staff-department-list'),
            {'hotel': sample_hotel.id, 'name': 'Nope'}, format='json',
        ).status_code == status.HTTP_403_FORBIDDEN
        assert client.get(reverse('staff-department-list')).status_code == status.HTTP_403_FORBIDDEN


@pytest.mark.django_db
class TestStaffShifts:
    def _shift_payload(self, hotel, staff, **overrides):
        payload = {
            'hotel': hotel.id,
            'staff': staff.id,
            'shift_date': '2026-12-20',
            'start_time': '09:00',
            'end_time': '17:00',
        }
        payload.update(overrides)
        return payload

    def test_manager_schedules_shift_and_overlap_is_rejected(
        self, manager_user, hotel_staff, sample_hotel
    ):
        client = _client(manager_user)
        created = client.post(
            reverse('staff-shift-list'),
            self._shift_payload(sample_hotel, hotel_staff), format='json',
        )
        assert created.status_code == status.HTTP_201_CREATED, created.data
        assert created.data['status'] == 'scheduled'

        overlap = client.post(
            reverse('staff-shift-list'),
            self._shift_payload(
                sample_hotel, hotel_staff,
                start_time='16:00', end_time='20:00',
            ),
            format='json',
        )
        assert overlap.status_code == status.HTTP_400_BAD_REQUEST

        non_overlap = client.post(
            reverse('staff-shift-list'),
            self._shift_payload(
                sample_hotel, hotel_staff,
                start_time='18:00', end_time='22:00',
            ),
            format='json',
        )
        assert non_overlap.status_code == status.HTTP_201_CREATED

        assert AuditLog.objects.filter(action_type='shift_create').exists()

    def test_end_before_start_rejected(
        self, manager_user, hotel_staff, sample_hotel
    ):
        response = _client(manager_user).post(
            reverse('staff-shift-list'),
            self._shift_payload(
                sample_hotel, hotel_staff, start_time='17:00', end_time='09:00'
            ),
            format='json',
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_manager_cannot_schedule_other_hotel_or_foreign_staff(
        self, manager_user, sample_hotel, other_hotel_data
    ):
        client = _client(manager_user)
        response = client.post(
            reverse('staff-shift-list'),
            self._shift_payload(other_hotel_data['hotel'], other_hotel_data['staff']),
            format='json',
        )
        assert response.status_code == status.HTTP_403_FORBIDDEN

        response = client.post(
            reverse('staff-shift-list'),
            self._shift_payload(sample_hotel, other_hotel_data['staff']),
            format='json',
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_staff_cannot_create_shift(self, hotel_staff, sample_hotel):
        response = _client(hotel_staff).post(
            reverse('staff-shift-list'),
            self._shift_payload(sample_hotel, hotel_staff), format='json',
        )
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_staff_sees_only_own_shifts_and_can_check_in_out(
        self, manager_user, hotel_staff, sample_hotel, other_hotel_data
    ):
        own = StaffShift.objects.create(
            hotel=sample_hotel, staff=hotel_staff, shift_date=date(2026, 12, 21),
            start_time=time(9, 0), end_time=time(17, 0),
        )
        StaffShift.objects.create(
            hotel=other_hotel_data['hotel'], staff=other_hotel_data['staff'],
            shift_date=date(2026, 12, 21), start_time=time(9, 0),
            end_time=time(17, 0),
        )
        staff_client = _client(hotel_staff)
        listing = staff_client.get(reverse('staff-shift-list'))
        assert listing.status_code == status.HTTP_200_OK
        results = listing.data.get('results', listing.data)
        assert [row['id'] for row in results] == [own.id]

        check_in = staff_client.post(
            reverse('staff-shift-check-in', args=[own.id]), {}, format='json'
        )
        assert check_in.status_code == status.HTTP_200_OK, check_in.data
        own.refresh_from_db()
        assert own.status == 'checked_in'
        assert own.checked_in_at is not None

        check_out = staff_client.post(
            reverse('staff-shift-check-out', args=[own.id]), {}, format='json'
        )
        assert check_out.status_code == status.HTTP_200_OK
        own.refresh_from_db()
        assert own.status == 'completed'
        assert own.checked_out_at is not None

    def test_other_staff_cannot_operate_on_foreign_shift(
        self, hotel_staff, sample_hotel, other_hotel_data
    ):
        own = StaffShift.objects.create(
            hotel=sample_hotel, staff=hotel_staff, shift_date=date(2026, 12, 21),
            start_time=time(9, 0), end_time=time(17, 0),
        )
        other_client = _client(other_hotel_data['staff'])
        assert other_client.get(
            reverse('staff-shift-detail', args=[own.id])
        ).status_code == status.HTTP_404_NOT_FOUND
        assert other_client.post(
            reverse('staff-shift-check-in', args=[own.id]), {}, format='json'
        ).status_code == status.HTTP_404_NOT_FOUND

    def test_manager_scoping_and_status_update(
        self, manager_user, hotel_staff, sample_hotel, other_hotel_data
    ):
        own = StaffShift.objects.create(
            hotel=sample_hotel, staff=hotel_staff, shift_date=date(2026, 12, 21),
            start_time=time(9, 0), end_time=time(17, 0),
        )
        foreign = StaffShift.objects.create(
            hotel=other_hotel_data['hotel'], staff=other_hotel_data['staff'],
            shift_date=date(2026, 12, 21), start_time=time(9, 0),
            end_time=time(17, 0),
        )
        manager_client = _client(manager_user)
        listing = manager_client.get(reverse('staff-shift-list'))
        results = listing.data.get('results', listing.data)
        assert [row['id'] for row in results] == [own.id]
        assert manager_client.get(
            reverse('staff-shift-detail', args=[foreign.id])
        ).status_code == status.HTTP_404_NOT_FOUND

        # Managers cannot check in on behalf of staff via check_in, but can mark status.
        assert manager_client.post(
            reverse('staff-shift-check-in', args=[own.id]), {}, format='json'
        ).status_code == status.HTTP_403_FORBIDDEN
        marked = manager_client.post(
            reverse('staff-shift-update-status', args=[own.id]),
            {'status': 'absent'}, format='json',
        )
        assert marked.status_code == status.HTTP_200_OK, marked.data

        invalid = manager_client.post(
            reverse('staff-shift-update-status', args=[own.id]),
            {'status': 'checked_in'}, format='json',
        )
        assert invalid.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
class TestStaffShiftUpdateValidation:
    def _shift_payload(self, hotel, staff, **overrides):
        payload = {
            'hotel': hotel.id,
            'staff': staff.id,
            'shift_date': '2026-12-22',
            'start_time': '09:00',
            'end_time': '17:00',
        }
        payload.update(overrides)
        return payload

    def test_manager_cannot_move_shift_to_foreign_staff_or_mismatched_department(
        self, manager_user, hotel_staff, sample_hotel, other_hotel_data
    ):
        client = _client(manager_user)
        own = StaffShift.objects.create(
            hotel=sample_hotel, staff=hotel_staff, shift_date=date(2026, 12, 22),
            start_time=time(9, 0), end_time=time(17, 0),
        )
        url = reverse('staff-shift-detail', args=[own.id])

        # Cannot reassign own shift to staff of another hotel.
        move_staff = client.patch(
            url, {'staff': other_hotel_data['staff'].id}, format='json'
        )
        assert move_staff.status_code == status.HTTP_400_BAD_REQUEST
        own.refresh_from_db()
        assert own.staff_id == hotel_staff.id

        # Cannot point at a department/position belonging to another hotel.
        foreign_dept = client.patch(
            url,
            {'department': other_hotel_data['department'].id},
            format='json',
        )
        assert foreign_dept.status_code == status.HTTP_400_BAD_REQUEST

        own_dept = Department.objects.create(hotel=sample_hotel, name='Front Office')
        own_pos = Position.objects.create(
            hotel=sample_hotel, department=own_dept, title='Receptionist',
        )
        ok = client.patch(
            url,
            {'department': own_dept.id, 'position': own_pos.id},
            format='json',
        )
        assert ok.status_code == status.HTTP_200_OK, ok.data

    def test_manager_cannot_update_or_delete_foreign_hotel_shift(
        self, manager_user, other_hotel_data
    ):
        foreign = StaffShift.objects.create(
            hotel=other_hotel_data['hotel'], staff=other_hotel_data['staff'],
            shift_date=date(2026, 12, 22), start_time=time(9, 0),
            end_time=time(17, 0),
        )
        client = _client(manager_user)
        detail = reverse('staff-shift-detail', args=[foreign.id])
        assert client.patch(
            detail, {'notes': 'Tampered'}, format='json'
        ).status_code == status.HTTP_404_NOT_FOUND
        assert client.delete(detail).status_code == status.HTTP_404_NOT_FOUND
        foreign.refresh_from_db()
        assert foreign.notes == ''
