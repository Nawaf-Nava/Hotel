"""Tests for the Stripe hosted-checkout adapter and webhook alerting."""

import hashlib
import hmac
import io
import json
import time
from decimal import Decimal
from urllib.error import HTTPError
from urllib.parse import parse_qs

import pytest

from payments.gateways import CheckoutSession, GatewayConfigurationError, PaymentGateway
from payments.models import Payment
from payments.providers.stripe_gateway import StripeGateway, StripeProviderError


class _FakeResponse:
    def __init__(self, payload):
        self._payload = json.dumps(payload).encode()

    def read(self):
        return self._payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def _sign(secret, payload, timestamp):
    signed = f'{timestamp}.'.encode() + payload
    digest = hmac.new(
        secret.encode(), signed, hashlib.sha256
    ).hexdigest()
    return f't={timestamp},v1={digest}'


@pytest.fixture
def stripe_gateway(settings):
    settings.STRIPE_SECRET_KEY = 'sk_test_fake_key_for_unit_tests'
    settings.STRIPE_WEBHOOK_SECRET = 'whsec_test_secret'
    settings.STRIPE_API_BASE = 'https://api.stripe.com'
    return StripeGateway()


@pytest.fixture
def pending_payment(sample_booking):
    return Payment.objects.create(
        booking=sample_booking,
        amount=Decimal('125.50'),
        currency='gbp',
        status='pending',
    )


def test_stripe_gateway_satisfies_payment_gateway_contract():
    assert issubclass(StripeGateway, PaymentGateway)
    assert StripeGateway.provider_name == 'stripe'


def test_stripe_gateway_requires_secret_key(settings):
    settings.STRIPE_SECRET_KEY = ''
    with pytest.raises(GatewayConfigurationError):
        StripeGateway().create_checkout_session(
            payment=object(),
            success_url='https://example.com/ok',
            cancel_url='https://example.com/cancel',
            idempotency_key='key-1',
        )

def test_stripe_gateway_rejects_unsafe_api_base(settings):
    settings.STRIPE_SECRET_KEY = 'sk_test_fake_key_for_unit_tests'
    settings.STRIPE_API_BASE = 'http://api.stripe.com'
    with pytest.raises(GatewayConfigurationError, match='official https://api.stripe.com origin'):
        StripeGateway()._require_secret_key()

    settings.STRIPE_API_BASE = 'https://user:password@api.stripe.com'
    with pytest.raises(GatewayConfigurationError, match='official https://api.stripe.com origin'):
        StripeGateway()._require_secret_key()



def test_create_checkout_session_uses_hosted_checkout(
    monkeypatch, stripe_gateway, pending_payment
):
    captured = {}

    def fake_urlopen(request, timeout=None):
        captured['url'] = request.full_url
        captured['method'] = request.get_method()
        captured['headers'] = dict(request.header_items())
        captured['body'] = request.data.decode()
        return _FakeResponse({
            'id': 'cs_test_123',
            'url': 'https://checkout.stripe.com/pay/cs_test_123',
            'expires_at': int(time.time()) + 3600,
        })

    monkeypatch.setattr(
        'payments.providers.stripe_gateway.urlopen', fake_urlopen
    )
    session = stripe_gateway.create_checkout_session(
        payment=pending_payment,
        success_url='https://hotel.example/pay/success',
        cancel_url='https://hotel.example/pay/cancel',
        idempotency_key='checkout-key-1',
    )
    assert isinstance(session, CheckoutSession)
    assert session.provider_session_id == 'cs_test_123'
    assert session.checkout_url == 'https://checkout.stripe.com/pay/cs_test_123'
    assert session.expires_at is not None
    assert captured['url'] == 'https://api.stripe.com/v1/checkout/sessions'
    assert captured['headers']['Authorization'] == (
        'Bearer sk_test_fake_key_for_unit_tests'
    )
    assert captured['headers']['Idempotency-key'] == 'checkout-key-1'
    form = parse_qs(captured['body'])
    assert form['mode'] == ['payment']
    assert form['line_items[0][price_data][unit_amount]'] == ['12550']
    assert form['line_items[0][price_data][currency]'] == ['gbp']
    assert form['metadata[payment_reference]'] == [pending_payment.payment_reference]
    assert 'card_number' not in captured['body']


def test_create_checkout_session_surfaces_provider_errors(
    monkeypatch, stripe_gateway, pending_payment
):
    def failing_urlopen(request, timeout=None):
        raise HTTPError(
            request.full_url, 402, 'Payment Required', {}, io.BytesIO(b'{"error":"card_secret"}')
        )

    monkeypatch.setattr(
        'payments.providers.stripe_gateway.urlopen', failing_urlopen
    )
    with pytest.raises(StripeProviderError) as exc_info:
        stripe_gateway.create_checkout_session(
            payment=pending_payment,
            success_url='https://hotel.example/ok',
            cancel_url='https://hotel.example/cancel',
            idempotency_key='checkout-key-2',
        )
    assert '402' in str(exc_info.value)
    assert 'card_secret' not in str(exc_info.value)


