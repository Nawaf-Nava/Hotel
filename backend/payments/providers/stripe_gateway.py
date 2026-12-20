"""Stripe hosted-checkout adapter (PCI DSS SAQ-A scope).

Card data never reaches this application: guests are redirected to Stripe's
hosted Checkout page and payment settlement relies on signed webhook events.
The adapter uses only the Python standard library so no extra dependency is
required; it is disabled unless ``PAYMENT_GATEWAY_CLASS`` (and the webhook
provider registry) are explicitly configured by deployment operators.
"""

import hashlib
import hmac
import json
import time
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from urllib.error import HTTPError, URLError
<<<<<<< HEAD
from urllib.parse import urlencode, urlparse
=======
from urllib.parse import urlencode, urlsplit
>>>>>>> 77d3f0ec26c4fe80d16525f9772ca1bfa1668589
from urllib.request import Request, urlopen

from django.conf import settings # pyright: ignore[reportMissingModuleSource]

from payments.gateways import (
    CheckoutSession,
    GatewayConfigurationError,
    PaymentGateway,
    VerifiedGatewayEvent,
)


class StripeProviderError(Exception):
    """Raised when Stripe returns an error or an invalid response."""


def _minor_units(amount) -> int:
    value = Decimal(str(amount)).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
    if value <= 0:
        raise ValueError('Amount must be positive.')
    return int(value * 100)


def _major_units(amount_minor) -> Decimal:
    value = Decimal(str(amount_minor)) / Decimal('100')
    return value.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)


class StripeGateway(PaymentGateway):
    """Stripe Checkout Sessions + webhook + refund adapter."""

    provider_name = 'stripe'
    SIGNATURE_TOLERANCE_SECONDS = 300

    def __init__(self):
        self.secret_key = str(
            getattr(settings, 'STRIPE_SECRET_KEY', '') or ''
        ).strip()
        self.webhook_secret = str(
            getattr(settings, 'STRIPE_WEBHOOK_SECRET', '') or ''
        ).strip()
        self.api_base = str(
            getattr(settings, 'STRIPE_API_BASE', 'https://api.stripe.com')
            or 'https://api.stripe.com'
        ).rstrip('/')

    def _require_secret_key(self):
        if not self.secret_key:
            raise GatewayConfigurationError(
                'STRIPE_SECRET_KEY is not configured.'
            )
        if not self.secret_key.startswith('sk_'):
            raise GatewayConfigurationError(
                'STRIPE_SECRET_KEY does not look like a Stripe secret key.'
            )
