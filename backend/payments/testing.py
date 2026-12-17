"""Test-only payment gateway adapter.

This adapter never contacts a payment network and must never be enabled outside
Django test execution. Its .invalid checkout URL is deliberately non-routable.
"""

import hashlib
import hmac
import json
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from django.conf import settings

from .gateways import (
    CheckoutSession,
    GatewayConfigurationError,
    PaymentGateway,
    VerifiedGatewayEvent,
)


class SandboxTestGateway(PaymentGateway):
    provider_name = "sandbox-test"
    _TEST_SECRET = b"hotel-management-test-only-webhook-secret"

    def __init__(self):
        if not getattr(settings, "TESTING", False):
            raise GatewayConfigurationError(
                "The sandbox test adapter is available only during test execution."
            )

    def create_checkout_session(
        self,
        *,
        payment,
        success_url,
        cancel_url,
        idempotency_key,
    ):
        if payment.status != "pending":
            raise ValueError("Sandbox checkout requires a pending payment.")
        if not idempotency_key or idempotency_key != payment.payment_reference:
            raise ValueError("A stable payment reference is required as idempotency key.")
        session_id = f"sandbox_{payment.payment_reference.lower()}"
        return CheckoutSession(
            provider_session_id=session_id,
            checkout_url=f"https://checkout.sandbox.invalid/session/{session_id}",
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=15),
        )

    def verify_webhook(self, *, headers, raw_body):
        supplied_signature = headers.get("X-Sandbox-Signature", "")
        expected_signature = hmac.new(
            self._TEST_SECRET, raw_body, hashlib.sha256
        ).hexdigest()
        if not supplied_signature or not hmac.compare_digest(
            supplied_signature, expected_signature
        ):
            raise ValueError("Invalid sandbox test signature.")

        try:
            payload = json.loads(raw_body.decode("utf-8"))
            return VerifiedGatewayEvent(
                event_id=str(payload["event_id"]),
                payment_reference=str(payload["payment_reference"]),
                status=str(payload["status"]),
                amount=Decimal(str(payload["amount"])),
                currency=str(payload["currency"]),
                transaction_id=str(payload.get("transaction_id", "")),
            )
        except (KeyError, TypeError, ValueError, UnicodeDecodeError) as exc:
            raise ValueError("Malformed sandbox test event.") from exc

    def create_refund(self, *, payment, amount, idempotency_key):
        if not idempotency_key or Decimal(str(amount)) <= 0:
            raise ValueError("A positive refund amount and idempotency key are required.")
        return {
            "provider": self.provider_name,
            "status": "simulated",
            "payment_reference": payment.payment_reference,
            "amount": str(Decimal(str(amount))),
            "idempotency_key": idempotency_key,
            "external_effect": False,
        }


def sign_test_webhook(raw_body: bytes) -> str:
    """Sign a test payload; this helper is intentionally unavailable as a live secret."""
    return hmac.new(
        SandboxTestGateway._TEST_SECRET, raw_body, hashlib.sha256
    ).hexdigest()
