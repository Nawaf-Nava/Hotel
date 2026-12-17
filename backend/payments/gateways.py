"""Provider-neutral payment gateway contracts.

No concrete provider is enabled by default. A real adapter must implement the
provider's documented hosted-checkout and webhook-signature protocols.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any, Mapping, Optional


class GatewayNotConfigured(Exception):
    """Raised when no payment gateway adapter is configured."""


class GatewayConfigurationError(Exception):
    """Raised when the configured adapter does not satisfy the gateway contract."""


@dataclass(frozen=True)
class CheckoutSession:
    """A hosted checkout session returned by a payment provider."""

    provider_session_id: str
    checkout_url: str
    expires_at: Optional[datetime] = None


@dataclass(frozen=True)
class VerifiedGatewayEvent:
    """A provider event after successful provider-specific signature verification."""

    event_id: str
    payment_reference: str
    status: str
    amount: Decimal
    currency: str
    transaction_id: str = ""
    occurred_at: Optional[datetime] = None
    metadata: Optional[Mapping[str, Any]] = None


class PaymentGateway(ABC):
    """Contract implemented by each provider-specific adapter.

    Implementations must use hosted checkout. They must never request or store
    raw PAN/CVV data. Webhook verification must use the provider's documented
    signature scheme against the exact raw request body.
    """

    provider_name = ""

    @abstractmethod
    def create_checkout_session(
        self,
        *,
        payment,
        success_url: str,
        cancel_url: str,
        idempotency_key: str,
    ) -> CheckoutSession:
        """Create a hosted checkout session for an existing pending payment."""

    @abstractmethod
    def verify_webhook(
        self,
        *,
        headers: Mapping[str, str],
        raw_body: bytes,
    ) -> VerifiedGatewayEvent:
        """Verify the provider signature and return a normalized event."""

    @abstractmethod
    def create_refund(
        self,
        *,
        payment,
        amount: Decimal,
        idempotency_key: str,
    ) -> Mapping[str, Any]:
        """Request a provider refund and return a normalized provider response."""


def _load_adapter(dotted_path: str):
    from django.utils.module_loading import import_string

    try:
        adapter_class = import_string(dotted_path)
    except (ImportError, AttributeError, ValueError) as exc:
        raise GatewayConfigurationError(
            "The configured payment gateway adapter could not be loaded."
        ) from exc

    if not isinstance(adapter_class, type) or not issubclass(adapter_class, PaymentGateway):
        raise GatewayConfigurationError(
            "The configured payment gateway adapter must inherit PaymentGateway."
        )
    return adapter_class


def get_payment_gateway():
    """Return the explicitly configured adapter; never fall back to a fake gateway."""
    from django.conf import settings

    dotted_path = getattr(settings, "PAYMENT_GATEWAY_CLASS", "")
    if not dotted_path:
        raise GatewayNotConfigured(
            "No payment gateway is configured. Online checkout is unavailable."
        )
    return _load_adapter(dotted_path)()


def get_webhook_gateway(provider_key: str):
    """Resolve a webhook adapter from server-side configuration only."""
    from django.conf import settings

    providers = getattr(settings, "PAYMENT_GATEWAY_PROVIDERS", {})
    dotted_path = providers.get(provider_key) if isinstance(providers, dict) else None
    if not dotted_path:
        raise GatewayNotConfigured("The requested payment provider is not configured.")
    adapter = _load_adapter(dotted_path)()
    if adapter.provider_name != provider_key:
        raise GatewayConfigurationError(
            "The configured adapter provider name does not match its registry key."
        )
    return adapter
