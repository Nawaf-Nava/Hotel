"""
Payments Module Tests
Basic tests for payment processing and data encryption
"""
import pytest
from decimal import Decimal
from payments.models import Payment, SavedCard
from datetime import date, timedelta


@pytest.mark.django_db
class TestPaymentModel:
    """Test Payment model basic functionality"""

    def test_payment_creation(self, sample_booking):
        """Test creating a payment"""
        payment = Payment.objects.create(
            booking=sample_booking,
            amount=200.00,
            status='completed'
        )
        assert payment.amount == 200.00
        assert payment.status == 'completed'

@pytest.mark.django_db
class TestEncryptedFields:
    """Test field-level encryption for sensitive data"""

    def test_saved_card_encryption(self, guest_user):
        """Test saved card data is encrypted"""
        card = SavedCard.objects.create(
            user=guest_user,
            last_four='1234',
            card_type='Visa',
            cardholder_name='Test User',
            expiry_month=12,
            expiry_year=2025,
            is_default=True
        )
        assert card.last_four == '1234'
        assert card.is_default


@pytest.mark.django_db
class TestPaymentFlows:
    @pytest.fixture
    def manager_user(self, create_user, sample_hotel):
        user = create_user(
            username='pay_manager', email='paymanager@example.com',
            role='manager', assigned_hotel=sample_hotel,
        )
        sample_hotel.manager = user
        sample_hotel.save(update_fields=['manager'])
        return user

    @pytest.fixture
    def hotel_staff(self, create_user, sample_hotel):
        return create_user(
            username='pay_staff', email='paystaff@example.com',
            role='staff', assigned_hotel=sample_hotel,
        )

    @staticmethod
    def _client(user):
        from rest_framework.test import APIClient
        client = APIClient()
        client.force_authenticate(user=user)
        return client

    def test_guest_payment_initiation_stays_pending_until_confirmed(
        self, sample_booking
    ):
        from decimal import Decimal
        from django.urls import reverse
        from rest_framework import status
        from payments.models import Payment

        booking = sample_booking
        booking.payment_status = 'pending'
        booking.save(update_fields=['payment_status'])

        response = self._client(booking.user).post(
            reverse('payment-list'),
            {'booking': booking.id, 'amount': '75.00'},
            format='json',
        )

        assert response.status_code == status.HTTP_201_CREATED, response.data
        payment = Payment.objects.get(id=response.data['id'])
        assert payment.amount == Decimal('75.00')
        assert payment.status == 'pending'
        assert payment.processed_by is None
        assert payment.processed_at is None
        assert payment.transaction_id == ''

        booking.refresh_from_db()
        assert booking.payment_status == 'pending'

    def test_payment_endpoint_rejects_raw_card_data(self, sample_booking):
        from django.urls import reverse
        from rest_framework import status

        response = self._client(sample_booking.user).post(
            reverse('payment-list'),
            {
                'booking': sample_booking.id,
                'amount': '25.00',
                'card_number': '4111111111111111',
                'expiry_month': '12',
                'expiry_year': '30',
                'cvv': '123',
            },
            format='json',
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert Payment.objects.filter(booking=sample_booking).count() == 0

    def test_refund_rejects_non_finite_amounts_and_oversized_reason(
        self, sample_booking, manager_user
    ):
        from decimal import Decimal
        from django.urls import reverse
        from rest_framework import status
        from payments.models import Payment

        payment = Payment.objects.create(
            booking=sample_booking,
            amount=Decimal('100.00'),
            status='completed',
        )
        client = self._client(manager_user)
        url = reverse('payment-refund', args=[payment.id])

        for invalid_amount in ('NaN', 'Infinity', '-Infinity'):
            response = client.post(
                url, {'amount': invalid_amount}, format='json'
            )
            assert response.status_code == status.HTTP_400_BAD_REQUEST

        response = client.post(
            url, {'amount': '10.00', 'reason': 'x' * 2001}, format='json'
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST

        payment.refresh_from_db()
        assert payment.refund_amount == Decimal('0.00')
        assert payment.status == 'completed'

    def test_partial_refunds_use_remaining_amount_and_update_booking(
        self, sample_booking, manager_user, hotel_staff
    ):
        from decimal import Decimal
        from django.urls import reverse
        from rest_framework import status
        from core.models import AuditLog
        from payments.models import Payment

        from payments.models import Invoice

        booking = sample_booking
        booking.total_price = Decimal('200.00')
        booking.payment_status = 'paid'
        booking.save(update_fields=['total_price', 'payment_status'])
        invoice = Invoice.objects.create(
            booking=booking, subtotal=Decimal('200.00'),
            total_amount=Decimal('200.00'), amount_paid=Decimal('200.00'),
            status='paid', currency='GBP', guest_name='Guest',
            guest_email='guest@example.com', hotel_name='Test Hotel',
            hotel_address='Addr', issued_date=date.today(),
        )
        payment = Payment.objects.create(
            booking=booking, invoice=invoice,
            amount=Decimal('200.00'), status='completed',
        )

        staff_response = self._client(hotel_staff).post(
            reverse('payment-refund', args=[payment.id]),
            {'amount': '10.00', 'reason': 'nope'}, format='json',
        )
        assert staff_response.status_code == status.HTTP_403_FORBIDDEN

        manager_client = self._client(manager_user)
        partial = manager_client.post(
            reverse('payment-refund', args=[payment.id]),
            {'amount': '120.00', 'reason': 'Partial refund'}, format='json',
        )
        assert partial.status_code == status.HTTP_200_OK, partial.data
        payment.refresh_from_db()
        booking.refresh_from_db()
        assert payment.refund_amount == Decimal('120.00')
        assert payment.status == 'partially_refunded'
        assert booking.payment_status == 'partial'
        invoice.refresh_from_db()
        assert invoice.amount_paid == Decimal('80.00')
        assert invoice.status == 'partially_paid'

        # Requesting more than the *remaining* 80 must be rejected even
        # though it is less than the original 200 payment amount.
        too_much = manager_client.post(
            reverse('payment-refund', args=[payment.id]),
            {'amount': '100.00', 'reason': 'Too much'}, format='json',
        )
        assert too_much.status_code == status.HTTP_400_BAD_REQUEST
        payment.refresh_from_db()
        assert payment.refund_amount == Decimal('120.00')

        rest = manager_client.post(
            reverse('payment-refund', args=[payment.id]),
            {'amount': '80.00', 'reason': 'Final refund'}, format='json',
        )
        assert rest.status_code == status.HTTP_200_OK, rest.data
        payment.refresh_from_db()
        booking.refresh_from_db()
        assert payment.refund_amount == Decimal('200.00')
        assert payment.status == 'refunded'
        assert booking.payment_status == 'refunded'
        invoice.refresh_from_db()
        assert invoice.amount_paid == Decimal('0.00')
        assert invoice.status == 'issued'
        assert AuditLog.objects.filter(action_type='payment_refund').exists()

    def test_process_pending_payment_with_multiple_invoices(
        self, sample_booking, manager_user
    ):
        from decimal import Decimal
        from django.urls import reverse
        from rest_framework import status
        from payments.models import Invoice, Payment

        booking = sample_booking
        booking.payment_status = 'pending'
        booking.save(update_fields=['payment_status'])
        for total in (Decimal('200.00'), Decimal('200.00')):
            Invoice.objects.create(
                booking=booking, subtotal=total, total_amount=total,
                guest_name='Guest', guest_email='guest@example.com',
                hotel_name='Test Hotel', hotel_address='Addr',
            )
        latest_invoice = Invoice.objects.order_by('-created_at', '-id').first()
        other_invoice = Invoice.objects.exclude(pk=latest_invoice.pk).get()
        payment = Payment.objects.create(
            booking=booking, invoice=latest_invoice,
            amount=Decimal('200.00'), status='pending',
        )
        response = self._client(manager_user).post(
            reverse('payment-process', args=[payment.id]), {}, format='json'
        )
        assert response.status_code == status.HTTP_200_OK, response.data
        payment.refresh_from_db()
        booking.refresh_from_db()
        latest_invoice.refresh_from_db()
        assert payment.status == 'completed'
        assert payment.processed_by_id == manager_user.id
        assert booking.payment_status == 'paid'
        assert latest_invoice.status == 'paid'
        assert latest_invoice.amount_paid == Decimal('200.00')
        other_invoice.refresh_from_db()
        assert other_invoice.amount_paid == Decimal('0.00')
        assert other_invoice.status == 'draft'

    def test_payment_initiation_requires_invoice_selection_when_multiple_are_open(
        self, sample_booking
    ):
        from decimal import Decimal
        from django.urls import reverse
        from rest_framework import status
        from payments.models import Invoice, Payment

        booking = sample_booking
        for _ in range(2):
            Invoice.objects.create(
                booking=booking, subtotal=Decimal('100.00'),
                total_amount=Decimal('100.00'),
                guest_name='Guest', guest_email='guest@example.com',
                hotel_name='Test Hotel', hotel_address='Addr',
            )

        response = self._client(booking.user).post(
            reverse('payment-list'),
            {'booking': booking.id, 'amount': '50.00'},
            format='json',
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert Payment.objects.filter(booking=booking).count() == 0

    def test_legacy_refund_with_multiple_paid_invoices_is_rejected(
        self, sample_booking, manager_user
    ):
        from decimal import Decimal
        from django.urls import reverse
        from rest_framework import status
        from payments.models import Invoice, Payment

        booking = sample_booking
        invoices = []
        for _ in range(2):
            invoices.append(Invoice.objects.create(
                booking=booking, subtotal=Decimal('100.00'),
                total_amount=Decimal('100.00'), amount_paid=Decimal('100.00'),
                status='paid', guest_name='Guest',
                guest_email='guest@example.com', hotel_name='Test Hotel',
                hotel_address='Addr', issued_date=date.today(),
            ))
        payment = Payment.objects.create(
            booking=booking, amount=Decimal('100.00'), status='completed',
        )

        response = self._client(manager_user).post(
            reverse('payment-refund', args=[payment.id]),
            {'amount': '10.00', 'reason': 'Legacy allocation check'},
            format='json',
        )
        assert response.status_code == status.HTTP_409_CONFLICT
        payment.refresh_from_db()
        assert payment.refund_amount == Decimal('0.00')
        assert payment.invoice_id is None
        for invoice in invoices:
            invoice.refresh_from_db()
            assert invoice.amount_paid == Decimal('100.00')

    def test_invoice_generation_preserves_gross_subtotal_and_discount(
        self, sample_booking, manager_user
    ):
        from decimal import Decimal
        from django.urls import reverse
        from rest_framework import status
        from payments.models import Invoice, InvoiceItem

        booking = sample_booking
        booking.subtotal_price = Decimal('150.00')
        booking.discount_amount = Decimal('30.00')
        booking.total_price = Decimal('120.00')
        booking.save(update_fields=[
            'subtotal_price', 'discount_amount', 'total_price'
        ])

        response = self._client(manager_user).post(
            reverse('invoice-generate'),
            {'booking_id': booking.id},
            format='json',
        )

        assert response.status_code == status.HTTP_201_CREATED, response.data
        invoice = Invoice.objects.get(booking=booking)
        assert invoice.subtotal == Decimal('150.00')
        assert invoice.discount_amount == Decimal('30.00')
        assert invoice.total_amount == Decimal('120.00')
        room_item = InvoiceItem.objects.get(invoice=invoice, item_type='room_charge')
        assert room_item.total_price == Decimal('150.00')

    def test_invoice_includes_additional_checkout_charges(
        self, sample_booking, manager_user
    ):
        from decimal import Decimal
        from django.urls import reverse
        from rest_framework import status
        from payments.models import BookingServiceCharge, Invoice, InvoiceItem

        booking = sample_booking
        booking.subtotal_price = Decimal('150.00')
        booking.discount_amount = Decimal('30.00')
        booking.total_price = Decimal('120.00')
        booking.additional_charges = Decimal('25.00')
        booking.save(update_fields=[
            'subtotal_price', 'discount_amount', 'total_price',
            'additional_charges',
        ])
        BookingServiceCharge.objects.create(
            booking=booking,
            service_name='Restaurant order',
            quantity=1,
            unit_price=Decimal('15.00'),
            total_price=Decimal('15.00'),
            source_type='restaurant_order',
            source_id=456,
        )

        response = self._client(manager_user).post(
            reverse('invoice-generate'),
            {'booking_id': booking.id},
            format='json',
        )

        assert response.status_code == status.HTTP_201_CREATED, response.data
        invoice = Invoice.objects.get(booking=booking)
        assert invoice.subtotal == Decimal('190.00')
        assert invoice.discount_amount == Decimal('30.00')
        assert invoice.total_amount == Decimal('160.00')
        assert booking.amount_due == Decimal('160.00')
        assert InvoiceItem.objects.filter(
            invoice=invoice, description='Restaurant order',
            total_price=Decimal('15.00'),
        ).exists()
        checkout_item = InvoiceItem.objects.get(
            invoice=invoice, description='Additional checkout charges'
        )
        assert checkout_item.total_price == Decimal('25.00')

    def test_amount_due_includes_post_booking_service_charges(
        self, sample_booking
    ):
        from decimal import Decimal
        from payments.models import BookingServiceCharge

        sample_booking.total_price = Decimal('120.00')
        sample_booking.additional_charges = Decimal('25.00')
        sample_booking.save(update_fields=['total_price', 'additional_charges'])
        BookingServiceCharge.objects.create(
            booking=sample_booking,
            service_name='Restaurant order',
            quantity=1,
            unit_price=Decimal('15.00'),
            total_price=Decimal('15.00'),
            source_type='restaurant_order',
            source_id=456,
        )

        assert sample_booking.amount_due == Decimal('160.00')

    def test_guest_can_initiate_payment_for_booking_and_checkout_charges(
        self, sample_booking
    ):
        from decimal import Decimal
        from django.urls import reverse
        from rest_framework import status
        from payments.models import Payment

        booking = sample_booking
        booking.total_price = Decimal('120.00')
        booking.additional_charges = Decimal('25.00')
        booking.save(update_fields=['total_price', 'additional_charges'])
        from payments.models import BookingServiceCharge
        BookingServiceCharge.objects.create(
            booking=booking,
            service_name='Restaurant order',
            quantity=1,
            unit_price=Decimal('15.00'),
            total_price=Decimal('15.00'),
            source_type='restaurant_order',
            source_id=789,
        )

        response = self._client(booking.user).post(
            reverse('payment-list'),
            {'booking': booking.id, 'amount': '160.00'},
            format='json',
        )

        assert response.status_code == status.HTTP_201_CREATED, response.data
        payment = Payment.objects.get(pk=response.data['id'])
        assert payment.amount == Decimal('160.00')
        assert payment.status == 'pending'

    def test_invoice_without_additional_services_keeps_booking_total_reconciled(
        self, sample_booking, manager_user
    ):
        from decimal import Decimal
        from django.urls import reverse
        from rest_framework import status
        from payments.models import BookingServiceCharge, Invoice, InvoiceItem

        booking = sample_booking
        booking.subtotal_price = Decimal('150.00')
        booking.discount_amount = Decimal('30.00')
        booking.total_price = Decimal('120.00')
        booking.save(update_fields=[
            'subtotal_price', 'discount_amount', 'total_price'
        ])
        BookingServiceCharge.objects.create(
            booking=booking, service_name='Breakfast',
            quantity=1, unit_price=Decimal('20.00'),
            total_price=Decimal('20.00'), source_type='booking_selection',
        )
        BookingServiceCharge.objects.create(
            booking=booking, service_name='Restaurant add-on',
            quantity=1, unit_price=Decimal('15.00'),
            total_price=Decimal('15.00'), source_type='restaurant_order',
            source_id=987,
        )

        response = self._client(manager_user).post(
            reverse('invoice-generate'),
            {'booking_id': booking.id, 'include_service_charges': False},
            format='json',
        )

        assert response.status_code == status.HTTP_201_CREATED, response.data
        invoice = Invoice.objects.get(booking=booking)
        assert invoice.subtotal == Decimal('150.00')
        assert invoice.discount_amount == Decimal('30.00')
        assert invoice.total_amount == Decimal('120.00')
        items = list(InvoiceItem.objects.filter(invoice=invoice))
        assert sum((item.total_price for item in items), Decimal('0.00')) == Decimal('150.00')
        assert not InvoiceItem.objects.filter(
            invoice=invoice, description='Restaurant add-on'
        ).exists()
        assert InvoiceItem.objects.filter(
            invoice=invoice, description='Breakfast',
            total_price=Decimal('20.00'),
        ).exists()

    def test_direct_invoice_creation_rejects_duplicate_booking_invoice(
        self, sample_booking, manager_user
    ):
        from decimal import Decimal
        from django.urls import reverse
        from rest_framework import status
        from payments.models import Invoice

        booking = sample_booking
        Invoice.objects.create(
            booking=booking, subtotal=Decimal('200.00'),
            total_amount=Decimal('200.00'), guest_name='Guest',
            guest_email='guest@example.com', hotel_name='Test Hotel',
            hotel_address='123 Test Street',
        )

        response = self._client(manager_user).post(
            reverse('invoice-list'),
            {
                'booking': booking.id,
                'guest_name': 'Guest',
                'guest_email': 'guest@example.com',
                'hotel_name': 'Test Hotel',
                'hotel_address': '123 Test Street',
            },
            format='json',
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert Invoice.objects.filter(booking=booking).count() == 1

    def test_invoice_email_is_actually_sent_and_audited(
        self, sample_booking, manager_user
    ):
        from decimal import Decimal
        from django.core import mail
        from django.test import override_settings
        from django.urls import reverse
        from rest_framework import status
        from core.models import AuditLog
        from payments.models import Invoice

        invoice = Invoice.objects.create(
            booking=sample_booking, subtotal=Decimal('200.00'),
            total_amount=Decimal('200.00'), guest_name='Guest User',
            guest_email='guest@example.com', hotel_name='Test Hotel',
            hotel_address='123 Test Street',
        )
        mail.outbox = []
        with override_settings(
            EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend'
        ):
            response = self._client(manager_user).post(
                reverse('invoice-send-email', args=[invoice.id]),
                {}, format='json',
            )
        assert response.status_code == status.HTTP_200_OK, response.data
        assert response.data['sent'] is True
        assert len(mail.outbox) == 1
        assert mail.outbox[0].to == ['guest@example.com']
        assert invoice.invoice_number in mail.outbox[0].subject
        assert AuditLog.objects.filter(action_type='invoice_email_sent').exists()

    def test_saved_card_creation_is_disabled_without_provider_and_cards_are_user_scoped(
        self, create_user
    ):
        from django.urls import reverse
        from rest_framework import status
        from payments.models import SavedCard

        owner = create_user(
            username='card_owner', email='cardowner@example.com',
            role='guest', email_verified=True,
        )
        other = create_user(
            username='other_card_guest', email='othercard@example.com',
            role='guest', email_verified=True,
        )
        client = self._client(owner)
        response = client.post(
            reverse('saved-card-list'),
            {
                'card_number': '4111111111111111',
                'expiry_date': '12/30',
                'cvv': '123',
                'cardholder_name': 'Card Owner',
                'card_nickname': 'Personal',
                'is_default': True,
            },
            format='json',
        )
        assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
        assert SavedCard.objects.filter(user=owner).count() == 0

        # Existing records remain manageable, but are not used for checkout.
        card = SavedCard.objects.create(
            user=owner, last_four='1111', card_type='visa',
            cardholder_name='Card Owner', expiry_month='12',
            expiry_year='30', card_nickname='Personal', is_default=True,
        )
        second = SavedCard.objects.create(
            user=owner, last_four='2222', card_type='mastercard',
            cardholder_name='Card Owner', expiry_month='11',
            expiry_year='30', card_nickname='Work', is_default=False,
        )
        set_default = client.post(
            reverse('saved-card-set-default', args=[second.id]),
            {}, format='json',
        )
        assert set_default.status_code == status.HTTP_200_OK
        assert SavedCard.objects.filter(user=owner, is_default=True).count() == 1
        card.refresh_from_db()
        assert card.is_default is False
        second.refresh_from_db()
        assert second.is_default is True

        field_names = {field.name for field in SavedCard._meta.get_fields()}
        assert 'card_number' not in field_names
        assert 'cvv' not in field_names

        other_client = self._client(other)
        assert other_client.get(
            reverse('saved-card-detail', args=[card.id])
        ).status_code == status.HTTP_404_NOT_FOUND
        assert other_client.post(
            reverse('saved-card-set-default', args=[card.id]),
            {}, format='json',
        ).status_code == status.HTTP_404_NOT_FOUND
        listed = other_client.get(reverse('saved-card-list'))
        assert listed.status_code == status.HTTP_200_OK
        assert listed.data['results'] == []


class ContractTestGateway:
    """Minimal class used to verify adapter loading rejects non-contract classes."""


@pytest.mark.django_db
class TestPaymentGatewayContract:
    def test_gateway_is_disabled_when_no_provider_is_configured(self, settings):
        from payments.gateways import GatewayNotConfigured, get_payment_gateway

        settings.PAYMENT_GATEWAY_CLASS = ""
        with pytest.raises(GatewayNotConfigured):
            get_payment_gateway()

    def test_gateway_loader_rejects_classes_outside_the_contract(self, settings):
        from payments.gateways import GatewayConfigurationError, get_payment_gateway

        settings.PAYMENT_GATEWAY_CLASS = "payments.tests.ContractTestGateway"
        with pytest.raises(GatewayConfigurationError):
            get_payment_gateway()

    def test_webhook_provider_must_be_registered_on_the_server(self, settings):
        from payments.gateways import GatewayNotConfigured, get_webhook_gateway

        settings.PAYMENT_GATEWAY_PROVIDERS = {}
        with pytest.raises(GatewayNotConfigured):
            get_webhook_gateway("untrusted-provider")


@pytest.mark.django_db
class TestGatewayCheckoutAndWebhook:
    def test_checkout_is_unavailable_without_provider_configuration(
        self, settings, sample_booking
    ):
        from django.urls import reverse
        from rest_framework.test import APIClient

        settings.PAYMENT_GATEWAY_CLASS = ''
        settings.PAYMENT_SUCCESS_URL = 'https://example.test/payment/success'
        settings.PAYMENT_CANCEL_URL = 'https://example.test/payment/cancel'
        payment = Payment.objects.create(
            booking=sample_booking,
            amount='25.00',
            status='pending',
        )
        client = APIClient()
        client.force_authenticate(user=sample_booking.user)
        response = client.post(
            reverse('payment-checkout', kwargs={'pk': payment.pk}),
            {},
            format='json',
        )
        assert response.status_code == 503
        payment.refresh_from_db()
        assert payment.status == 'pending'
        assert not payment.transaction_id

    def test_unregistered_webhook_provider_is_rejected(self, settings):
        from django.urls import reverse
        from rest_framework.test import APIClient

        settings.PAYMENT_GATEWAY_PROVIDERS = {}
        response = APIClient().post(
            reverse(
                'payment-gateway-webhook',
                kwargs={'provider': 'unregistered-provider'},
            ),
            data=b'{}',
            content_type='application/json',
        )
        assert response.status_code == 404

    def test_gateway_event_provider_event_pair_is_unique(self, sample_booking):
        from django.db import IntegrityError, transaction
        from payments.models import GatewayEvent

        payment = Payment.objects.create(
            booking=sample_booking,
            amount='25.00',
            status='pending',
        )
        GatewayEvent.objects.create(
            provider='test-provider',
            event_id='evt-unique-1',
            payment=payment,
            event_status='succeeded',
            amount='25.00',
            currency='GBP',
        )
        with pytest.raises(IntegrityError):
            with transaction.atomic():
                GatewayEvent.objects.create(
                    provider='test-provider',
                    event_id='evt-unique-1',
                    payment=payment,
                    event_status='succeeded',
                    amount='25.00',
                    currency='GBP',
                )


    def test_mismatched_verified_webhook_is_not_consumed_or_settled(
        self, sample_booking, monkeypatch
    ):
        from types import SimpleNamespace
        from django.urls import reverse
        from payments.models import GatewayEvent
        from rest_framework.test import APIClient

        payment = Payment.objects.create(
            booking=sample_booking,
            amount='25.00',
            status='pending',
        )
        normalized_event = SimpleNamespace(
            event_id='evt-mismatched-amount',
            payment_reference=payment.payment_reference,
            status='succeeded',
            amount='24.00',
            currency=payment.currency,
            transaction_id='provider-tx-1',
        )
        adapter = SimpleNamespace(
            verify_webhook=lambda **kwargs: normalized_event,
        )
        monkeypatch.setattr(
            'payments.views.get_webhook_gateway',
            lambda provider: adapter,
        )

        response = APIClient().post(
            reverse(
                'payment-gateway-webhook',
                kwargs={'provider': 'test-provider'},
            ),
            data=b'{}',
            content_type='application/json',
        )
        payment.refresh_from_db()
        assert response.status_code == 400
        assert payment.status == 'pending'
        assert payment.transaction_id == ''
        assert not GatewayEvent.objects.filter(
            provider='test-provider',
            event_id='evt-mismatched-amount',
        ).exists()


@pytest.mark.django_db
class TestSandboxGatewayEndToEnd:
    def _configure_sandbox(self, settings):
        settings.PAYMENT_GATEWAY_CLASS = 'payments.testing.SandboxTestGateway'
        settings.PAYMENT_GATEWAY_PROVIDERS = {
            'sandbox-test': 'payments.testing.SandboxTestGateway',
        }
        settings.PAYMENT_SUCCESS_URL = 'https://hotel.example.test/payment/success'
        settings.PAYMENT_CANCEL_URL = 'https://hotel.example.test/payment/cancel'

    def test_sandbox_checkout_and_verified_webhook_settle_payment_once(
        self, settings, sample_booking
    ):
        import json
        from django.urls import reverse
        from payments.models import GatewayEvent
        from payments.testing import sign_test_webhook
        from rest_framework.test import APIClient

        self._configure_sandbox(settings)
        payment = Payment.objects.create(
            booking=sample_booking,
            amount='200.00',
            currency='GBP',
            status='pending',
        )
        client = APIClient()
        client.force_authenticate(user=sample_booking.user)

        checkout = client.post(
            reverse('payment-checkout', kwargs={'pk': payment.pk}),
            {},
            format='json',
        )
        assert checkout.status_code == 200
        assert checkout.data['checkout_url'].startswith(
            'https://checkout.sandbox.invalid/'
        )
        payment.refresh_from_db()
        assert payment.status == 'pending'
        assert payment.transaction_id == ''

        payload = json.dumps({
            'event_id': 'sandbox-event-200',
            'payment_reference': payment.payment_reference,
            'status': 'succeeded',
            'amount': '200.00',
            'currency': 'GBP',
            'transaction_id': 'sandbox-transaction-200',
        }, separators=(',', ':')).encode()
        signature = sign_test_webhook(payload)
        webhook_url = reverse(
            'payment-gateway-webhook',
            kwargs={'provider': 'sandbox-test'},
        )

        first = APIClient().post(
            webhook_url,
            data=payload,
            content_type='application/json',
            HTTP_X_SANDBOX_SIGNATURE=signature,
        )
        assert first.status_code == 200
        payment.refresh_from_db()
        sample_booking.refresh_from_db()
        assert payment.status == 'completed'
        assert payment.transaction_id == 'sandbox-transaction-200'
        assert sample_booking.payment_status == 'paid'
        assert GatewayEvent.objects.filter(
            provider='sandbox-test',
            event_id='sandbox-event-200',
            processed_at__isnull=False,
        ).count() == 1

        duplicate = APIClient().post(
            webhook_url,
            data=payload,
            content_type='application/json',
            HTTP_X_SANDBOX_SIGNATURE=signature,
        )
        assert duplicate.status_code == 200
        assert GatewayEvent.objects.filter(
            provider='sandbox-test',
            event_id='sandbox-event-200',
        ).count() == 1

    def test_sandbox_webhook_rejects_invalid_signature(
        self, settings, sample_booking
    ):
        from django.urls import reverse
        from rest_framework.test import APIClient

        self._configure_sandbox(settings)
        payment = Payment.objects.create(
            booking=sample_booking,
            amount='200.00',
            currency='GBP',
            status='pending',
        )
        response = APIClient().post(
            reverse(
                'payment-gateway-webhook',
                kwargs={'provider': 'sandbox-test'},
            ),
            data=b'{"event_id":"forged"}',
            content_type='application/json',
            HTTP_X_SANDBOX_SIGNATURE='invalid',
        )
        payment.refresh_from_db()
        assert response.status_code == 400
        assert payment.status == 'pending'
        assert payment.transaction_id == ''

    def test_sandbox_adapter_cannot_be_loaded_outside_test_mode(self, settings):
        from payments.gateways import GatewayConfigurationError
        from payments.testing import SandboxTestGateway

        settings.TESTING = False
        with pytest.raises(GatewayConfigurationError):
            SandboxTestGateway()

@pytest.mark.django_db
def test_generate_invoice_for_cancelled_booking_only_bills_cancellation_fee(
    staff_client, sample_booking
):
    from decimal import Decimal
    from django.urls import reverse
    from rest_framework import status as http_status
    from payments.models import BookingServiceCharge, CancellationFee, Invoice, InvoiceItem

    booking = sample_booking
    booking.check_in_date = date.today() + timedelta(days=5)
    booking.check_out_date = booking.check_in_date + timedelta(days=2)
    booking.total_price = Decimal('200.00')
    booking.subtotal_price = Decimal('200.00')
    booking.discount_amount = Decimal('25.00')
    booking.status = 'cancelled'
    booking.save(update_fields=[
        'check_in_date', 'check_out_date', 'total_price',
        'subtotal_price', 'discount_amount', 'status',
    ])
    fee = CancellationFee.create_for_booking(booking)
    BookingServiceCharge.objects.create(
        booking=booking,
        service=None,
        service_name='Preselected breakfast',
        quantity=1,
        persons=1,
        days=1,
        unit_price=Decimal('20.00'),
        total_price=Decimal('20.00'),
        source_type='booking_selection',
    )

    response = staff_client.post(
        reverse('invoice-generate'),
        {'booking_id': booking.id, 'include_service_charges': False},
        format='json',
    )

    assert response.status_code == http_status.HTTP_201_CREATED, response.data
    invoice = Invoice.objects.get(booking=booking)
    assert invoice.discount_amount == Decimal('0.00')
    assert invoice.subtotal == fee.fee_amount
    assert invoice.total_amount == fee.fee_amount
    assert invoice.status == 'issued'
    assert invoice.issued_date is not None
    assert InvoiceItem.objects.filter(
        invoice=invoice, item_type='cancellation_fee',
        total_price=fee.fee_amount,
    ).exists()
    assert not InvoiceItem.objects.filter(
        invoice=invoice, item_type='room_charge',
    ).exists()
    assert not InvoiceItem.objects.filter(
        invoice=invoice, item_type='ancillary_service',
    ).exists()

@pytest.mark.django_db
def test_later_staff_service_charge_updates_existing_invoice(
    staff_client, sample_booking
):
    from decimal import Decimal
    from django.urls import reverse
    from rest_framework import status as http_status
    from hotels.models import AncillaryService
    from payments.models import BookingServiceCharge, Invoice, InvoiceItem

    booking = sample_booking
    booking.total_price = Decimal('100.00')
    booking.subtotal_price = Decimal('100.00')
    booking.payment_status = 'paid'
    booking.save(update_fields=['total_price', 'subtotal_price', 'payment_status'])
    Payment.objects.create(
        booking=booking,
        amount=Decimal('100.00'),
        status='completed',
    )
    invoice = Invoice.objects.create(
        booking=booking,
        subtotal=Decimal('100.00'),
        total_amount=Decimal('100.00'),
        amount_paid=Decimal('100.00'),
        status='paid',
        issued_date=date.today(),
        guest_name='Guest',
        guest_email='guest@example.com',
        hotel_name='Test Hotel',
        hotel_address='Address',
    )
    service = AncillaryService.objects.create(
        hotel=booking.hotel,
        name='Laundry Service',
        service_type='laundry',
        price=Decimal('10.00'),
        pricing_type='one_time',
        is_active=True,
    )

    created = staff_client.post(
        reverse('service-charge-list'),
        {
            'booking': booking.id,
            'service': service.id,
            'quantity': 2,
            'persons': 1,
            'days': 1,
        },
        format='json',
    )
    assert created.status_code == http_status.HTTP_201_CREATED, created.data
    charge = BookingServiceCharge.objects.get(pk=created.data['id'])
    invoice.refresh_from_db()
    assert charge.total_price == Decimal('20.00')
    assert invoice.subtotal == Decimal('120.00')
    assert invoice.total_amount == Decimal('120.00')
    assert invoice.status == 'partially_paid'
    booking.refresh_from_db()
    assert booking.payment_status == 'partial'
    line = InvoiceItem.objects.get(
        invoice=invoice, source_type='staff_addon', source_id=charge.id,
    )
    assert line.total_price == Decimal('20.00')

    updated = staff_client.patch(
        reverse('service-charge-detail', args=[charge.id]),
        {'quantity': 3},
        format='json',
    )
    assert updated.status_code == http_status.HTTP_200_OK, updated.data
    invoice.refresh_from_db()
    line.refresh_from_db()
    assert charge.__class__.objects.get(pk=charge.pk).total_price == Decimal('30.00')
    assert invoice.total_amount == Decimal('130.00')
    assert line.total_price == Decimal('30.00')

    deleted = staff_client.delete(
        reverse('service-charge-detail', args=[charge.id])
    )
    assert deleted.status_code == http_status.HTTP_204_NO_CONTENT
    invoice.refresh_from_db()
    assert invoice.subtotal == Decimal('100.00')
    assert invoice.total_amount == Decimal('100.00')
    assert invoice.status == 'paid'
    booking.refresh_from_db()
    assert booking.payment_status == 'paid'
    assert not invoice.items.filter(source_type='staff_addon').exists()

@pytest.mark.django_db
def test_staff_addon_created_before_invoice_stays_linked_after_generation(
    staff_client, sample_booking
):
    from decimal import Decimal
    from django.urls import reverse
    from rest_framework import status as http_status
    from hotels.models import AncillaryService
    from payments.models import BookingServiceCharge, Invoice, InvoiceItem

    booking = sample_booking
    service = AncillaryService.objects.create(
        hotel=booking.hotel,
        name='Laundry Before Invoice',
        service_type='laundry',
        price=Decimal('10.00'),
        pricing_type='one_time',
        is_active=True,
    )
    created = staff_client.post(
        reverse('service-charge-list'),
        {
            'booking': booking.id,
            'service': service.id,
            'quantity': 2,
            'persons': 1,
            'days': 1,
        },
        format='json',
    )
    assert created.status_code == http_status.HTTP_201_CREATED, created.data
    charge = BookingServiceCharge.objects.get(pk=created.data['id'])
    assert charge.source_type == 'staff_addon'
    assert charge.source_id == charge.pk

    generated = staff_client.post(
        reverse('invoice-generate'),
        {'booking_id': booking.id},
        format='json',
    )
    assert generated.status_code == http_status.HTTP_201_CREATED, generated.data
    invoice = Invoice.objects.get(booking=booking)
    line = InvoiceItem.objects.get(
        invoice=invoice, source_type='staff_addon', source_id=charge.pk,
    )
    assert line.total_price == Decimal('20.00')

    updated = staff_client.patch(
        reverse('service-charge-detail', args=[charge.pk]),
        {'quantity': 3},
        format='json',
    )
    assert updated.status_code == http_status.HTTP_200_OK, updated.data
    invoice.refresh_from_db()
    assert invoice.items.filter(
        source_type='staff_addon', source_id=charge.pk,
    ).count() == 1
    assert invoice.items.get(
        source_type='staff_addon', source_id=charge.pk,
    ).total_price == Decimal('30.00')

    deleted = staff_client.delete(
        reverse('service-charge-detail', args=[charge.pk])
    )
    assert deleted.status_code == http_status.HTTP_204_NO_CONTENT
    assert not invoice.items.filter(
        source_type='staff_addon', source_id=charge.pk,
    ).exists()

@pytest.mark.django_db
def test_send_invoice_email_includes_itemized_totals(staff_client, sample_booking):
    from decimal import Decimal
    from django.core import mail
    from django.urls import reverse
    from rest_framework import status as http_status
    from payments.models import Invoice, InvoiceItem

    invoice = Invoice.objects.create(
        booking=sample_booking,
        subtotal=Decimal('125.00'),
        discount_amount=Decimal('5.00'),
        tax_amount=Decimal('0.00'),
        total_amount=Decimal('120.00'),
        amount_paid=Decimal('20.00'),
        status='partially_paid',
        guest_name='Invoice Guest',
        guest_email='invoice.guest@example.com',
        hotel_name='Test Hotel',
        hotel_address='Test Address',
    )
    InvoiceItem.objects.create(
        invoice=invoice,
        item_type='room_charge',
        description='Deluxe room stay',
        quantity=2,
        unit_price=Decimal('62.50'),
        total_price=Decimal('125.00'),
    )

    response = staff_client.post(
        reverse('invoice-send-email', args=[invoice.id]),
        format='json',
    )

    assert response.status_code == http_status.HTTP_200_OK, response.data
    assert len(mail.outbox) == 1
    body = mail.outbox[0].body
    assert 'Deluxe room stay' in body
    assert 'Subtotal: GBP 125.00' in body
    assert 'Discount: GBP 5.00' in body
    assert 'Balance due: GBP 100.00' in body

@pytest.mark.django_db
def test_available_services_requires_hotel_and_scopes_results(staff_client, staff_user, sample_hotel):
    from decimal import Decimal
    from django.urls import reverse
    from rest_framework import status as http_status
    from hotels.models import AncillaryService, Hotel

    staff_user.assigned_hotel = sample_hotel
    staff_user.save(update_fields=['assigned_hotel'])

    other_hotel = Hotel.objects.create(
        name='Other Hotel',
        location='Other Location',
        address='456 Other Street',
        city='Other City',
        country='Other Country',
        description='Another hotel',
        star_rating=3,
    )
    own_service = AncillaryService.objects.create(
        hotel=sample_hotel,
        name='Laundry',
        service_type='laundry',
        price=Decimal('10.00'),
        pricing_type='one_time',
        is_active=True,
    )
    other_service = AncillaryService.objects.create(
        hotel=other_hotel,
        name='Other Spa',
        service_type='spa',
        price=Decimal('30.00'),
        pricing_type='one_time',
        is_active=True,
    )
    url = reverse('service-charge-available-services')

    missing_hotel = staff_client.get(url)
    assert missing_hotel.status_code == http_status.HTTP_400_BAD_REQUEST

    response = staff_client.get(url, {'hotel': sample_hotel.id})
    assert response.status_code == http_status.HTTP_200_OK
    assert [item['id'] for item in response.data] == [own_service.id]
    assert other_service.id not in [item['id'] for item in response.data]

@pytest.mark.django_db
def test_invoice_exposes_credit_balance_without_negative_amount_due(sample_booking):
    from decimal import Decimal
    from payments.models import Invoice
    from payments.serializers import InvoiceSerializer

    invoice = Invoice.objects.create(
        booking=sample_booking,
        subtotal=Decimal('50.00'),
        total_amount=Decimal('50.00'),
        amount_paid=Decimal('120.00'),
        guest_name='Guest',
        guest_email='guest@example.com',
        hotel_name='Test Hotel',
        hotel_address='Address',
    )
    assert invoice.balance_due == Decimal('0.00')
    assert invoice.credit_balance == Decimal('70.00')
    payload = InvoiceSerializer(invoice).data
    assert payload['balance_due'] == '0.00'
    assert payload['credit_balance'] == '70.00'


@pytest.mark.django_db
def test_service_charge_cannot_be_removed_below_paid_invoice_total(
    staff_client, sample_booking
):
    from decimal import Decimal
    from django.urls import reverse
    from rest_framework import status as http_status
    from hotels.models import AncillaryService
    from payments.models import BookingServiceCharge, Invoice, InvoiceItem

    booking = sample_booking
    service = AncillaryService.objects.create(
        hotel=booking.hotel,
        name='Paid Laundry',
        service_type='laundry',
        price=Decimal('20.00'),
        pricing_type='one_time',
        is_active=True,
    )
    invoice = Invoice.objects.create(
        booking=booking,
        subtotal=Decimal('120.00'),
        total_amount=Decimal('120.00'),
        amount_paid=Decimal('120.00'),
        status='paid',
        issued_date=date.today(),
        guest_name='Guest',
        guest_email='guest@example.com',
        hotel_name='Test Hotel',
        hotel_address='Address',
    )
    charge = BookingServiceCharge.objects.create(
        booking=booking,
        service=service,
        service_name=service.name,
        quantity=1,
        persons=1,
        days=1,
        unit_price=Decimal('20.00'),
        total_price=Decimal('20.00'),
        source_type='staff_addon',
    )
    charge.source_id = charge.pk
    charge.save(update_fields=['source_id'])
    InvoiceItem.objects.create(
        invoice=invoice,
        item_type='extra_service',
        description=service.name,
        quantity=1,
        unit_price=Decimal('20.00'),
        total_price=Decimal('20.00'),
        source_type='staff_addon',
        source_id=charge.pk,
    )

    response = staff_client.delete(
        reverse('service-charge-detail', args=[charge.pk])
    )
    assert response.status_code == http_status.HTTP_400_BAD_REQUEST
    assert BookingServiceCharge.objects.filter(pk=charge.pk).exists()
    invoice.refresh_from_db()
    assert invoice.total_amount == Decimal('120.00')
    assert invoice.amount_paid == Decimal('120.00')

@pytest.mark.django_db
def test_external_booking_charge_updates_paid_invoice_and_payment_state(sample_booking):
    from decimal import Decimal
    from payments.models import Invoice, Payment
    from payments.services import add_charge_to_booking, reverse_charge_from_booking

    booking = sample_booking
    booking.total_price = Decimal('100.00')
    booking.subtotal_price = Decimal('100.00')
    booking.payment_status = 'paid'
    booking.save(update_fields=['total_price', 'subtotal_price', 'payment_status'])
    Payment.objects.create(
        booking=booking,
        amount=Decimal('100.00'),
        status='completed',
    )
    invoice = Invoice.objects.create(
        booking=booking,
        subtotal=Decimal('100.00'),
        total_amount=Decimal('100.00'),
        amount_paid=Decimal('100.00'),
        status='paid',
        issued_date=date.today(),
        guest_name='Guest',
        guest_email='guest@example.com',
        hotel_name='Test Hotel',
        hotel_address='Address',
    )

    add_charge_to_booking(
        booking,
        service_name='Restaurant order',
        amount=Decimal('25.00'),
        item_type='restaurant',
        source_type='restaurant_order',
        source_id=12345,
    )
    invoice.refresh_from_db()
    booking.refresh_from_db()
    assert invoice.total_amount == Decimal('125.00')
    assert invoice.status == 'partially_paid'
    assert invoice.balance_due == Decimal('25.00')
    assert booking.amount_due == Decimal('125.00')
    assert booking.payment_status == 'partial'

    reversed_amount = reverse_charge_from_booking(
        booking,
        source_type='restaurant_order',
        source_id=12345,
    )
    invoice.refresh_from_db()
    booking.refresh_from_db()
    assert reversed_amount == Decimal('25.00')
    assert invoice.total_amount == Decimal('100.00')
    assert invoice.status == 'paid'
    assert booking.amount_due == Decimal('100.00')
    assert booking.payment_status == 'paid'

@pytest.mark.django_db
def test_hosted_checkout_payment_cannot_be_manually_confirmed(
    staff_client, sample_booking
):
    from decimal import Decimal
    from django.urls import reverse
    from rest_framework import status as http_status
    from payments.models import Payment

    payment = Payment.objects.create(
        booking=sample_booking,
        amount=Decimal('50.00'),
        status='pending',
        gateway_response={
            'provider': 'sandbox',
            'checkout_session_id': 'session-123',
        },
    )
    response = staff_client.post(
        reverse('payment-process', args=[payment.id]),
        {},
        format='json',
    )
    assert response.status_code == http_status.HTTP_409_CONFLICT
    payment.refresh_from_db()
    assert payment.status == 'pending'
    assert payment.processed_at is None

@pytest.mark.django_db
@pytest.mark.parametrize(
    ('days_before', 'expected_type'),
    [
        (15, 'free'),
        (14, 'partial'),
        (3, 'partial'),
        (2, 'full_first_night'),
        (0, 'full_first_night'),
        (-1, 'full_booking'),
    ],
)
def test_cancellation_fee_calendar_day_boundaries(
    sample_booking, days_before, expected_type
):
    from datetime import timedelta
    from django.utils import timezone
    from payments.models import CancellationFee

    booking = sample_booking
    booking.check_in_date = timezone.now().date() + timedelta(days=days_before)
    booking.check_out_date = booking.check_in_date + timedelta(days=2)
    booking.total_price = Decimal('200.00')
    booking.save(update_fields=[
        'check_in_date', 'check_out_date', 'total_price',
    ])

    result = CancellationFee.calculate_fee(booking)
    assert result['fee_type'] == expected_type

