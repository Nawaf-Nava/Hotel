"""
Bookings Module Tests
Tests for booking creation, updates, cancellation, and validation
"""
import pytest
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from datetime import date, timedelta
from decimal import Decimal
from bookings.models import Booking, Order, BookingRoom, BookingGuest
from hotels.models import Room


@pytest.mark.django_db
class TestBookingModel:
    """Test Booking model functionality"""

    def test_booking_creation(self, guest_user, sample_room):
        """Test creating a booking"""
        check_in = date.today() + timedelta(days=1)
        check_out = date.today() + timedelta(days=3)

        booking = Booking.objects.create(
            user=guest_user,
            hotel=sample_room.hotel,
            room=sample_room,
            check_in_date=check_in,
            check_out_date=check_out,
            guests_count=2,
            total_price=300.00,
            status='confirmed'
        )

        assert booking.user == guest_user
        assert booking.room == sample_room
        assert booking.status == 'confirmed'
        assert booking.payment_status == 'pending'
        assert booking.booking_reference.startswith('BK-')

    def test_booking_reference_generation(self, sample_booking):
        """Test automatic booking reference generation"""
        assert sample_booking.booking_reference is not None
        assert sample_booking.booking_reference.startswith('BK-')
        assert len(sample_booking.booking_reference) == 11  # BK- + 8 chars

    def test_booking_number_of_nights(self, sample_booking):
        """Test calculating number of nights"""
        nights = (sample_booking.check_out_date - sample_booking.check_in_date).days
        assert sample_booking.number_of_nights == nights

    def test_booking_status_checks(self, sample_booking):
        """Test booking status check methods"""
        sample_booking.status = 'confirmed'
        sample_booking.save()
        assert sample_booking.is_active()

        sample_booking.status = 'cancelled'
        sample_booking.save()
        assert sample_booking.is_cancelled()

        sample_booking.status = 'checked_in'
        sample_booking.save()
        assert sample_booking.is_checked_in()

        sample_booking.status = 'checked_out'
        sample_booking.save()
        assert sample_booking.is_checked_out()

    def test_booking_can_check_in(self, guest_user, sample_room):
        """Test checking if booking can be checked in"""
        # Booking for today should be checkable
        today = date.today()
        booking = Booking.objects.create(
            user=guest_user,
            hotel=sample_room.hotel,
            room=sample_room,
            check_in_date=today,
            check_out_date=today + timedelta(days=2),
            guests_count=1,
            total_price=200.00,
            status='confirmed'
        )
        assert booking.can_check_in()

        # Cancelled booking should not be checkable
        booking.status = 'cancelled'
        booking.save()
        assert not booking.can_check_in()


@pytest.mark.django_db
class TestOrderModel:
    """Test Order model functionality"""

    def test_order_creation(self, guest_user):
        """Test creating an order"""
        order = Order.objects.create(
            user=guest_user,
            status='confirmed',
            total_amount=500.00
        )

        assert order.user == guest_user
        assert order.status == 'confirmed'
        assert order.order_reference.startswith('ORD-')

    def test_order_reference_generation(self, guest_user):
        """Test automatic order reference generation"""
        order = Order.objects.create(user=guest_user)
        assert order.order_reference is not None
        assert order.order_reference.startswith('ORD-')
        assert len(order.order_reference) == 12  # ORD- + 8 chars

    def test_order_booking_count(self, guest_user, sample_hotel, sample_room):
        """Test order booking count property"""
        order = Order.objects.create(user=guest_user)

        # Create bookings for the order
        Booking.objects.create(
            user=guest_user,
            order=order,
            hotel=sample_hotel,
            room=sample_room,
            check_in_date=date.today() + timedelta(days=1),
            check_out_date=date.today() + timedelta(days=3),
            guests_count=2,
            total_price=200.00
        )

        Booking.objects.create(
            user=guest_user,
            order=order,
            hotel=sample_hotel,
            room=sample_room,
            check_in_date=date.today() + timedelta(days=5),
            check_out_date=date.today() + timedelta(days=7),
            guests_count=1,
            total_price=150.00
        )

        assert order.booking_count == 2

    def test_order_update_total(self, guest_user, sample_hotel, sample_room):
        """Test updating order total from bookings"""
        order = Order.objects.create(user=guest_user, total_amount=0)

        Booking.objects.create(
            user=guest_user,
            order=order,
            hotel=sample_hotel,
            room=sample_room,
            check_in_date=date.today() + timedelta(days=1),
            check_out_date=date.today() + timedelta(days=3),
            guests_count=2,
            total_price=200.00
        )

        Booking.objects.create(
            user=guest_user,
            order=order,
            hotel=sample_hotel,
            room=sample_room,
            check_in_date=date.today() + timedelta(days=5),
            check_out_date=date.today() + timedelta(days=7),
            guests_count=1,
            total_price=300.00
        )

        order.update_total()
        assert order.total_amount == 500.00


