"""Tests for restaurant / POS / guest room-service functionality and security."""

from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from bookings.models import Booking
from core.models import AuditLog
from hotels.models import Hotel
from payments.models import BookingServiceCharge, Invoice, InvoiceItem
from restaurants.models import (
    InventoryItem, MenuCategory, MenuItem, Restaurant, RestaurantOrder,
    RestaurantTable,
)


@pytest.fixture
def manager_user(create_user, sample_hotel):
    user = create_user(
        username='restaurant_manager', email='rm@example.com',
        role='manager', assigned_hotel=sample_hotel,
    )
    sample_hotel.manager = user
    sample_hotel.save(update_fields=['manager'])
    return user


@pytest.fixture
def staff_member(create_user, sample_hotel):
    return create_user(
        username='restaurant_staff', email='rs@example.com',
        role='staff', assigned_hotel=sample_hotel,
    )


@pytest.fixture
def manager_client(api_client, manager_user):
    api_client.force_authenticate(user=manager_user)
    return api_client


@pytest.fixture
def guest_client(api_client, guest_user):
    api_client.force_authenticate(user=guest_user)
    return api_client


@pytest.fixture
def staff_client_assigned(api_client, staff_member):
    api_client.force_authenticate(user=staff_member)
    return api_client


@pytest.fixture
def restaurant(sample_hotel):
    return Restaurant.objects.create(
        hotel=sample_hotel, name='Main Restaurant', capacity=40,
    )


@pytest.fixture
def menu_category(restaurant):
    return MenuCategory.objects.create(restaurant=restaurant, name='Mains')


@pytest.fixture
def menu_item(restaurant, menu_category):
    return MenuItem.objects.create(
        restaurant=restaurant,
        category=menu_category,
        name='Grilled Salmon',
        price=Decimal('12.50'),
        stock_quantity=10,
    )


@pytest.fixture
def second_hotel(db, create_user):
    hotel = Hotel.objects.create(
        name='Other Hotel', location='Elsewhere', address='1 Other St',
        city='Other City', country='Other Country', star_rating=3,
    )
    manager = create_user(
        username='other_manager', email='om@example.com',
        role='manager', assigned_hotel=hotel,
    )
    hotel.manager = manager
    hotel.save(update_fields=['manager'])
    restaurant = Restaurant.objects.create(hotel=hotel, name='Other Restaurant')
    category = MenuCategory.objects.create(restaurant=restaurant, name='Other')
    item = MenuItem.objects.create(
        restaurant=restaurant, category=category, name='Other Dish',
        price=Decimal('99.00'), stock_quantity=5,
    )
    return {
        'hotel': hotel, 'manager': manager, 'restaurant': restaurant,
        'item': item,
    }


