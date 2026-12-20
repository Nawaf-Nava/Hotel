# Implementation Plan

Last updated: 2026-12-16

The work was delivered incrementally inside the existing modular monolith rather than by rebuilding or splitting into microservices.

## Phase 0 — Baseline & Risk Discovery (Completed)

- Reviewed existing settings, authentication, bookings, payments, hotels, reports, frontend routes and Docker setup.
- Identified risks: hard-coded seed credentials, unsafe defaults, permissive CORS/CSRF handling, missing hotel scoping, missing modules for restaurants/extra services/staff, client-controlled financial fields, unhardened containers and absent CI security gates.

## Phase 1 — Security, Configuration & Infrastructure (Completed)

- Production-safe settings: required secrets outside debug/testing, explicit `ALLOWED_HOSTS`/CORS/CSRF origins, secure cookies, HSTS/SSL redirect, security headers, upload limits, Argon2 password hasher, JWT rotation/blacklist, throttling defaults.
- Password complexity validator and staff password expiry middleware preserved.
- Hardened requirements (`requirements.txt`, `requirements-dev.txt`, `Pipfile`), multi-stage non-root `Dockerfile.backend` with Gunicorn, unprivileged `frontend/Dockerfile.frontend` with nginx CSP/security headers, TLS-ready `nginx/nginx.conf`.
- Default Compose runs production mode with read-only filesystems, dropped capabilities, internal DB/Redis network, healthchecks. Dev and prod overrides separated.
- Safe `.env.examples`; `seed_data` no longer uses hard-coded passwords (env override or generated one-time passwords).
- Added `/health/` liveness endpoint.
- Added CI: backend lint/tests/security, Docker build & Compose validation, security pipeline with SonarQube readiness, OWASP Dependency-Check and ZAP baseline.

## Phase 2 — Authentication, RBAC & Hotel Isolation (Completed)

- Shared `core/permissions.py` with role helpers, hotel scoping (`accessible_hotels`, `can_manage_hotel`), module matrix (`HasModuleRole`) and reusable permission classes.
- Strict multi-hotel behaviour for unassigned staff; single-hotel fallback only.
- Scoped bookings, payments, invoices, bookings service charges, hotels, reports and new modules by hotel and ownership.
- Added append-only `AuditLog` fields (severity, success, hotel, target, IP, metadata) and admin-only audit API with filters.
- Added `core.audit.log_event` / `log_security_event` writing DB audit entries and structured `security` logger output.
- Security regression tests added to `core/tests.py`.

## Phase 3 — Functional Modules (Completed)

### 3.1 Restaurants / POS / Room Service

- Models: `Restaurant`, `MenuCategory`, `MenuItem`, `InventoryItem`, `StockTransaction`, `RestaurantTable`, `RestaurantOrder`, `RestaurantOrderItem`.
- Services: `OrderFactory` (Factory), `RoomChargeAdapter` (Adapter), `RestaurantOrderService` (pricing, atomic stock, state machine, POS settlement, cancellation reversal).
- Endpoints under `/api/restaurants/` with role + hotel scoping.
- Tests: `restaurants/tests.py` (16).

### 3.2 Guest / Extra Services

- Models: `ServiceRequest`, `ServiceRequestStatusLog`.
- Service: `GuestServiceManager` with status transition matrix, assignment, charging to booking via shared ledger helper, cancellation reversal.
- Endpoints under `/api/guest-services/`.
- Tests: `guest_services/tests.py` (15) including charge/settle/billing-rollback edge cases.

### 3.3 Staff & Scheduling

- Models: `Department`, `Position`, `StaffShift`.
- Serializers/views enforce manager/admin master data rights, hotel scoping, staff assignment checks, department/position consistency, time order and overlapping shift rejection; staff see own shifts and can check in/out.
- Endpoints under `/api/staff/`.
- Tests: `staff/tests.py` (15) including cross-hotel shift update validation.

### 3.4 Payment Ledger Integrity

- `payments/services.py` centralises `add_charge_to_booking` and `reverse_charge_from_booking` with `source_type`/`source_id` tracing on `BookingServiceCharge` and `InvoiceItem`.
- Invoice lines are only appended to an existing open invoice; no incomplete invoices auto-created.
- Client-supplied totals and payment amounts validated against server-side values.
- Hardened refunds (remaining-balance check, atomic rollback and invoice balance sync), pending payment processing with multiple invoices, actual invoice email + audit, and safe saved-card responses/default uniqueness.

## Phase 4 — Frontend Integration (Completed)

- Added `restaurantService.js`, `guestServiceService.js`, `staffService.js`, `auditService.js` and exports from `services/index.js`.
- Implemented/finalised pages:
  - `pages/restaurants/RestaurantPOS.jsx`
  - `pages/guest-services/GuestServicesPage.jsx`
  - `pages/staff/StaffScheduling.jsx`
  - `pages/admin/AuditLogs.jsx`
- Added routes in `App.jsx` for staff/admin modules and guest room-service/services pages; removed demo routes and imports.
- Updated `Layout.jsx` and `Sidebar.jsx` role menus; added guest navigation links in `Hero.jsx`.
- Memoised notification callbacks in `useNotification.js` to prevent unstable `useEffect` dependencies.
- Reconciled service calls and response shapes with backend serializers/actions.

## Phase 5 — Automated & Security Testing (Completed for Backend)

- 152 backend tests pass locally (9 warnings).
- Security-focused tests cover tenant isolation/IDOR, RBAC, audit endpoint access/immutability, Argon2 hashing, CSRF middleware, health endpoint, restaurant/guest-services price tampering, charging, stock, transitions, cancellation reversal, staff assignment and shift overlap, payment refunds/invoice consistency, card data handling, seed-password generation/clearing, report scoping and manager account restrictions.
- Frontend static verification completed; browser/component tests not yet added (network prevented npm install locally).

## Phase 6 — Documentation (Completed)

- Created all required documents in `project-documentation/`: status, plan, security requirements, architecture, STRIDE threat model, OWASP compliance, security testing, deployment security, incident response, changelog.

## Remaining / Recommended Follow-up

| Priority | Item | Notes |
|----------|------|-------|
| P1 | Integrate a real PSP / payment tokenisation | Replace local-only saved-card display tokens; never let raw PAN/CVV touch application storage. |
| P1 | Database-level audit immutability | Trigger/permissions preventing UPDATE/DELETE on audit table. |
| P1 | Production SMTP/email + verification flows | Console backend is default; configure real email provider and SPF/DKIM. |
| P2 | Observability stack | Ship `security` JSON logs to SIEM; add Prometheus/Grafana or Sentry and actionable alerts. |
| P2 | Frontend tests | Vitest + React Testing Library + Playwright smoke/e2e for critical flows. |
| P2 | Scoped auth throttling | Attach `ScopedRateThrottle` with `throttle_scope='auth'` to login/register/reset/2FA verify with settings tuned for tests. |
| P3 | Backup/DR automation | Automated encrypted PostgreSQL backups, restore drills, documented RPO/RTO. |
| P3 | Advanced reporting exports | Server-side CSV/PDF exports with access scoping. |