def test_verify_webhook_accepts_valid_signature_and_normalizes_success(
    stripe_gateway, pending_payment
):
    payload = json.dumps({
        'id': 'evt_test_success',
        'type': 'checkout.session.completed',
        'created': int(time.time()),
        'livemode': False,
        'data': {
            'object': {
                'id': 'cs_test_123',
                'payment_intent': 'pi_test_456',
                'amount_total': 12550,
                'currency': 'gbp',
                'metadata': {
                    'payment_reference': pending_payment.payment_reference,
                },
            }
        },
    }).encode()
    timestamp = int(time.time())
    signature = _sign('whsec_test_secret', payload, timestamp)
    event = stripe_gateway.verify_webhook(
        headers={'Stripe-Signature': signature}, raw_body=payload,
    )
    assert event.event_id == 'evt_test_success'
    assert event.payment_reference == pending_payment.payment_reference
    assert event.status == 'succeeded'
    assert event.amount == Decimal('125.50')
    assert event.currency == 'GBP'
    assert event.transaction_id == 'pi_test_456'


def test_verify_webhook_normalizes_failed_events(stripe_gateway, pending_payment):
    payload = json.dumps({
        'id': 'evt_test_fail',
        'type': 'checkout.session.async_payment_failed',
        'data': {
            'object': {
                'id': 'cs_test_fail',
                'payment_intent': 'pi_test_fail',
                'amount_total': 12550,
                'currency': 'gbp',
                'client_reference_id': pending_payment.payment_reference,
            }
        },
    }).encode()
    signature = _sign('whsec_test_secret', payload, int(time.time()))
    event = stripe_gateway.verify_webhook(
        headers={'Stripe-Signature': signature}, raw_body=payload,
    )
    assert event.status == 'failed'
    assert event.amount == Decimal('125.50')


def test_verify_webhook_rejects_tampered_payload_and_stale_signature(
    stripe_gateway, pending_payment
):
    payload = json.dumps({
        'id': 'evt_test_tamper',
        'type': 'checkout.session.completed',
        'data': {'object': {
            'amount_total': 12550,
            'currency': 'gbp',
            'metadata': {'payment_reference': pending_payment.payment_reference},
        }},
    }).encode()
    timestamp = int(time.time())
    signature = _sign('whsec_test_secret', payload, timestamp)

    with pytest.raises(ValueError):
        stripe_gateway.verify_webhook(
            headers={'Stripe-Signature': signature},
            raw_body=payload.replace(b'12550', b'10000'),
        )
    stale = _sign('whsec_test_secret', payload, timestamp - 3600)
    with pytest.raises(ValueError):
        stripe_gateway.verify_webhook(
            headers={'Stripe-Signature': stale}, raw_body=payload,
        )
    with pytest.raises(ValueError):
        stripe_gateway.verify_webhook(
            headers={'Stripe-Signature': signature}, raw_body=payload + b' ',
        )


def test_create_refund_posts_amount_in_minor_units(
    monkeypatch, stripe_gateway, pending_payment
):
    captured = {}

    def fake_urlopen(request, timeout=None):
        captured['url'] = request.full_url
        captured['body'] = request.data.decode()
        return _FakeResponse({
            'id': 're_test_789',
            'status': 'succeeded',
            'amount': 5050,
            'currency': 'gbp',
        })

    monkeypatch.setattr(
        'payments.providers.stripe_gateway.urlopen', fake_urlopen
    )
    refund = stripe_gateway.create_refund(
        payment=pending_payment,
        amount=Decimal('50.50'),
        idempotency_key='refund-key-1',
    )
    assert refund['provider'] == 'stripe'
    assert refund['refund_id'] == 're_test_789'
    assert refund['amount'] == '50.50'
    assert 'amount=5050' in captured['body']
    assert captured['url'] == 'https://api.stripe.com/v1/refunds'


@pytest.mark.django_db
def test_invalid_stripe_webhook_raises_security_alert(
    settings, sample_booking
):
    from django.urls import reverse
    from rest_framework.test import APIClient
    from core.models import SecurityAlert

    settings.STRIPE_SECRET_KEY = 'sk_test_fake_key_for_unit_tests'
    settings.STRIPE_WEBHOOK_SECRET = 'whsec_test_secret'
    settings.STRIPE_API_BASE = 'https://api.stripe.test'
    settings.PAYMENT_GATEWAY_PROVIDERS = {
        'stripe': 'payments.providers.stripe_gateway.StripeGateway',
    }
    response = APIClient().post(
        reverse('payment-gateway-webhook', kwargs={'provider': 'stripe'}),
        data=b'{"id":"evt_forged"}',
        content_type='application/json',
        HTTP_STRIPE_SIGNATURE='t=1,v1=deadbeef',
    )
    assert response.status_code == 400
    alert = SecurityAlert.objects.get(source='payments.webhook')
    assert alert.category == 'payment'
    assert alert.severity == 'warning'
    # Unverified payloads are not trusted to choose a hotel scope.
    assert alert.hotel_id is None
