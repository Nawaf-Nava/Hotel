# PCI DSS Compliance Notes — Payments Subsystem

Last updated: 2026-12-17

This document describes how the Hotel Management System (HMS) keeps payment
card handling out of PCI DSS scope through a **hosted-checkout (SAQ-A)**
architecture, and lists the controls that support that position.

## 1. Scope Position

- **No cardholder data is accepted, transmitted, processed or stored** by the
  HMS backend or frontend. There is no PAN, CVV/CVC, track data or PIN entry
  field anywhere in the application.
- Online payments are created as `pending` ledger records in the HMS and then
  redirected to the payment provider's **hosted Checkout page** (Stripe
  Checkout in the reference adapter). Card entry happens entirely on the
  provider's PCI-certified infrastructure.
- The HMS stores only non-sensitive payment metadata: internal
  `payment_reference`, amount, currency, status, provider session/event IDs and
  an audited gateway response summary. No raw provider responses are logged.
- Saved cards (`SavedCard` model) are a local display-only convenience: only
  masked last 4 digits, card type and Fernet-encrypted cardholder/expiry/token
  fields are kept; CVV is validated and discarded, never persisted. For
  production card-on-file charging, replace these local references with
  provider-issued payment-method tokens.
- The default configuration ships with **no gateway enabled**
  (`PAYMENT_GATEWAY_CLASS=''`). Checkout remains unavailable until an operator
  explicitly configures an adapter and its credentials.

## 2. Stripe Hosted-Checkout Adapter

Implementation: `backend/payments/providers/stripe_gateway.py`
(`StripeGateway`, based only on the Python standard library).

| Interaction | Endpoint | Behaviour |
|-------------|----------|-----------|
| Create checkout | `POST /api/payments/payments/{id}/checkout/` → `POST {STRIPE_API_BASE}/v1/checkout/sessions` | Requires a `pending` payment, server-computed amount, configured HTTPS `PAYMENT_SUCCESS_URL` / `PAYMENT_CANCEL_URL`, and idempotency key = `payment_reference`. Returns an HTTPS `checkout_url` only. |
| Webhook settlement | `POST /api/payments/webhooks/stripe/` | Verifies `Stripe-Signature` HMAC-SHA256 over `timestamp.payload` with a 300-second replay tolerance, rejects malformed/stale signatures, confirms amount/currency/reference, and updates the ledger idempotently. |
| Refund | `POST /api/payments/payments/{id}/refund/` (manager/admin only) | Uses provider refund when configured; no card data is exchanged with the browser. |

Security controls in the adapter:

- HTTPS-only API base (`STRIPE_API_BASE` must start with `https://`).
- `STRIPE_SECRET_KEY` must be present and resemble a Stripe secret key; it is
  never returned in API responses or logs.
- Provider HTTP errors are mapped to generic messages without echoing response
  bodies that may contain sensitive data.
- Webhook signature uses `hmac.compare_digest`; missing signature, age outside
  tolerance, or invalid digest is rejected and raised as a security alert
  (`SecurityAlert`) with audit logging. Unverified events are never granted a
  hotel scope.
- Webhook processing is transaction-safe and idempotent via `GatewayEvent`.

## 3. Configuration

Environment variables (see `.env.examples`):

| Variable | Purpose |
|----------|---------|
| `PAYMENT_GATEWAY_CLASS` | Empty by default. Set to `payments.providers.stripe_gateway.StripeGateway` to enable hosted checkout. |
| `STRIPE_SECRET_KEY` | Stripe secret API key (`sk_...`) from a secret manager in production. |
| `STRIPE_WEBHOOK_SECRET` | Stripe webhook signing secret (`whsec_...`). |
| `STRIPE_API_BASE` | Defaults to `https://api.stripe.com`; must remain HTTPS. |
| `PAYMENT_GATEWAY_PROVIDERS_JSON` | Optional JSON map of provider name to adapter class path for webhook routing. |
| `PAYMENT_SUCCESS_URL`, `PAYMENT_CANCEL_URL` | HTTPS return URLs for hosted checkout redirects. |

Operational guidance:

- Restrict access to Stripe dashboard keys and rotate keys/secrets on exposure.
- Configure the webhook endpoint with TLS and subscribe only to required
  Checkout/Payment events.
- Run the app behind TLS termination with HSTS enabled (production defaults
  already enforce secure cookies and SSL redirect outside DEBUG/testing).

## 4. Security Controls Supporting PCI DSS

| PCI DSS requirement area | HMS controls | Evidence |
|--------------------------|--------------|----------|
| Build and maintain a secure network | Non-root containers, read-only filesystems, dropped capabilities, internal DB/Redis network, unprivileged nginx with security headers | Docker/Compose/nginx configs, CI checks |
| Protect stored account data | No PAN/CVV storage; Fernet field encryption for saved-card metadata and 2FA secrets; secrets from environment | `core/fields.py`, `payments/models.py` |
| Maintain a vulnerability management program | Argon2 password hashing, dependency pins, CI `pip-audit`, `npm audit`, Bandit, OWASP Dependency-Check | `.github/workflows/` |
| Implement strong access control | RBAC with role/hotel scoping; payments immutable except admin; refunds manager/admin only; admin-only audit and monitoring endpoints | `core/permissions.py`, `payments/views.py`, tests |
| Regularly monitor and test networks | Audit logs for payment/gateway events, `SecurityAlert` on webhook failures/invalid signatures, monitoring overview endpoint, rate limits/lockout | `core/alerts.py`, `payments/views.py`, tests |
| Maintain an information security policy | Security documentation set and incident response plan | `project-documentation/` |

## 5. Verification

Automated tests:

- `backend/payments/test_stripe_gateway.py` — adapter contract, configuration
  validation, hosted checkout, provider error handling, webhook signature
  verification (valid/tampered/stale), refunds, and security alert creation.
- `backend/payments/tests.py` — payment ledger integrity, refunds, charges and
  authorization checks.
- `backend/core/test_alerts_monitoring.py` — alert storage, acknowledgement,
  hotel scoping and monitoring snapshot.

Run the full suite with:

```bash
cd backend
DEBUG=True DB_ENGINE=django.db.backends.sqlite3 RDS_DB_NAME=/tmp/hms_test.sqlite3 \
  python -m pytest -o addopts='--no-migrations -q --tb=short' -p no:cacheprovider
```

## 6. Residual Requirements & Assumptions

1. **SAQ-A validation**: the hotel operator must confirm the provider's current
   PCI DSS attestation and complete the appropriate Self-Assessment
   Questionnaire for their merchant account.
2. **Saved cards**: local masked-card records are for display only and mean
   those records must not be used to process card-not-present transactions.
   Migrate to provider payment-method tokens before enabling card-on-file.
3. **Webhook secret management**: `STRIPE_WEBHOOK_SECRET` must be provisioned
   and rotated; when missing, webhook verification fails closed (503/400) and
   raises an alert.
4. **Hosting provider scope**: infrastructure hosting the HMS must meet the
   operator's shared-responsibility obligations; Compose hardening is a
   baseline, not a substitute for provider certification.
5. **Log retention**: audit logs, gateway events and alerts should be shipped
   to a tamper-resistant SIEM with at least one-year retention per policy.
6. **Card-data prohibition**: never add raw card fields to React forms,
   serializers, models or logs; any future direct card processing would move
   the deployment into a much larger PCI DSS scope.
