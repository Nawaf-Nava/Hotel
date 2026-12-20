# Project Status

Last updated: 2026-12-20

## 1. System Overview

The Hotel Management System (HMS) remains a **modular monolith** built with:

- **Backend:** Django + Django REST Framework, MySQL for the current host-based local setup; PostgreSQL is available in container deployment configuration. Redis, Celery/Celery Beat and JWT authentication are supported.
- **Frontend:** React 19 + Vite 7 + Material UI + Axios.
- **Infrastructure:** Docker Compose with Gunicorn, unprivileged nginx, hardened database/Redis services and a TLS-ready edge proxy.
- **CI/DevSecOps:** GitHub Actions workflows for backend lint/tests/security, Docker build/Compose validation, Bandit, pip-audit, OWASP Dependency-Check, ZAP baseline, and optional SonarQube.

Local apps: `authentication`, `hotels`, `bookings`, `payments`, `restaurants`, `guest_services`, `staff`, `reports`, `room_access`, `core`.

## 1.1 Execution Modes

- **Local development and academic demonstration:** Django and Vite run directly on the host operating system. The current local setup uses MySQL and Redis as native system services; SQLite/LocMem are limited development fallbacks.
- **Container deployment:** Docker Compose remains part of the project for the secure deployment phase, with separate base, development and production configurations.
- Running the application locally outside containers does not replace the required Docker deployment evidence. Both modes must remain available and documented.

## 2. Implemented Modules