<<<<<<< HEAD
        parsed_base = urlparse(self.api_base)
        if (
            parsed_base.scheme != 'https'
            or parsed_base.hostname != 'api.stripe.com'
            or parsed_base.port is not None
            or parsed_base.username is not None
            or parsed_base.password is not None
            or parsed_base.path not in ('', '/')
            or parsed_base.query
            or parsed_base.fragment
        ):
            raise GatewayConfigurationError(
                'STRIPE_API_BASE must be the official https://api.stripe.com origin.'
=======
        try:
            parsed_api_base = urlsplit(self.api_base)
            valid_api_base = (
                parsed_api_base.scheme == 'https'
                and bool(parsed_api_base.hostname)
                and parsed_api_base.username is None
                and parsed_api_base.password is None
                and not parsed_api_base.query
                and not parsed_api_base.fragment
            )
        except ValueError:
            valid_api_base = False
        if not valid_api_base:
            raise GatewayConfigurationError(
                'STRIPE_API_BASE must be a valid HTTPS URL without credentials, query, or fragment.'
>>>>>>> 77d3f0ec26c4fe80d16525f9772ca1bfa1668589
            )

    def _request(self, method, path, *, form=None, idempotency_key=None, timeout=15):
        self._require_secret_key()
        data = None
        headers = {
            'Authorization': f'Bearer {self.secret_key}',
            'Accept': 'application/json',
        }
        if form is not None:
            data = urlencode(form, doseq=True).encode('utf-8')
            headers['Content-Type'] = 'application/x-www-form-urlencoded'
        if idempotency_key:
            headers['Idempotency-Key'] = str(idempotency_key)[:255]
        request = Request(
            f'{self.api_base}{path}',
            data=data,
            headers=headers,
            method=method,
        )
        try:
            with urlopen(request, timeout=timeout) as response:  # nosec B310: HTTPS-only API base is validated above.
                raw = response.read()
        except HTTPError as exc:
            # Never echo provider bodies that might contain sensitive data.
            raise StripeProviderError(
                f'Stripe request failed with HTTP {exc.code}.'
            ) from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise StripeProviderError('Stripe is currently unreachable.') from exc
        try:
            payload = json.loads(raw.decode('utf-8'))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise StripeProviderError('Stripe returned an invalid response.') from exc
        if not isinstance(payload, dict):
            raise StripeProviderError('Stripe returned an invalid response.')
        return payload

    def create_checkout_session(
        self,
        *,
        payment,
        success_url,
        cancel_url,
        idempotency_key,
    ):
        self._require_secret_key()
        if payment.status != 'pending':
            raise ValueError('Stripe checkout requires a pending payment.')
        if not idempotency_key:
            raise ValueError('An idempotency key is required.')
        currency = (payment.currency or '').lower()
        if len(currency) != 3 or not currency.isalpha():
            raise ValueError('Payment currency is invalid.')
        form = {
            'mode': 'payment',
            'success_url': success_url,
            'cancel_url': cancel_url,
            'client_reference_id': payment.payment_reference,
            'metadata[payment_reference]': payment.payment_reference,
            'line_items[0][quantity]': '1',
            'line_items[0][price_data][currency]': currency,
            'line_items[0][price_data][unit_amount]': str(
                _minor_units(payment.amount)
            ),
            'line_items[0][price_data][product_data][name]': (
                f'Hotel booking settlement {payment.payment_reference}'
            ),
        }
        payload = self._request(
            'POST', '/v1/checkout/sessions',
            form=form, idempotency_key=idempotency_key,
        )
        session_id = str(payload.get('id') or '')
        checkout_url = str(payload.get('url') or '')
        if not session_id or not checkout_url:
            raise StripeProviderError('Stripe did not return a checkout session.')
        expires_at = None
        if payload.get('expires_at'):
            try:
                expires_at = datetime.fromtimestamp(
                    int(payload['expires_at']), tz=timezone.utc
                )
            except (TypeError, ValueError):
                expires_at = None
        return CheckoutSession(
            provider_session_id=session_id[:200],
            checkout_url=checkout_url,
            expires_at=expires_at,
        )

    def verify_webhook(self, *, headers, raw_body):
        if not self.webhook_secret:
            raise GatewayConfigurationError(
                'STRIPE_WEBHOOK_SECRET is not configured.'
            )
        signature_header = ''
        for key, value in dict(headers).items():
            if str(key).lower() == 'stripe-signature':
                signature_header = str(value)
                break
        if not signature_header or not raw_body:
            raise ValueError('Missing Stripe signature or payload.')

        timestamp = None
        signatures = []
        for part in signature_header.split(','):
            if '=' not in part:
                continue
            key, value = part.strip().split('=', 1)
            if key == 't':
                try:
                    timestamp = int(value)
                except ValueError:
                    raise ValueError('Invalid Stripe signature timestamp.')
            elif key == 'v1':
                signatures.append(value)
        if timestamp is None or not signatures:
            raise ValueError('Malformed Stripe signature header.')
        now = int(time.time())
        if abs(now - timestamp) > self.SIGNATURE_TOLERANCE_SECONDS:
            raise ValueError('Stripe signature timestamp is outside tolerance.')

        signed_payload = (
            f'{timestamp}.'.encode('ascii') + raw_body
        )
        expected = hmac.new(
            self.webhook_secret.encode('utf-8'),
            signed_payload,
            hashlib.sha256,
        ).hexdigest()
        if not any(
            hmac.compare_digest(expected, candidate) for candidate in signatures
        ):
            raise ValueError('Invalid Stripe webhook signature.')

        try:
            event = json.loads(raw_body.decode('utf-8'))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError('Malformed Stripe event payload.') from exc
        if not isinstance(event, dict):
            raise ValueError('Malformed Stripe event payload.')

        event_id = str(event.get('id') or '').strip()
        event_type = str(event.get('type') or '').strip()
        data_object = (event.get('data') or {}).get('object') or {}
        if not event_id or not isinstance(data_object, dict):
            raise ValueError('Stripe event is missing required fields.')

        metadata = data_object.get('metadata') or {}
        payment_reference = (
            metadata.get('payment_reference')
            or data_object.get('client_reference_id')
            or ''
        )
        currency = str(data_object.get('currency') or '').upper()
        amount_minor = data_object.get('amount_total')
        if amount_minor is None:
            amount_minor = data_object.get('amount_received')
        if amount_minor is None:
            amount_minor = data_object.get('amount')
        if amount_minor is None:
            raise ValueError('Stripe event does not contain an amount.')

        success_events = {
            'checkout.session.completed',
            'checkout.session.async_payment_succeeded',
            'payment_intent.succeeded',
            'charge.succeeded',
        }
        failed_events = {
            'checkout.session.expired',
            'checkout.session.async_payment_failed',
            'payment_intent.payment_failed',
            'payment_intent.canceled',
            'charge.failed',
        }
        if event_type in success_events:
            status = 'succeeded'
        elif event_type in failed_events:
            status = 'failed'
        else:
            status = event_type or 'ignored'

        transaction_id = str(
            data_object.get('payment_intent')
            or data_object.get('id')
            or ''
        )

        occurred_at = None
        if event.get('created'):
            try:
                occurred_at = datetime.fromtimestamp(
                    int(event['created']), tz=timezone.utc
                )
            except (TypeError, ValueError):
                occurred_at = None

        return VerifiedGatewayEvent(
            event_id=event_id[:200],
            payment_reference=str(payment_reference),
            status=status,
            amount=_major_units(amount_minor),
            currency=currency,
            transaction_id=transaction_id[:100],
            occurred_at=occurred_at,
            metadata={
                'event_type': event_type,
                'livemode': bool(event.get('livemode', False)),
            },
        )

    def create_refund(self, *, payment, amount, idempotency_key):
        self._require_secret_key()
        if not idempotency_key:
            raise ValueError('An idempotency key is required.')
        amount_minor = _minor_units(amount)
        if amount_minor <= 0:
            raise ValueError('Refund amount must be positive.')
        form = {
            'amount': str(amount_minor),
            'metadata[payment_reference]': payment.payment_reference,
        }
        if payment.transaction_id:
            form['payment_intent'] = payment.transaction_id
        payload = self._request(
            'POST', '/v1/refunds',
            form=form, idempotency_key=idempotency_key,
        )
        if not payload.get('id'):
            raise StripeProviderError('Stripe did not return a refund id.')
        return {
            'provider': self.provider_name,
            'status': str(payload.get('status') or 'pending'),
            'refund_id': str(payload.get('id')),
            'amount': str(_major_units(payload.get('amount', amount_minor))),
            'currency': str(payload.get('currency') or payment.currency).upper(),
        }
