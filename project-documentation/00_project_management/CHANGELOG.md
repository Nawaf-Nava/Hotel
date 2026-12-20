# Changelog

All notable changes are documented here. Date format: YYYY-MM-DD.

## [Unreleased] — 2026-12-20

### Documentation organization

- Grouped project documentation into folders for requirements, architecture/threat modeling, implementation, testing, deployment, monitoring/incident response, final submissions, and project management.
- Added the documentation index at `../README.md` and updated the final technical report and repository links to reflect the new layout.
- Recorded current evidence gaps explicitly so templates, historical checks, and planned cloud/SIEM work are not described as completed production evidence.

## [Unreleased] — 2026-12-16

### Security & Configuration

- Hardened Django settings: production requires `SECRET_KEY` and `FIELD_ENCRYPTION_KEY`; debug/testing use ephemeral keys only. Added secure proxy handling, HSTS/SSL redirect/secure cookies outside debug/testing, explicit CORS/CSRF origins, security headers, upload size limits, Argon2 password hasher, JWT rotation/blacklist and throttling defaults.
- Added `ComplexityPasswordValidator`.
- Replaced hard-coded `seed_data` credentials with environment variables or generated strong one-time passwords printed to the console; `--clear` now removes restaurant/guest-service/staff data before hotels/users and seed payment creation uses the real booking/hotel fields.
- Added `core/permissions.py` central RBAC/hotel scoping helpers and module permission matrix; strict multi-hotel unassigned-staff behaviour.
- Added `core/audit.py` (`log_event`, `log_security_event`) writing `AuditLog` plus structured JSON `security` logs; expanded `AuditLog` model (severity, success, hotel, target, IP, metadata) and added admin-only read-only `/api/audit-logs/` viewset with filtering and flexible page size.
- Added `/health/` public liveness endpoint returning only status.
- Tightened scoping in bookings, payments, invoices, reports, hotels and new modules; booking/payment/charge calculations stay server-side.

### Functional Modules

- **Restaurants / POS / Room Service** (`backend/restaurants/`): models, serializers, views, services and initial migration; `OrderFactory`, `RoomChargeAdapter`, `RestaurantOrderService`; server-side pricing, atomic stock, transitions, room charging, POS settlement, cancellation reversal and audit events; guest catalog scoped to hotels with the guest's bookings.
- **Guest / Extra Services** (`backend/guest_services/`): `ServiceRequest` + status log models, serializers, views and `GuestServiceManager`; guest/staff lifecycle actions, assignment, server-validated atomic charging to active bookings and cancellation reversal; 15 tests.
- **Staff & Scheduling** (`backend/staff/`): departments, positions and shifts with hotel scoping, overlap/time validation, cross-hotel update validation, staff own-shift access and check-in/out; 15 tests.
- **Payments ledger**: added `payments/services.py` shared charge/reversal helpers with `source_type`/`source_id` tracing on `BookingServiceCharge` and `InvoiceItem`; invoice source mapping updated. Hardened refunds to validate remaining refundable balance atomically and sync booking/invoice totals; pending payment processing now handles multiple invoices safely; invoice email actually sends through the configured backend with audit logging; saved-card create returns safe display fields and default selection is unique per user; 6 tests.
- Added migrations for authentication, bookings, core, hotels, payments, staff, guest_services and restaurants.

### Frontend

- Added API services `restaurantService.js`, `guestServiceService.js`, `staffService.js`, `auditService.js` and exported them from `services/index.js`.
- Added/finalised pages: `pages/restaurants/RestaurantPOS.jsx`, `pages/guest-services/GuestServicesPage.jsx`, `pages/staff/StaffScheduling.jsx`, `pages/admin/AuditLogs.jsx`.
- Wired routes in `App.jsx` for `/restaurants`, `/guest-services`, `/staff/scheduling`, `/admin/audit-logs`, `/guest/room-service`, `/guest/services`; removed demo routes and imports (`/demo`, `/notification-demo`, `/loading-demo`).
- Updated `Layout.jsx` route classification, `Sidebar.jsx` role-based navigation (including guest Room Service/Extra Services links) and `Hero.jsx` user menu links.
- Memoised notification callbacks in `useNotification.js` to prevent unstable effect dependencies.
- Updated Axios API service to persist rotated refresh tokens and emit logout event on refresh failure; added Vite dev proxy for `/api`, `/auth`, `/media`.

### Infrastructure & DevSecOps

- Hardened `backend/requirements.txt` and added `backend/requirements-dev.txt`; updated `Pipfile`.
- Multi-stage non-root `Dockerfile.backend` with Gunicorn, healthcheck and read-only-friendly runtime.
- Unprivileged `frontend/Dockerfile.frontend` with nginx CSP/security headers and API/auth proxy (`frontend/nginx.conf`).
- Hardened default `docker-compose.yml` (production mode, internal DB/Redis network, read-only containers, dropped capabilities, healthchecks), added `docker-compose.dev.yml` (hot reload only) and `docker-compose.prod.yml` (edge TLS nginx, removes host ports).
- Added TLS-ready `nginx/nginx.conf` with HTTP→HTTPS redirect, TLS 1.2/1.3, HSTS and rate limiting.
- Added safe `.env.examples` template.
- Added GitHub Actions workflows: `backend-ci.yml` (lint, Bandit, tests with PostgreSQL/Redis, Django check/migrations/deploy check, blocking pip-audit), `frontend-ci.yml` (lint, build, blocking npm audit), `security-scan.yml` (SonarQube when secrets configured, OWASP Dependency-Check, ZAP baseline), `docker-ci.yml` (image builds, non-root/Gunicorn checks, Compose validation and healthcheck).
- Added `.zap/rules.tsv` and `.dependency-check-suppressions.xml`.

### Tests

- Added `restaurants/tests.py` (16), `guest_services/tests.py` (15), `staff/tests.py` (15), and expanded `authentication/tests.py` (40), `core/tests.py` (11), `payments/tests.py` (6) and `reports/tests.py` (5) with RBAC/cross-hotel/payment/seed/report/audit/card security tests; fixed/expanded test fixtures.
- Full backend suite: **152 passed, 9 warnings**; `manage.py check` clean; `makemigrations --check --dry-run` reports no changes.
- Added child task reports in `../00_project_management/TASK_REPORTS.md`.
- Updated `README.md` quick-start to remove weak example secrets and document required production env/secret generation.

### Documentation

- Added `project-documentation/`:
  - `../00_project_management/PROJECT_STATUS.md`
  - `../00_project_management/IMPLEMENTATION_PLAN.md`
  - `../01_requirements/SECURITY_REQUIREMENTS.md`
  - `../02_architecture_threat_model/SECURITY_ARCHITECTURE.md`
  - `../02_architecture_threat_model/THREAT_MODEL_STRIDE.md`
  - `../01_requirements/OWASP_COMPLIANCE.md`
  - `../04_testing_verification/SECURITY_TESTING.md`
  - `../05_deployment_cloud/DEPLOYMENT_SECURITY.md`
  - `../06_monitoring_incidents_maintenance/INCIDENT_RESPONSE.md`
  - `../00_project_management/CHANGELOG.md`