| Area | Status | Implementation |
|------|--------|----------------|
| Authentication | Complete | JWT access/refresh with rotation + blacklist, Argon2 password hashing, complexity validators, account lockout (5 attempts / 15 minutes, cache + DB fallback), guest email verification, password expiry for staff roles, password change/reset, TOTP 2FA + backup codes + email OTP for staff/manager/admin. |
| RBAC & hotel isolation | Complete | Shared `core/permissions.py` helpers (`can_manage_hotel`, `accessible_hotels`, `HasModuleRole`, module/role matrix). Unassigned staff get access only in single-hotel deployments; multi-hotel deployments deny until assignment. Query and object-level hotel scoping across bookings, payments, invoices, reports, hotels, restaurants, guest services and staff. |
| Hotels / Rooms / Bookings | Functional | Hotel, room, room type, pricing, seasonal pricing, policies, amenities, galleries, ancillary services. Server-side booking pricing in `bookings/pricing.py`; client-supplied prices/status/payment fields are ignored or read-only. Booking cancel with fee calculation, available rooms, check-in, check-out and no-show actions with audit logging. |
| Payments & Invoices | Functional | Payment recording limited to booking owner or authorised hotel staff, amount must be positive and not exceed outstanding balance; payments are immutable except admin; refunds manager/admin-only validated against the remaining refundable balance inside a transaction, update booking/invoice balances and write audit logs. Pending payment processing tolerates multiple invoices, invoice email actually sends via configured mail backend and is audited. Invoices generated from server-side booking/charge data with source tracing. Saved cards store only last 4 digits, card type and encrypted cardholder/expiry/token data; CVV is validated and never stored, create responses expose only safe fields and default card selection is unique per user. Optional Stripe hosted-checkout adapter (disabled by default) with signed webhook verification, idempotent settlement, refunds and webhook-failure security alerts; see `../01_requirements/PCI_DSS_COMPLIANCE.md`. |
| Restaurants / POS / Room Service | Complete | `restaurants` app with restaurants, menu categories, menu items, tables, inventory and orders. Server-side order pricing, atomic stock consumption/restoration, validated order status transitions, guest room-service restricted to own active booking and hotel, POS settlement with server amount verification, room-charge adapter, cancellation reversal and audit logging. Guest catalog restricted to hotels where the guest has bookings. Buffet sessions and reservations (`/api/restaurants/buffet-sessions/`, `/buffet-bookings/`) enforce seat capacity, lifecycle transitions (`confirm`, `check_in`, `complete`, `no_show`, `cancel`), room charging and charge reversal. |
| Extra / Guest Services | Complete | `guest_services` app: service requests (`requested → approved/scheduled/assigned/in_progress/completed`), status history logs, guest cancellation, staff assignment scoped to hotel, server-side pricing/quantity validation, room charge and cancellation reversal through shared payment ledger helpers. Facilities (jacuzzi, spa, transport, tours, entertainment...) with capacity-aware bookings/availability and room charging; laundry price lists and orders with express surcharge, status lifecycle, room charging and reversal. |
| Staff & Scheduling | Complete | `staff` app: departments, positions and shifts; manager/admin master data management scoped to managed hotels, shift overlap and time validation, staff see only their own shifts and can check in/out; audit logs on shift actions. |
| Smart Locks & Room Access | Complete | New `room_access` app: SmartLock registry per room (provider adapter with local virtual provider), time-limited encrypted `RoomAccessCredential` PIN/mobile-key/key-card issuance automatically on check-in and revocation on checkout/cancel/no-show, automated rotation, lock sync/unlock commands, and an audited `LockEvent` trail. Tamper/access-denied/battery-low events raise `SecurityAlert` notifications and audit logs. |
| Reporting & Administration | Complete | Reports scoped to accessible hotels; admin monitoring overview (`/api/monitoring/overview/`) with database/cache health, usage counts, 24h security metrics, recent alerts/audit events; real-time `SecurityAlert` center with filtering, acknowledgement, login-lockout and webhook-failure alerts plus notification emission. |
| Reports | Scoped | Occupancy, revenue, guest demographics, dashboard summary and service popularity endpoints under `/api/reports/`; queries scoped to user-accessible hotels and manager/admin only. |
| Audit & Notifications | Complete | Append-only-by-API `AuditLog` with actor/target/hotel/IP/severity/metadata, admin-only `/api/audit-logs/` with action/severity/hotel/actor/success filters and flexible page size; `core.audit.log_event` also emits JSON to the `security` logger. Notification API remains available. |
| Frontend Integration | Implemented | Real service clients for restaurants (incl. buffet), guest services (requests, facilities, laundry), staff, audit, smart locks and security alerts/monitoring. Pages: Restaurant POS / room service with Buffet tab, Guest Services (tabs for requests/facilities/laundry), Staff Scheduling, Smart Locks & Access, Security Center, Audit Logs. Routes wired in `App.jsx`; sidebar, layout and notification polling include security alert badge. Pricing dashboard aligned to the `promo-codes` API. |
| Security Configuration | Complete | Production-safe settings defaults (`DEBUG=False`, required `SECRET_KEY`, `FIELD_ENCRYPTION_KEY`, JWT secret env, explicit CORS/CSRF origins, HSTS/SSL redirect/secure cookies outside DEBUG/testing, nosniff/referrer/frame/COOP headers, upload size limits, password validators, throttling defaults, non-root containers). |
| DevSecOps & Infrastructure | Implemented | Multi-stage non-root backend image with Gunicorn + healthcheck, unprivileged nginx frontend image with CSP/security headers and API proxy, read-only containers with dropped capabilities, internal network for DB/Redis, dev and prod Compose overrides, TLS edge nginx config, hardened CI workflows and scanner config (blocking pip-audit and npm audit gates). |
| Documentation | Complete | This `project-documentation/` set. |

## 3. API Surfaces Added

