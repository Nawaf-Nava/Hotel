# Project Status

Last updated: 2026-12-16

## 1. System Overview

The Hotel Management System (HMS) remains a **modular monolith** built with:

- **Backend:** Django + Django REST Framework, PostgreSQL, Redis, Celery/Celery Beat, JWT authentication.
- **Frontend:** React 19 + Vite 7 + Material UI + Axios.
- **Infrastructure:** Docker Compose with Gunicorn, unprivileged nginx, hardened PostgreSQL/Redis services and a TLS-ready edge proxy.
- **CI/DevSecOps:** GitHub Actions workflows for backend lint/tests/security, Docker build/Compose validation, Bandit, pip-audit, OWASP Dependency-Check, ZAP baseline, and optional SonarQube.

Local apps: `authentication`, `hotels`, `bookings`, `payments`, `restaurants`, `guest_services`, `staff`, `reports`, `core`.

## 2. Implemented Modules

| Area | Status | Implementation |
|------|--------|----------------|
| Authentication | Complete | JWT access/refresh with rotation + blacklist, Argon2 password hashing, complexity validators, account lockout (5 attempts / 15 minutes, cache + DB fallback), guest email verification, password expiry for staff roles, password change/reset, TOTP 2FA + backup codes + email OTP for staff/manager/admin. |
| RBAC & hotel isolation | Complete | Shared `core/permissions.py` helpers (`can_manage_hotel`, `accessible_hotels`, `HasModuleRole`, module/role matrix). Unassigned staff get access only in single-hotel deployments; multi-hotel deployments deny until assignment. Query and object-level hotel scoping across bookings, payments, invoices, reports, hotels, restaurants, guest services and staff. |
| Hotels / Rooms / Bookings | Functional | Hotel, room, room type, pricing, seasonal pricing, policies, amenities, galleries, ancillary services. Server-side booking pricing in `bookings/pricing.py`; client-supplied prices/status/payment fields are ignored or read-only. Booking cancel with fee calculation, available rooms, check-in, check-out and no-show actions with audit logging. |
| Payments & Invoices | Functional | Payment recording limited to booking owner or authorised hotel staff, amount must be positive and not exceed outstanding balance; payments are immutable except admin; refunds manager/admin-only validated against the remaining refundable balance inside a transaction, update booking/invoice balances and write audit logs. Pending payment processing tolerates multiple invoices, invoice email actually sends via configured mail backend and is audited. Invoices generated from server-side booking/charge data with source tracing. Saved cards store only last 4 digits, card type and encrypted cardholder/expiry/token data; CVV is validated and never stored, create responses expose only safe fields and default card selection is unique per user. |
| Restaurants / POS / Room Service | Complete | New `restaurants` app with restaurants, menu categories, menu items, tables, inventory and orders. Server-side order pricing, atomic stock consumption/restoration, validated order status transitions, guest room-service restricted to own active booking and hotel, POS settlement with server amount verification, room-charge adapter, cancellation reversal and audit logging. Guest catalog restricted to hotels where the guest has bookings. |
| Extra / Guest Services | Complete | New `guest_services` app: service requests (`requested → approved/scheduled/assigned/in_progress/completed`), status history logs, guest cancellation, staff assignment scoped to hotel, server-side pricing/quantity validation, room charge and cancellation reversal through shared payment ledger helpers. |
| Staff & Scheduling | Complete | New `staff` app: departments, positions and shifts; manager/admin master data management scoped to managed hotels, shift overlap and time validation, staff see only their own shifts and can check in/out; audit logs on shift actions. |
| Reports | Scoped | Occupancy, revenue, guest demographics, dashboard summary and service popularity endpoints under `/api/reports/`; queries scoped to user-accessible hotels and manager/admin only. |
| Audit & Notifications | Complete | Append-only-by-API `AuditLog` with actor/target/hotel/IP/severity/metadata, admin-only `/api/audit-logs/` with action/severity/hotel/actor/success filters and flexible page size; `core.audit.log_event` also emits JSON to the `security` logger. Notification API remains available. |
| Frontend Integration | Implemented | Real service clients for restaurants, guest services, staff and audit. Pages: Restaurant POS / room service, Guest Services (guest + staff), Staff Scheduling, Audit Logs. Routes wired in `App.jsx`; demo routes/imports removed; sidebar and guest Hero menu updated. |
| Security Configuration | Complete | Production-safe settings defaults (`DEBUG=False`, required `SECRET_KEY`, `FIELD_ENCRYPTION_KEY`, JWT secret env, explicit CORS/CSRF origins, HSTS/SSL redirect/secure cookies outside DEBUG/testing, nosniff/referrer/frame/COOP headers, upload size limits, password validators, throttling defaults, non-root containers). |
| DevSecOps & Infrastructure | Implemented | Multi-stage non-root backend image with Gunicorn + healthcheck, unprivileged nginx frontend image with CSP/security headers and API proxy, read-only containers with dropped capabilities, internal network for DB/Redis, dev and prod Compose overrides, TLS edge nginx config, hardened CI workflows and scanner config (blocking pip-audit and npm audit gates). |
| Documentation | Complete | This `project-documentation/` set. |

## 3. API Surfaces Added

- `/api/restaurants/` — restaurants, menu-categories, menu-items, inventory, tables, orders (`update_status`, `charge_to_booking`, `mark_paid`).
- `/api/guest-services/` — requests (`update_status`, `cancel`, `assign`, `charge_to_booking`).
- `/api/staff/` — departments, positions, shifts (`check_in`, `check_out`, `update_status`).
- `/api/audit-logs/` — admin-only read-only audit trail.
- `/health/` — unauthenticated liveness endpoint returning only `{"status": "ok"}`.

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
# 152 passed, 9 warnings
```

Test distribution: authentication 40, bookings 20, core 11, guest_services 15, hotels 24, payments 6, reports 5, restaurants 16, staff 15.

### Frontend

- Service modules and `useNotification` passed `node --check` syntax validation.
- New pages and routes were inspected and API field/path usage reconciled with backend routers/serializers.
- A full `npm ci` / `npm run build` could **not** be completed in this environment because the npm registry request timed out; `frontend/Dockerfile.frontend` performs `npm ci` and `npm run build` in CI/Docker builds.

## 5. Known Limitations & Next Steps

1. **Payment gateway:** payments are internal ledger records; no external PSP/card-network integration exists. Saved cards are tokenised locally for display only and should be replaced by PSP tokens in production.
2. **Audit immutability:** append-only is enforced at the API layer (read-only viewset, no update/delete routes). A database trigger/role restriction to prevent direct DB mutation is recommended for defence in depth.
3. **Monitoring stack:** structured `security` JSON logs and container healthchecks exist; Prometheus/Grafana/Sentry/log-shipping agents are not yet wired in Compose and should be added per deployment environment.
4. **Auth rate limiting:** global anon/user throttles and account lockout are active; the `auth` scoped rate (`THROTTLE_AUTH`) is configured but login protection currently relies on the global anonymous throttle plus 5-attempt lockout. Attaching `ScopedRateThrottle` per auth endpoint with test-safe limits is a recommended follow-up.
5. **Frontend automated tests:** no component/e2e test suite (Vitest/Playwright) exists yet; backend API coverage is the primary automated protection.
6. **Production secrets:** `.env.examples` is a template; real secrets must come from a secret manager or CI/CD environment and must never be committed.