def _auth_client(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.mark.django_db
class TestRestaurantCatalogAccess:
    def test_guest_lists_restaurants_only_for_hotels_with_own_booking(
        self, guest_client, sample_booking, restaurant, second_hotel
    ):
        response = guest_client.get(reverse('restaurant-list'))
        assert response.status_code == status.HTTP_200_OK
        results = response.data.get('results', response.data)
        ids = [row['id'] for row in results]
        assert restaurant.id in ids
        assert second_hotel['restaurant'].id not in ids

    def test_guest_can_read_menu_of_their_hotel(
        self, guest_client, sample_booking, restaurant, menu_item
    ):
        response = guest_client.get(reverse('restaurant-menu', args=[restaurant.id]))
        assert response.status_code == status.HTTP_200_OK
        assert len(response.data['items']) == 1
        assert response.data['items'][0]['name'] == menu_item.name

    def test_manager_cannot_create_restaurant_in_other_hotel(
        self, manager_client, second_hotel
    ):
        response = manager_client.post(
            reverse('restaurant-list'),
            {'hotel': second_hotel['hotel'].id, 'name': 'Injected'},
            format='json',
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_guest_cannot_create_restaurant(
        self, guest_client, sample_hotel
    ):
        response = guest_client.post(
            reverse('restaurant-list'),
            {'hotel': sample_hotel.id, 'name': 'Guest Place'},
            format='json',
        )
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_manager_cannot_update_menu_item_in_other_hotel(
        self, manager_client, second_hotel
    ):
        response = manager_client.patch(
            reverse('menu-item-detail', args=[second_hotel['item'].id]),
            {'price': '0.01'},
            format='json',
        )
        assert response.status_code == status.HTTP_404_NOT_FOUND


@pytest.mark.django_db
class TestRestaurantOrdering:
    def _order_payload(self, restaurant, booking, menu_item, **overrides):
        payload = {
            'restaurant': restaurant.id,
            'booking': booking.id,
            'order_type': 'room_service',
            'items': [{'menu_item': menu_item.id, 'quantity': 2}],
        }
        payload.update(overrides)
        return payload

    def test_guest_room_service_order_uses_server_pricing_and_charges_room(
        self, guest_client, sample_booking, restaurant, menu_item, manager_user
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

        payload = self._order_payload(
            restaurant, sample_booking, menu_item,
            total_amount='0.01', payment_status='paid',
        )
        payload['items'][0]['unit_price'] = '0.01'

        response = guest_client.post(reverse('restaurant-order-list'), payload, format='json')
        assert response.status_code == status.HTTP_201_CREATED, response.data

        order = RestaurantOrder.objects.get(id=response.data['id'])
        assert order.total_amount == Decimal('25.00')
        assert order.payment_status == 'charged_to_room'
        assert order.status == 'pending'
        assert order.booking_id == sample_booking.id
        assert order.room_number == '101'

        menu_item.refresh_from_db()
        assert menu_item.stock_quantity == 8

        sample_booking.refresh_from_db()
        assert sample_booking.additional_charges == Decimal('0.00')
        assert sample_booking.amount_due == Decimal('225.00')

        charge = BookingServiceCharge.objects.get(
            booking=sample_booking, source_type='restaurant_order', source_id=order.id
        )
        assert charge.total_price == Decimal('25.00')

        invoice.refresh_from_db()
        assert invoice.subtotal == Decimal('225.00')
        assert invoice.items.filter(
            source_type='restaurant_order', source_id=order.id,
            item_type='restaurant',
        ).exists()
        assert AuditLog.objects.filter(action_type='restaurant_order_create').exists()

    def test_guest_cannot_order_for_another_users_booking(
        self, create_user, guest_client, sample_booking, sample_room,
        restaurant, menu_item
    ):
        other_guest = create_user(
            username='other_guest', email='other@example.com', role='guest',
            email_verified=True,
        )
        other_booking = Booking.objects.create(
            user=other_guest, hotel=sample_room.hotel, room=sample_room,
            check_in_date=date.today() + timedelta(days=1),
            check_out_date=date.today() + timedelta(days=2),
            guests_count=1, total_price=100, status='confirmed',
        )
        response = guest_client.post(
            reverse('restaurant-order-list'),
            self._order_payload(restaurant, other_booking, menu_item),
            format='json',
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert not RestaurantOrder.objects.exists()

    def test_guest_cannot_order_from_other_hotel_restaurant(
        self, guest_client, sample_booking, second_hotel
    ):
        payload = {
            'restaurant': second_hotel['restaurant'].id,
            'booking': sample_booking.id,
            'order_type': 'room_service',
            'items': [{'menu_item': second_hotel['item'].id, 'quantity': 1}],
        }
        response = guest_client.post(
            reverse('restaurant-order-list'), payload, format='json'
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert not RestaurantOrder.objects.exists()

    def test_guest_cannot_place_dine_in_order(
        self, guest_client, sample_booking, restaurant, menu_item
    ):
        payload = self._order_payload(
            restaurant, sample_booking, menu_item, order_type='dine_in'
        )
        response = guest_client.post(
            reverse('restaurant-order-list'), payload, format='json'
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_insufficient_stock_rejects_order_atomically(
        self, guest_client, sample_booking, restaurant, menu_item
    ):
        payload = self._order_payload(restaurant, sample_booking, menu_item)
        payload['items'][0]['quantity'] = 50
        response = guest_client.post(
            reverse('restaurant-order-list'), payload, format='json'
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        menu_item.refresh_from_db()
        assert menu_item.stock_quantity == 10
        assert not RestaurantOrder.objects.exists()
        assert not BookingServiceCharge.objects.exists()

    def test_guest_only_sees_own_orders(
        self, guest_client, create_user, sample_booking, restaurant, menu_item
    ):
        order = RestaurantOrder.objects.create(
            hotel=sample_booking.hotel,
            restaurant=restaurant,
            booking=sample_booking,
            guest=sample_booking.user,
            order_type='room_service',
            total_amount=Decimal('12.50'),
        )
        other_guest = create_user(
            username='nosy_guest', email='nosy@example.com', role='guest',
            email_verified=True,
        )
        other_client = _auth_client(other_guest)
        response = other_client.get(reverse('restaurant-order-detail', args=[order.id]))
        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_manager_creates_pos_order_and_settles_payment(
        self, manager_client, sample_booking, restaurant, menu_item
    ):
        table = RestaurantTable.objects.create(restaurant=restaurant, number='T1')
        response = manager_client.post(
            reverse('restaurant-order-list'),
            {
                'restaurant': restaurant.id,
                'order_type': 'pos',
                'table': table.id,
                'items': [{'menu_item': menu_item.id, 'quantity': 3}],
            },
            format='json',
        )
        assert response.status_code == status.HTTP_201_CREATED, response.data
        order_id = response.data['id']
        order = RestaurantOrder.objects.get(id=order_id)
        assert order.total_amount == Decimal('37.50')
        assert order.payment_status == 'unpaid'
        table.refresh_from_db()
        assert table.status == 'occupied'

        # Wrong amount is rejected.
        bad = manager_client.post(
            reverse('restaurant-order-mark-paid', args=[order_id]),
            {'amount': '0.01'}, format='json',
        )
        assert bad.status_code == status.HTTP_400_BAD_REQUEST

        paid = manager_client.post(
            reverse('restaurant-order-mark-paid', args=[order_id]),
            {'amount': '37.50', 'payment_method': 'cash'}, format='json',
        )
        assert paid.status_code == status.HTTP_200_OK, paid.data
        order.refresh_from_db()
        assert order.payment_status == 'paid'
        assert order.status == 'completed'
        assert AuditLog.objects.filter(action_type='restaurant_order_paid').exists()

    def test_other_hotel_manager_cannot_access_order(
        self, manager_client, second_hotel, sample_booking, restaurant, menu_item
    ):
        order = RestaurantOrder.objects.create(
            hotel=sample_booking.hotel, restaurant=restaurant,
            booking=sample_booking, order_type='room_service',
            total_amount=Decimal('10.00'),
        )
        other_manager_client = _auth_client(second_hotel['manager'])
        assert manager_client.get(
            reverse('restaurant-order-detail', args=[order.id])
        ).status_code == status.HTTP_200_OK
        assert other_manager_client.get(
            reverse('restaurant-order-detail', args=[order.id])
        ).status_code == status.HTTP_404_NOT_FOUND
        assert other_manager_client.post(
            reverse('restaurant-order-update-status', args=[order.id]),
            {'status': 'cancelled'}, format='json',
        ).status_code == status.HTTP_404_NOT_FOUND

    def test_status_transitions_validate_and_cancel_reverses_charge_and_stock(
        self, guest_client, manager_client, sample_booking, restaurant, menu_item
    ):
        sample_booking.additional_charges = Decimal('12.50')
        sample_booking.save(update_fields=['additional_charges'])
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
        create_response = guest_client.post(
            reverse('restaurant-order-list'),
            self._order_payload(restaurant, sample_booking, menu_item),
            format='json',
        )
        order_id = create_response.data['id']

        invalid = manager_client.post(
            reverse('restaurant-order-update-status', args=[order_id]),
            {'status': 'completed'}, format='json',
        )
        assert invalid.status_code == status.HTTP_400_BAD_REQUEST

        cancelled = manager_client.post(
            reverse('restaurant-order-update-status', args=[order_id]),
            {'status': 'cancelled'}, format='json',
        )
        assert cancelled.status_code == status.HTTP_200_OK, cancelled.data

        order = RestaurantOrder.objects.get(id=order_id)
        assert order.status == 'cancelled'
        assert order.payment_status == 'refunded'

        menu_item.refresh_from_db()
        assert menu_item.stock_quantity == 10

        sample_booking.refresh_from_db()
        assert sample_booking.additional_charges == Decimal('12.50')
        assert sample_booking.amount_due == Decimal('212.50')
        assert not BookingServiceCharge.objects.filter(source_id=order_id).exists()
        assert not InvoiceItem.objects.filter(source_id=order_id).exists()
        invoice.refresh_from_db()
        assert invoice.subtotal == Decimal('200.00')
        assert AuditLog.objects.filter(
            action_type='financial:restaurant_order_cancelled'
        ).exists()
        assert AuditLog.objects.filter(
            action_type='financial:charge_reversed'
        ).exists()

    def test_guest_cannot_charge_order_or_mark_paid(
        self, guest_client, sample_booking, restaurant, menu_item
    ):
        order = RestaurantOrder.objects.create(
            hotel=sample_booking.hotel, restaurant=restaurant,
            booking=sample_booking, guest=sample_booking.user,
            order_type='room_service',
            total_amount=Decimal('12.50'),
        )
        assert guest_client.post(
            reverse('restaurant-order-charge-to-booking', args=[order.id]),
            {'booking': sample_booking.id}, format='json',
        ).status_code == status.HTTP_403_FORBIDDEN
        assert guest_client.post(
            reverse('restaurant-order-mark-paid', args=[order.id]),
            {'amount': '12.50'}, format='json',
        ).status_code == status.HTTP_403_FORBIDDEN

    def test_inventory_item_cross_hotel_write_blocked(
        self, manager_client, second_hotel
    ):
        other_inv = InventoryItem.objects.create(
            restaurant=second_hotel['restaurant'], name='Flour', quantity=10,
        )
        response = manager_client.patch(
            reverse('restaurant-inventory-detail', args=[other_inv.id]),
            {'quantity': '0'}, format='json',
        )
        assert response.status_code == status.HTTP_404_NOT_FOUND