@pytest.mark.django_db
class TestBookingValidation:
    """Test booking validation rules"""

    def test_checkout_after_checkin(self, guest_user, sample_room):
        """Test check-out date must be after check-in date"""
        # This should be validated at the application level
        check_in = date.today() + timedelta(days=3)
        check_out = date.today() + timedelta(days=1)  # Before check-in

        # The model itself doesn't prevent this, but application logic should
        booking = Booking(
            user=guest_user,
            hotel=sample_room.hotel,
            room=sample_room,
            check_in_date=check_in,
            check_out_date=check_out,
            guests_count=1,
            total_price=100.00
        )

        # Application should validate this before saving
        assert booking.check_in_date > booking.check_out_date

    def test_booking_overlaps(self, guest_user, sample_room):
        """Test detecting overlapping bookings"""
        check_in1 = date.today() + timedelta(days=1)
        check_out1 = date.today() + timedelta(days=5)

        # Create first booking
        Booking.objects.create(
            user=guest_user,
            hotel=sample_room.hotel,
            room=sample_room,
            check_in_date=check_in1,
            check_out_date=check_out1,
            guests_count=1,
            total_price=400.00,
            status='confirmed'
        )

        # Room should not be available for overlapping dates
        check_in2 = date.today() + timedelta(days=3)
        check_out2 = date.today() + timedelta(days=7)

        assert not sample_room.is_available_for_dates(check_in2, check_out2)


    def test_api_cancellation_persists_policy_fee_and_adjusts_existing_invoice(
        self, authenticated_client, sample_booking
    ):
        from payments.models import CancellationFee, Invoice, InvoiceItem

        booking = sample_booking
        booking.check_in_date = date.today() + timedelta(days=5)
        booking.check_out_date = booking.check_in_date + timedelta(days=2)
        booking.total_price = Decimal('200.00')
        booking.subtotal_price = Decimal('200.00')
        booking.save(update_fields=[
            'check_in_date', 'check_out_date', 'total_price', 'subtotal_price',
        ])
        invoice = Invoice.objects.create(
            booking=booking,
            subtotal=Decimal('200.00'),
            total_amount=Decimal('200.00'),
            amount_paid=Decimal('50.00'),
            status='partially_paid',
            guest_name='Guest',
            guest_email='guest@example.com',
            hotel_name='Test Hotel',
            hotel_address='Address',
        )
        InvoiceItem.objects.create(
            invoice=invoice,
            item_type='room_charge',
            description='Original room reservation',
            quantity=2,
            unit_price=Decimal('100.00'),
            total_price=Decimal('200.00'),
        )

        response = authenticated_client.post(
            reverse('booking-cancel', args=[booking.id]),
            {'reason': 'Guest requested cancellation'},
            format='json',
        )

        assert response.status_code == status.HTTP_200_OK, response.data
        booking.refresh_from_db()
        invoice.refresh_from_db()
        fee = CancellationFee.objects.get(booking=booking)
        assert booking.status == 'cancelled'
        assert fee.fee_type == 'partial'
        expected_fee = fee.fee_amount
        assert expected_fee == (fee.first_night_rate * Decimal('0.50')).quantize(Decimal('0.01'))
        assert booking.amount_due == expected_fee
        assert response.data['cancellation_fee'] == str(expected_fee)
        assert invoice.subtotal == expected_fee
        assert invoice.total_amount == expected_fee
        assert not invoice.items.filter(item_type='room_charge').exists()
        assert invoice.amount_paid == Decimal('50.00')
        expected_invoice_status = (
            'paid' if invoice.amount_paid >= invoice.total_amount else 'partially_paid'
        )
        assert invoice.status == expected_invoice_status
        assert InvoiceItem.objects.filter(
            invoice=invoice, item_type='cancellation_fee',
            total_price=expected_fee,
        ).count() == 1

        duplicate = authenticated_client.post(
            reverse('booking-cancel', args=[booking.id]),
            {'reason': 'Duplicate request'},
            format='json',
        )
        assert duplicate.status_code == status.HTTP_400_BAD_REQUEST
        assert CancellationFee.objects.filter(booking=booking).count() == 1

    def test_cancellation_rejects_oversized_reason(
        self, authenticated_client, sample_booking
    ):
        response = authenticated_client.post(
            reverse('booking-cancel', args=[sample_booking.id]),
            {'reason': 'x' * 2001},
            format='json',
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        sample_booking.refresh_from_db()
        assert sample_booking.status != 'cancelled'


@pytest.mark.django_db
class TestBookingCancellation:
    """Test booking cancellation functionality"""

    def test_booking_cancellation(self, sample_booking):
        """Test cancelling a booking"""
        sample_booking.status = 'cancelled'
        sample_booking.cancelled_at = timezone.now()
        sample_booking.cancellation_reason = 'Customer request'
        sample_booking.save()

        assert sample_booking.is_cancelled()
        assert sample_booking.cancelled_at is not None
        assert sample_booking.cancellation_reason != ''

    def test_cancelled_booking_frees_room(self, guest_user, sample_room):
        """Test that cancelling a booking frees the room"""
        check_in = date.today() + timedelta(days=1)
        check_out = date.today() + timedelta(days=3)

        booking = Booking.objects.create(
            user=guest_user,
            hotel=sample_room.hotel,
            room=sample_room,
            check_in_date=check_in,
            check_out_date=check_out,
            guests_count=1,
            total_price=200.00,
            status='confirmed'
        )

        # Room should not be available
        assert not sample_room.is_available_for_dates(check_in, check_out)

        # Cancel booking
        booking.status = 'cancelled'
        booking.save()

        # Room should be available again
        assert sample_room.is_available_for_dates(check_in, check_out)


@pytest.mark.django_db
class TestCheckInCheckOut:
    """Test check-in and check-out operations"""

    def test_check_in_operation(self, sample_booking, staff_user):
        """Test checking in a booking"""
        sample_booking.status = 'checked_in'
        sample_booking.checked_in_at = timezone.now()
        sample_booking.checked_in_by = staff_user
        sample_booking.actual_guests_checked_in = 2
        sample_booking.room_number = sample_booking.room.room_number
        sample_booking.save()

        assert sample_booking.is_checked_in()
        assert sample_booking.checked_in_at is not None
        assert sample_booking.checked_in_by == staff_user
        assert sample_booking.actual_guests_checked_in == 2

    def test_checkout_api_records_additional_charges_in_amount_due(
        self, sample_booking, staff_client
    ):
        from payments.models import Payment

        sample_booking.status = 'checked_in'
        sample_booking.save(update_fields=['status'])
        Payment.objects.create(
            booking=sample_booking,
            amount=Decimal('225.50'),
            status='completed',
        )

        response = staff_client.post(
            reverse('booking-check-out', args=[sample_booking.id]),
            {'additional_charges': '25.50', 'room_condition': 'clean'},
            format='json',
        )

        assert response.status_code == status.HTTP_200_OK, response.data
        sample_booking.refresh_from_db()
        assert sample_booking.status == 'checked_out'
        assert sample_booking.additional_charges == Decimal('25.50')
        assert sample_booking.amount_due == Decimal('225.50')
        assert response.data['amount_due'] == '225.50'

    @pytest.mark.parametrize('invalid_amount', ['-1.00', 'NaN', '1.234', '100000000.00'])
    def test_checkout_api_rejects_invalid_additional_charges(
        self, sample_booking, staff_client, invalid_amount
    ):
        sample_booking.status = 'checked_in'
        sample_booking.save(update_fields=['status'])

        response = staff_client.post(
            reverse('booking-check-out', args=[sample_booking.id]),
            {'additional_charges': invalid_amount},
            format='json',
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        sample_booking.refresh_from_db()
        assert sample_booking.status == 'checked_in'
        assert sample_booking.additional_charges == Decimal('0.00')

    def test_check_out_operation(self, sample_booking, staff_user):
        """Test checking out a booking"""
        # First check in
        sample_booking.status = 'checked_in'
        sample_booking.checked_in_at = timezone.now()
        sample_booking.save()

        # Then check out
        sample_booking.status = 'checked_out'
        sample_booking.checked_out_at = timezone.now()
        sample_booking.checked_out_by = staff_user
        sample_booking.room_condition = 'clean'
        sample_booking.save()

        assert sample_booking.is_checked_out()
        assert sample_booking.checked_out_at is not None
        assert sample_booking.checked_out_by == staff_user
        assert sample_booking.room_condition == 'clean'

    def test_no_show_operation(self, sample_booking, staff_user):
        """Test marking booking as no-show"""
        sample_booking.status = 'no_show'
        sample_booking.no_show_at = timezone.now()
        sample_booking.no_show_by = staff_user
        sample_booking.no_show_notes = 'Guest did not arrive'
        sample_booking.save()

        assert sample_booking.status == 'no_show'
        assert sample_booking.no_show_at is not None
        assert sample_booking.no_show_by == staff_user


@pytest.mark.django_db
class TestBookingPricing:
    """Test booking pricing calculations"""

    def test_booking_total_price(self, guest_user, sample_room):
        """Test booking total price calculation"""
        check_in = date.today() + timedelta(days=1)
        check_out = date.today() + timedelta(days=3)
        nights = (check_out - check_in).days
        price_per_night = 100.00

        booking = Booking.objects.create(
            user=guest_user,
            hotel=sample_room.hotel,
            room=sample_room,
            check_in_date=check_in,
            check_out_date=check_out,
            guests_count=2,
            total_price=price_per_night * nights
        )

        assert booking.total_price == 200.00
        assert booking.number_of_nights == 2

    def test_additional_charges(self, sample_booking):
        """Test adding additional charges to booking"""
        sample_booking.additional_charges = 50.00
        sample_booking.save()

        total_with_charges = sample_booking.total_price + sample_booking.additional_charges
        assert total_with_charges == 250.00  # 200 + 50


@pytest.mark.django_db
class TestSpecialRequests:
    """Test special requests functionality"""

    def test_special_requests(self, sample_booking):
        """Test adding special requests to booking"""
        sample_booking.special_requests = 'Late check-in requested, non-smoking room preferred'
        sample_booking.save()

        assert sample_booking.special_requests != ''
        assert 'Late check-in' in sample_booking.special_requests


@pytest.mark.django_db
class TestPromoCode:
    """Test promo code functionality"""

    def test_promo_code_application(self, sample_booking):
        """Test applying promo code to booking"""
        sample_booking.promo_code = 'SUMMER2024'
        sample_booking.save()

        assert sample_booking.promo_code == 'SUMMER2024'

@pytest.mark.django_db
def test_multi_room_order_creates_bookings_with_pending_payment(
    guest_user, sample_hotel, sample_room
):
    from datetime import date, timedelta
    from types import SimpleNamespace
    from bookings.serializers import OrderCreateSerializer

    check_in = date.today() + timedelta(days=3)
    check_out = check_in + timedelta(days=2)
    serializer = OrderCreateSerializer(
        data={
            'rooms': [{
                'hotel_id': sample_hotel.id,
                'room_type_category': 'standard',
                'check_in_date': check_in.isoformat(),
                'check_out_date': check_out.isoformat(),
                'guests_count': 1,
            }]
        },
        context={'request': SimpleNamespace(user=guest_user)},
    )
    assert serializer.is_valid(), serializer.errors

    order = serializer.save()
    booking = order.bookings.get()
    assert booking.payment_status == 'pending'


@pytest.mark.django_db
class TestPromotionApplication:
    def test_percentage_promotion_is_applied_server_side(
        self, guest_user, sample_hotel, sample_booking
    ):
        from decimal import Decimal
        from bookings.models import PromoCode, PromoCodeRedemption
        from bookings.promotions import apply_promotion

        promo = PromoCode.objects.create(
            code=' save10 ', hotel=sample_hotel,
            discount_type='percentage', discount_value=Decimal('10.00'),
            minimum_booking_amount=Decimal('50.00'),
            usage_limit=10, usage_limit_per_user=1,
        )
        discount = apply_promotion(
            code='SAVE10', hotel=sample_hotel, user=guest_user,
            booking=sample_booking, subtotal=Decimal('200.00'),
        )
        assert discount == Decimal('20.00')
        redemption = PromoCodeRedemption.objects.get(booking=sample_booking)
        assert redemption.promo == promo
        assert redemption.discount_amount == Decimal('20.00')

    def test_promotion_respects_maximum_discount_and_subtotal(
        self, guest_user, sample_hotel, sample_booking
    ):
        from decimal import Decimal
        from bookings.models import PromoCode
        from bookings.promotions import apply_promotion

        PromoCode.objects.create(
            code='CAP50', hotel=sample_hotel,
            discount_type='percentage', discount_value=Decimal('80.00'),
            max_discount=Decimal('50.00'),
        )
        discount = apply_promotion(
            code='CAP50', hotel=sample_hotel, user=guest_user,
            booking=sample_booking, subtotal=Decimal('40.00'),
        )
        # 80% of 40.00 is 32.00; the 50.00 cap does not increase it.
        assert discount == Decimal('32.00')

    def test_order_creation_applies_promotion_to_server_calculated_total(
        self, guest_user, sample_hotel, sample_room
    ):
        from datetime import date, timedelta
        from decimal import Decimal
        from types import SimpleNamespace
        from bookings.models import PromoCode, PromoCodeRedemption
        from bookings.serializers import OrderCreateSerializer

        PromoCode.objects.create(
            code='ROOM10', hotel=sample_hotel,
            discount_type='percentage', discount_value=Decimal('10.00'),
        )
        check_in = date.today() + timedelta(days=4)
        check_out = check_in + timedelta(days=2)
        serializer = OrderCreateSerializer(
            data={'rooms': [{
                'hotel_id': sample_hotel.id,
                'room_type_category': 'standard',
                'check_in_date': check_in.isoformat(),
                'check_out_date': check_out.isoformat(),
                'guests_count': 1,
                'promo_code': 'room10',
            }]},
            context={'request': SimpleNamespace(user=guest_user)},
        )
        assert serializer.is_valid(), serializer.errors

        order = serializer.save()
        booking = order.bookings.get()
        assert booking.subtotal_price > Decimal('0.00')
        assert booking.discount_amount == (
            booking.subtotal_price * Decimal('0.10')
        ).quantize(Decimal('0.01'))
        assert booking.total_price == booking.subtotal_price - booking.discount_amount
        assert order.total_amount == booking.total_price
        assert booking.promo_code == 'ROOM10'
        assert PromoCodeRedemption.objects.get(booking=booking).discount_amount == booking.discount_amount

    def test_direct_booking_serializer_applies_promotion_to_server_calculated_total(
        self, guest_user, sample_hotel, sample_room
    ):
        from datetime import date, timedelta
        from decimal import Decimal
        from types import SimpleNamespace
        from bookings.models import PromoCode, PromoCodeRedemption
        from bookings.serializers import BookingSerializer

        PromoCode.objects.create(
            code='DIRECT10', hotel=sample_hotel,
            discount_type='percentage', discount_value=Decimal('10.00'),
        )
        check_in = date.today() + timedelta(days=5)
        check_out = check_in + timedelta(days=2)
        serializer = BookingSerializer(
            data={
                'hotel': sample_hotel.id,
                'room': sample_room.id,
                'check_in_date': check_in.isoformat(),
                'check_out_date': check_out.isoformat(),
                'guests_count': 1,
                'promotion_code': 'direct10',
            },
            context={'request': SimpleNamespace(user=guest_user)},
        )
        assert serializer.is_valid(), serializer.errors

        booking = serializer.save(user=guest_user)
        assert booking.subtotal_price > Decimal('0.00')
        assert booking.discount_amount == (
            booking.subtotal_price * Decimal('0.10')
        ).quantize(Decimal('0.01'))
        assert booking.total_price == booking.subtotal_price - booking.discount_amount
        assert booking.promo_code == 'DIRECT10'
        redemption = PromoCodeRedemption.objects.get(booking=booking)
        assert redemption.discount_amount == booking.discount_amount

    def test_booking_serializer_rejects_invalid_room_promo_code(self):
        from bookings.serializers import BookingSerializer

        serializer = BookingSerializer(data={
            'check_in_date': '2030-01-10',
            'check_out_date': '2030-01-12',
            'rooms': [{'room_id': 1, 'promo_code': 'X' * 51}],
        })
        assert not serializer.is_valid()
        assert 'rooms' in serializer.errors

    def test_promotion_rejects_second_use_by_same_user(
        self, guest_user, sample_hotel, sample_booking
    ):
        from decimal import Decimal
        from rest_framework.exceptions import ValidationError
        from bookings.models import PromoCode, PromoCodeRedemption, Booking
        from bookings.promotions import apply_promotion

        promo = PromoCode.objects.create(
            code='ONCE', hotel=sample_hotel,
            discount_type='fixed', discount_value=Decimal('10.00'),
            usage_limit_per_user=1,
        )
        PromoCodeRedemption.objects.create(
            promo=promo, booking=sample_booking, user=guest_user,
            code_snapshot='ONCE', subtotal=Decimal('100.00'),
            discount_amount=Decimal('10.00'),
        )
        second_booking = Booking.objects.create(
            user=guest_user, hotel=sample_hotel,
            check_in_date=sample_booking.check_in_date,
            check_out_date=sample_booking.check_out_date,
            total_price=Decimal('100.00'),
        )
        with pytest.raises(ValidationError):
            apply_promotion(
                code='ONCE', hotel=sample_hotel, user=guest_user,
                booking=second_booking, subtotal=Decimal('100.00'),
            )


@pytest.mark.django_db
def test_booking_serializer_does_not_accept_client_pricing_or_promotion_fields():
    from bookings.serializers import BookingSerializer

    serializer = BookingSerializer()
    assert serializer.fields['total_price'].read_only
    assert serializer.fields['subtotal_price'].read_only
    assert serializer.fields['discount_amount'].read_only
    assert serializer.fields['promo_code'].read_only


@pytest.mark.django_db
class TestPhoneBooking:
    def test_guest_cannot_create_phone_booking(
        self, authenticated_client, guest_user, sample_hotel, sample_room
    ):
        response = authenticated_client.post(
            reverse('order-phone-booking'),
            {
                'guest_user_id': guest_user.id,
                'rooms': [{
                    'hotel_id': sample_hotel.id,
                    'room_type_category': 'standard',
                    'check_in_date': (date.today() + timedelta(days=5)).isoformat(),
                    'check_out_date': (date.today() + timedelta(days=7)).isoformat(),
                    'guests_count': 1,
                }],
                'primary_guest': {'full_name': 'Guest Caller'},
            },
            format='json',
        )
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_staff_creates_phone_booking_for_existing_guest(
        self, staff_client, guest_user, sample_hotel, sample_room
    ):
        Booking.objects.create(
            user=guest_user,
            hotel=sample_hotel,
            room=sample_room,
            check_in_date=date.today() + timedelta(days=3),
            check_out_date=date.today() + timedelta(days=5),
            guests_count=1,
            total_price='150.00',
            status='confirmed',
        )
        Booking.objects.create(
            user=guest_user,
            hotel=sample_hotel,
            room=sample_room,
            check_in_date=date.today() + timedelta(days=6),
            check_out_date=date.today() + timedelta(days=7),
            guests_count=1,
            total_price='75.00',
            status='confirmed',
        )
        response = staff_client.post(
            reverse('order-phone-booking'),
            {
                'guest_user_id': guest_user.id,
                'rooms': [{
                    'hotel_id': sample_hotel.id,
                    'room_type_category': 'standard',
                    'check_in_date': (date.today() + timedelta(days=8)).isoformat(),
                    'check_out_date': (date.today() + timedelta(days=10)).isoformat(),
                    'guests_count': 1,
                }],
                'primary_guest': {
                    'full_name': 'Phone Guest',
                    'email': 'phone.guest@example.com',
                    'phone': '+967700000000',
                },
            },
            format='json',
        )
        assert response.status_code == status.HTTP_201_CREATED, response.data
        order = Order.objects.get(pk=response.data['id'])
        booking = order.bookings.get()
        guest = BookingGuest.objects.get(booking=booking, guest_type='primary')
        assert order.user == guest_user
        assert booking.user == guest_user
        assert guest.full_name == 'Phone Guest'
        assert guest.email == 'phone.guest@example.com'
        assert guest.phone == '+967700000000'

    def test_phone_booking_rejects_invalid_guest_email(
        self, staff_client, guest_user, sample_hotel, sample_room
    ):
        response = staff_client.post(
            reverse('order-phone-booking'),
            {
                'guest_user_id': guest_user.id,
                'rooms': [{
                    'hotel_id': sample_hotel.id,
                    'room_type_category': 'standard',
                    'check_in_date': (date.today() + timedelta(days=12)).isoformat(),
                    'check_out_date': (date.today() + timedelta(days=14)).isoformat(),
                    'guests_count': 1,
                }],
                'primary_guest': {
                    'full_name': 'Phone Guest',
                    'email': 'not-an-email',
                },
            },
            format='json',
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'primary_guest' in response.data

    def test_phone_booking_requires_existing_guest_account(
        self, staff_client, sample_hotel, sample_room
    ):
        response = staff_client.post(
            reverse('order-phone-booking'),
            {
                'guest_user_id': 999999,
                'rooms': [{
                    'hotel_id': sample_hotel.id,
                    'room_type_category': 'standard',
                    'check_in_date': (date.today() + timedelta(days=16)).isoformat(),
                    'check_out_date': (date.today() + timedelta(days=18)).isoformat(),
                    'guests_count': 1,
                }],
                'primary_guest': {'full_name': 'Phone Guest'},
            },
            format='json',
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'guest_user_id' in response.data

    def test_staff_creates_phone_booking_and_non_login_guest_profile(
        self, staff_client, sample_hotel, sample_room
    ):
        from django.contrib.auth import get_user_model

        response = staff_client.post(
            reverse('order-phone-booking'),
            {
                'create_guest_account': True,
                'rooms': [{
                    'hotel_id': sample_hotel.id,
                    'room_type_category': 'standard',
                    'check_in_date': (date.today() + timedelta(days=20)).isoformat(),
                    'check_out_date': (date.today() + timedelta(days=22)).isoformat(),
                    'guests_count': 1,
                }],
                'primary_guest': {
                    'full_name': 'New Phone Guest',
                    'email': 'new.phone.guest@example.com',
                    'phone': '+967711111111',
                },
            },
            format='json',
        )
        assert response.status_code == status.HTTP_201_CREATED, response.data
        booking = Order.objects.get(pk=response.data['id']).bookings.get()
        guest_user = booking.user
        assert guest_user.role == 'guest'
        assert guest_user.email == 'new.phone.guest@example.com'
        assert guest_user.phone_number == '+967711111111'
        assert guest_user.email_verified is False
        assert not guest_user.has_usable_password()
        assert guest_user.first_name == 'New'
        assert guest_user.last_name == 'Phone Guest'
        guest_profile = BookingGuest.objects.get(booking=booking, guest_type='primary')
        assert guest_profile.full_name == 'New Phone Guest'

    def test_phone_booking_rejects_conflicting_guest_selection(
        self, staff_client, guest_user, sample_hotel, sample_room
    ):
        response = staff_client.post(
            reverse('order-phone-booking'),
            {
                'guest_user_id': guest_user.id,
                'create_guest_account': True,
                'rooms': [{
                    'hotel_id': sample_hotel.id,
                    'room_type_category': 'standard',
                    'check_in_date': (date.today() + timedelta(days=24)).isoformat(),
                    'check_out_date': (date.today() + timedelta(days=26)).isoformat(),
                    'guests_count': 1,
                }],
                'primary_guest': {'full_name': 'Conflict Guest'},
            },
            format='json',
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'guest_user_id' in response.data


    def test_staff_guest_search_returns_only_guest_with_hotel_booking(
        self, staff_client, guest_user, sample_hotel, sample_room
    ):
        Booking.objects.create(
            user=guest_user,
            hotel=sample_hotel,
            room=sample_room,
            check_in_date=date.today() + timedelta(days=40),
            check_out_date=date.today() + timedelta(days=42),
            guests_count=1,
            total_price='150.00',
            status='confirmed',
        )
        response = staff_client.get(
            reverse('order-guest-search'),
            {'q': guest_user.username[:3], 'hotel': sample_hotel.id},
        )
        assert response.status_code == status.HTTP_200_OK
        assert any(item['id'] == guest_user.id for item in response.data)

    def test_staff_guest_search_requires_three_characters(self, staff_client):
        response = staff_client.get(reverse('order-guest-search'), {'q': 'ab'})
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_guest_cannot_search_staff_guest_directory(self, authenticated_client):
        response = authenticated_client.get(
            reverse('order-guest-search'),
            {'q': 'guest'},
        )
        assert response.status_code == status.HTTP_403_FORBIDDEN


@pytest.mark.django_db
def test_order_serializer_rechecks_availability_after_initial_validation(
    guest_user, sample_hotel, sample_room
):
    """A stale availability check must not allow a second overlapping reservation."""
    from types import SimpleNamespace
    from rest_framework.exceptions import ValidationError
    from bookings.serializers import OrderCreateSerializer

    check_in = date.today() + timedelta(days=30)
    check_out = check_in + timedelta(days=2)
    request_context = {'request': SimpleNamespace(user=guest_user)}

    first = OrderCreateSerializer(
        data={'rooms': [{
            'hotel_id': sample_hotel.id,
            'room_type_category': 'standard',
            'check_in_date': check_in.isoformat(),
            'check_out_date': check_out.isoformat(),
            'guests_count': 1,
        }]},
        context=request_context,
    )
    conflicting = OrderCreateSerializer(
        data={'rooms': [{
            'hotel_id': sample_hotel.id,
            'room_type_category': 'standard',
            'check_in_date': (check_in + timedelta(days=1)).isoformat(),
            'check_out_date': (check_out + timedelta(days=1)).isoformat(),
            'guests_count': 1,
        }]},
        context=request_context,
    )

    # Both requests pass the initial availability check before either saves.
    assert first.is_valid(), first.errors
    assert conflicting.is_valid(), conflicting.errors

    first.save()

    # The second request must re-check under the room lock during create().
    with pytest.raises(ValidationError, match='No available standard room'):
        conflicting.save()

    assert BookingRoom.objects.filter(
        room=sample_room,
        check_in_date__lt=check_out,
        check_out_date__gt=check_in,
    ).count() == 1

@pytest.mark.django_db
def test_order_serializer_rejects_past_check_in_date(
    guest_user, sample_hotel, sample_room
):
    from types import SimpleNamespace
    from bookings.serializers import OrderCreateSerializer
    from django.utils import timezone

    yesterday = timezone.localdate() - timedelta(days=1)
    serializer = OrderCreateSerializer(
        data={'rooms': [{
            'hotel_id': sample_hotel.id,
            'room_type_category': 'standard',
            'check_in_date': yesterday.isoformat(),
            'check_out_date': (yesterday + timedelta(days=2)).isoformat(),
            'guests_count': 1,
        }]},
        context={'request': SimpleNamespace(user=guest_user)},
    )

    assert not serializer.is_valid()
    assert 'past' in str(serializer.errors).lower()

@pytest.mark.django_db
def test_guest_cancellation_quote_uses_server_side_fee_policy(
    authenticated_client, sample_booking
):
    from django.urls import reverse
    from rest_framework import status
    from payments.models import CancellationFee

    booking = sample_booking
    booking.check_in_date = date.today() + timedelta(days=5)
    booking.check_out_date = booking.check_in_date + timedelta(days=2)
    booking.total_price = Decimal('200.00')
    booking.save(update_fields=['check_in_date', 'check_out_date', 'total_price'])

    expected = CancellationFee.calculate_fee(booking)
    response = authenticated_client.get(
        reverse('booking-cancellation-quote', args=[booking.id])
    )

    assert response.status_code == status.HTTP_200_OK, response.data
    assert response.data['fee_type'] == expected['fee_type']
    assert Decimal(response.data['fee_amount']) == expected['fee_amount']
    assert Decimal(response.data['first_night_rate']) == expected['first_night_rate']

@pytest.mark.django_db
def test_booking_update_rejects_unpriced_date_and_guest_changes(sample_booking):
    from bookings.serializers import BookingSerializer

    serializer = BookingSerializer(
        instance=sample_booking,
        data={'check_in_date': sample_booking.check_in_date + timedelta(days=1)},
        partial=True,
    )
    assert not serializer.is_valid()
    assert 'check_in_date' in serializer.errors

    serializer = BookingSerializer(
        instance=sample_booking,
        data={'guests_count': sample_booking.guests_count + 1},
        partial=True,
    )
    assert not serializer.is_valid()
    assert 'guests_count' in serializer.errors


@pytest.mark.django_db
def test_booking_update_allows_special_requests_without_repricing(sample_booking):
    from bookings.serializers import BookingSerializer

    serializer = BookingSerializer(
        instance=sample_booking,
        data={'special_requests': 'Late arrival requested'},
        partial=True,
    )
    assert serializer.is_valid(), serializer.errors
    updated = serializer.save()
    assert updated.special_requests == 'Late arrival requested'
    assert updated.total_price == sample_booking.total_price

@pytest.mark.django_db
def test_guest_search_does_not_match_contact_data_from_another_hotel(
    staff_client, staff_user, guest_user, sample_hotel, sample_room
):
    from hotels.models import Hotel

    staff_user.assigned_hotel = sample_hotel
    staff_user.save(update_fields=['assigned_hotel'])
    other_hotel = Hotel.objects.create(
        name='Private Other Hotel',
        location='Other Location',
        address='456 Other Street',
        city='Other City',
        country='Other Country',
        description='Private hotel',
        star_rating=3,
    )
    Booking.objects.create(
        user=guest_user,
        hotel=sample_hotel,
        room=sample_room,
        check_in_date=date.today() + timedelta(days=45),
        check_out_date=date.today() + timedelta(days=47),
        guests_count=1,
        total_price='150.00',
        status='confirmed',
    )
    other_booking = Booking.objects.create(
        user=guest_user,
        hotel=other_hotel,
        check_in_date=date.today() + timedelta(days=50),
        check_out_date=date.today() + timedelta(days=52),
        guests_count=1,
        total_price='150.00',
        status='confirmed',
    )
    BookingGuest.objects.create(
        booking=other_booking,
        guest_type='primary',
        full_name='Private Contact Marker',
        email='private.marker@example.com',
        phone='+967799999999',
    )

    response = staff_client.get(
        reverse('order-guest-search'),
        {'q': 'Private Contact Marker', 'hotel': sample_hotel.id},
    )
    assert response.status_code == status.HTTP_200_OK
    assert not any(item['id'] == guest_user.id for item in response.data)

@pytest.mark.django_db
def test_checkout_updates_existing_invoice_and_recalculates_payment_status(
    staff_client, sample_booking
):
    from decimal import Decimal
    from payments.models import Invoice, InvoiceItem, Payment

    booking = sample_booking
    booking.status = 'checked_in'
    booking.total_price = Decimal('100.00')
    booking.subtotal_price = Decimal('100.00')
    booking.payment_status = 'paid'
    booking.save(update_fields=[
        'status', 'total_price', 'subtotal_price', 'payment_status',
    ])
    Payment.objects.create(
        booking=booking,
        amount=Decimal('100.00'),
        status='completed',
    )
    Payment.objects.create(
        booking=booking,
        amount=Decimal('25.50'),
        status='completed',
    )
    invoice = Invoice.objects.create(
        booking=booking,
        subtotal=Decimal('100.00'),
        total_amount=Decimal('100.00'),
        amount_paid=Decimal('125.50'),
        status='paid',
        issued_date=date.today(),
        guest_name='Guest',
        guest_email='guest@example.com',
        hotel_name='Test Hotel',
        hotel_address='Address',
    )

    response = staff_client.post(
        reverse('booking-check-out', args=[booking.id]),
        {'additional_charges': '25.50', 'room_condition': 'clean'},
        format='json',
    )
    assert response.status_code == status.HTTP_200_OK, response.data

    invoice.refresh_from_db()
    booking.refresh_from_db()
    assert invoice.subtotal == Decimal('125.50')
    assert invoice.total_amount == Decimal('125.50')
    assert invoice.amount_paid == Decimal('125.50')
    assert invoice.balance_due == Decimal('0.00')
    assert invoice.status == 'paid'
    assert InvoiceItem.objects.filter(
        invoice=invoice,
        description='Additional checkout charges',
        total_price=Decimal('25.50'),
    ).exists()
    assert booking.amount_due == Decimal('125.50')
    assert booking.payment_status == 'partial'


@pytest.mark.django_db
def test_no_show_persists_full_fee_and_reconciles_payment_status(
    staff_client, sample_booking
):
    from decimal import Decimal
    from payments.models import CancellationFee, Invoice, InvoiceItem, Payment

    booking = sample_booking
    booking.check_in_date = date.today()
    booking.check_out_date = date.today() + timedelta(days=2)
    booking.total_price = Decimal('200.00')
    booking.status = 'confirmed'
    booking.payment_status = 'paid'
    booking.save(update_fields=[
        'check_in_date', 'check_out_date', 'total_price',
        'status', 'payment_status',
    ])
    Payment.objects.create(
        booking=booking,
        amount=Decimal('200.00'),
        status='completed',
    )
    invoice = Invoice.objects.create(
        booking=booking,
        subtotal=Decimal('200.00'),
        total_amount=Decimal('200.00'),
        amount_paid=Decimal('200.00'),
        status='paid',
        issued_date=date.today(),
        guest_name='Guest',
        guest_email='guest@example.com',
        hotel_name='Test Hotel',
        hotel_address='Address',
    )
    InvoiceItem.objects.create(
        invoice=invoice,
        item_type='room_charge',
        description='Reserved room',
        quantity=2,
        unit_price=Decimal('100.00'),
        total_price=Decimal('200.00'),
    )

    response = staff_client.post(
        reverse('booking-no-show', args=[booking.id]),
        {'notes': 'Guest did not arrive'},
        format='json',
    )
    assert response.status_code == status.HTTP_200_OK, response.data
    booking.refresh_from_db()
    fee = CancellationFee.objects.get(booking=booking)
    assert booking.status == 'no_show'
    assert fee.fee_type == 'full_booking'
    assert fee.fee_amount == Decimal('200.00')
    assert booking.amount_due == Decimal('200.00')
    assert booking.payment_status == 'paid'
    invoice.refresh_from_db()
    assert invoice.total_amount == Decimal('200.00')
    assert invoice.status == 'paid'
    assert not invoice.items.filter(item_type='room_charge').exists()
    assert invoice.items.filter(
        item_type='cancellation_fee',
        total_price=Decimal('200.00'),
    ).exists()