- `/api/restaurants/` — restaurants, menu-categories, menu-items, inventory, tables, orders (`update_status`, `charge_to_booking`, `mark_paid`), buffet-sessions, buffet-bookings (`confirm`, `check_in`, `complete`, `no_show`, `cancel`, `charge_to_booking`).
- `/api/guest-services/` — requests (`update_status`, `cancel`, `assign`, `charge_to_booking`), facilities, facility-bookings (`availability`, status actions, `charge_to_booking`), laundry-prices, laundry-orders (`update_status`, `cancel`, `charge_to_booking`).
- `/api/staff/` — departments, positions, shifts (`check_in`, `check_out`, `update_status`).
- `/api/room-access/` — locks (`sync`, `unlock`), credentials (`issue`, `revoke`, `rotate`, `mine`), events (`record`).
- `/api/bookings/promo-codes/` — promotional code CRUD (managers/admins write).
- `/api/payments/payments/{id}/checkout/` and `/api/payments/webhooks/<provider>/` — optional hosted-checkout adapter and signed webhook endpoint.
- `/api/security-alerts/` — staff-scoped alerts (`unacknowledged_count`, `acknowledge`); `/api/monitoring/overview/` admin monitoring snapshot.
- `/api/audit-logs/` — admin-only read-only audit trail.
- `/health/` — unauthenticated liveness endpoint returning only `{"status": "ok"}`.
- `/api/auth/privacy/export/` — authenticated, throttled export of the requesting user's profile, bookings, invoices and payment summaries; secrets, card tokens, gateway payloads and staff security data are excluded. Account erasure and retention automation remain policy-dependent work.

## 4. Verification Results

### Backend

Executed locally with the available test environment (Django 6.1.4 in `/tmp/testvenv`; project requirements pin Django `>=5.2.0,<6.0`, CI installs the pinned range):

```bash
DEBUG=True DB_ENGINE=django.db.backends.sqlite3 RDS_DB_NAME=/tmp/hms_test.sqlite3 \
  /tmp/testvenv/bin/python manage.py check
# System check identified no issues (0 silenced).

DEBUG=True DB_ENGINE=django.db.backends.sqlite3 RDS_DB_NAME=/tmp/hms_test.sqlite3 \
  /tmp/testvenv/bin/python manage.py makemigrations --check --dry-run
# No changes detected

DEBUG=True DB_ENGINE=django.db.backends.sqlite3 RDS_DB_NAME=/tmp/hms_test.sqlite3 \
  /tmp/testvenv/bin/python -m pytest -o addopts='--no-migrations -q --tb=short' -p no:cacheprovider
# 267 passed
```

Test distribution includes authentication, bookings (incl. promo codes), core (incl. alerts/monitoring), guest_services (incl. facilities/laundry), hotels, payments (incl. Stripe gateway), reports, restaurants (incl. buffet), room_access and staff.

### Frontend

- Service modules and new pages were reconciled with backend routers/serializers (field names, action URLs, status transitions).
- `npm run build` completed successfully during the 2026-12-20 documentation review. Vite reported a large minified chunk warning; the build itself succeeded. No frontend component/e2e test suite is configured.

### Latest documentation-review checks (2026-12-20)

- Python syntax compilation passed for the edited audit and Django settings modules.
- `git diff --check` passed.
- Backend automated tests were not rerun in this review. The previously recorded 267-pass run used Django 6.1.4 although project requirements constrain Django to `<6.0`; rerun under the supported environment before using that count as current evidence.

## 5. Known Limitations & Next Steps

1. **Payment gateway:** hosted Checkout is available through the optional Stripe adapter but disabled until configured. Saved cards are tokenised locally for display only and should be replaced by PSP payment-method tokens in production (see `../01_requirements/PCI_DSS_COMPLIANCE.md`).
2. **Audit immutability:** append-only is enforced at the API layer (read-only viewset, no update/delete routes). A database trigger/role restriction to prevent direct DB mutation is recommended for defence in depth.
3. **Monitoring stack:** structured `security` JSON logs, in-app security alerts and admin monitoring snapshot exist; Prometheus/Grafana/Sentry/log-shipping agents are not yet wired in Compose and should be added per deployment environment.
4. **Auth rate limiting:** global anon/user throttles and account lockout are active; the `auth` scoped rate (`THROTTLE_AUTH`) is configured but login protection currently relies on the global anonymous throttle plus 5-attempt lockout. Attaching `ScopedRateThrottle` per auth endpoint with test-safe limits is a recommended follow-up.
5. **Frontend automated tests:** no component/e2e test suite (Vitest/Playwright) exists yet; backend API coverage is the primary automated protection.
6. **Production secrets:** `.env.examples` is a template; real secrets must come from a secret manager or CI/CD environment and must never be committed.
