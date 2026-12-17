# Payment gateway integration contract

## Current state

The payment module now defines a provider-neutral adapter contract. No concrete
provider is configured, and online checkout remains unavailable until a reviewed
provider adapter is explicitly configured. The contract itself does not charge
money and does not simulate successful payments.

## Adapter responsibilities

Every provider adapter must:

1. Create a hosted checkout session for an existing pending payment.
2. Return the provider session identifier and hosted checkout URL.
3. Verify webhook signatures using that provider's documented algorithm and the
   exact raw request body before normalizing an event.
4. Normalize provider event identifiers, payment references, amount, currency,
   transaction identifiers, and event status.
5. Support idempotent refund requests using the supplied idempotency key.
6. Avoid collecting, logging, or storing PAN, CVV/CVC, or raw card expiry data.

## Configuration

PAYMENT_GATEWAY_CLASS is reserved for the explicitly selected checkout adapter.
PAYMENT_GATEWAY_PROVIDERS is a server-side mapping of provider keys to adapter
classes for webhook resolution. Neither setting is populated by default.

Never accept a Python class path, provider secret, or adapter choice from an API
request. Provider credentials must be supplied through deployment environment
secrets and must never be committed to the repository.

## Settlement rules for the next implementation step

A browser redirect is not proof of payment. Only a signature-verified provider
event may settle a gateway payment. The next step must persist provider event IDs
with a uniqueness constraint, verify payment reference, amount and currency,
lock payment/invoice/booking rows, and process each event exactly once.

The existing staff-confirmation workflow remains separate. A test double may be
used in automated tests, but no successful mock provider may be enabled in a
normal application runtime.

## Compliance note

Using hosted checkout can reduce the card-data scope handled by this application.
It does not, by itself, establish PCI DSS compliance. The selected provider's
integration requirements and the merchant's applicable PCI DSS obligations must
be reviewed before any real deployment.


## Implemented API flow

- An authenticated guest or authorized hotel user can request
  `POST /api/payments/payments/{id}/checkout/`. The server creates a hosted
  checkout session through the configured adapter and returns its HTTPS URL.
- Providers send callbacks to
  `POST /api/payments/webhooks/{provider}/`. The adapter must verify the raw
  request signature before returning a normalized event.
- Verified events are persisted in `GatewayEvent`. A database uniqueness
  constraint on provider plus event ID prevents replayed callbacks from
  settling the same payment more than once.
- Successful events must match the payment reference, exact amount and
  currency, and the remaining booking/invoice balance before settlement.
- Checkout stays unavailable when no adapter and return URLs are configured.
  No provider is enabled by default.

## Deployment configuration

The application reads these server-side settings from its environment:

- `PAYMENT_GATEWAY_CLASS`: dotted Python path to the checkout adapter.
- `PAYMENT_GATEWAY_PROVIDERS_JSON`: JSON object mapping provider keys to
  adapter class paths for webhook verification.
- `PAYMENT_SUCCESS_URL` and `PAYMENT_CANCEL_URL`: trusted HTTPS return URLs.

Do not place provider secrets in these settings unless the adapter specifically
reads them from a dedicated secret variable. Never commit credentials.
