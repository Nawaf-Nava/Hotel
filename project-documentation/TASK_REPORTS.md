# Child Task Reports

Last updated: 2026-12-16

Each report records the files changed, features/fixes delivered, verification performed, remaining issues and next task. All work was completed in the existing Django REST + React/Vite modular monolith on branch `development`; no technologies were replaced and existing work/tests were preserved.

## 1. Security Configuration, Auth, RBAC & Tenant Isolation

**Modified files**
- `backend/hotel_management/settings.py`, `backend/hotel_management/urls.py`
- `backend/authentication/{views,serializers,models,two_factor,middleware}.py`, `backend/authentication/tests.py`, `backend/authentication/migrations/0011_*`
- `backend/core/{models,permissions,audit,validators,serializers,views,urls}.py`, `backend/core/tests.py`, `backend/core/migrations/0003_*`, `0004_*`
- `backend/bookings/{models,serializers,views,permissions,pricing}.py`, `backend/hotels/{models,views,permissions,services/booking_service}.py`
- `.env.examples`, `README.md`, `Dockerfile.backend`, `docker-compose*.yml`, `frontend/Dockerfile.frontend`, `frontend/nginx.conf`, `nginx/nginx.conf`
- `.github/workflows/{backend-ci,docker-ci,frontend-ci,security-scan}.yml`

**Features implemented**
- Production-safe settings: required `SECRET_KEY`/`FIELD_ENCRYPTION_KEY`, explicit CORS/CSRF/allowed hosts, HSTS/SSL redirect/secure cookies outside DEBUG/testing, security headers, upload limits, Argon2id hashing, JWT rotation/blacklist, throttles.
- Strong password validation, 5-attempt/15-minute lockout, 180-day staff/manager/admin password expiry, 15-minute idle logout in SPA and 15-minute JWT access lifetime, TOTP/email MFA.
- Shared RBAC/hotel scoping (`can_manage_hotel`, `accessible_hotels`, `HasModuleRole`) and strict multi-hotel unassigned-staff denial.
- Append-only API audit log with admin-only `/api/audit-logs/`, filters and JSON `security` logger.
- Hardened containers/Compose/nginx, `/health/`, safe seed passwords and blocking dependency-audit CI gates.

**Fixes**
- Managers can only create/update staff within managed hotels and cannot escalate roles or move staff to foreign hotels/unassign them.
- `seed_data` no longer has weak hardcoded credentials, emits random strong one-time passwords when env vars are unset, and `--clear` deletes new module tables/dependencies in FK-safe order.
- Removed stale weak secret examples from README quick start.

**Tests + results**
- `authentication/tests.py` (40), `core/tests.py` (11): auth/lockout/JWT/2FA/password expiry/manager escalation/cross-hotel denial, audit admin-only/read-only, Argon2, CSRF, unassigned-staff denial, seed password/clear/seed command tests. All pass.
- `DEBUG=True manage.py check` → no issues. `makemigrations --check --dry-run` → no changes.

**Remaining issues**
- Tokens live in browser localStorage; migrate to HttpOnly cookies in a future hardening task.
- Scoped auth throttle per view not yet attached; global anonymous throttle + lockout active.
- Production secrets must be supplied by deployment secret manager; DB-level audit immutability trigger not yet added.

**Next task**
- Attach `ScopedRateThrottle` (`auth`/`sensitive`) to auth endpoints with test-safe rates and add a DB trigger/migration for audit immutability.

## 2. Restaurants / POS / Room Service

**Modified files**
- `backend/restaurants/{models,serializers,views,services,urls,tests}.py`, `backend/restaurants/migrations/0001_initial.py`
- `backend/hotel_management/{settings,urls}.py`, `backend/bookings/models.py`, `backend/payments/models.py`, migrations `bookings/0013_*`, `payments/0005_*`, `0006_*`, `hotels/0010_*`
- `frontend/src/services/restaurantService.js`, `frontend/src/pages/restaurants/RestaurantPOS.jsx`

**Features implemented**
- Restaurant/menu/inventory/table/order/stock models and service layer (`OrderFactory`, `RoomChargeAdapter`, `RestaurantOrderService`).
- Guest catalog scoped to hotels with guest bookings; staff/manager hotel-scoped CRUD; server-side pricing; atomic stock decrement/restore; order transitions; POS settlement with server amount check; room charge via shared ledger; cancellation reversal of charge/invoice items.
- Audit logging for order create/status/payment/cancel/reversal.

**Fixes**
- Cancellation removes linked `BookingServiceCharge`/`InvoiceItem`, recalculates invoice and restores stock/additional charges atomically.
- Guest attempts to create/configure resources, charge, mark paid or view foreign-hotel orders are denied/hidden.

**Tests + results**
- `restaurants/tests.py`: 16 passed (including success paths and denied/tampered/cross-hotel/cross-guest cases).

**Remaining issues**
- No kitchen display/KDS workflow or real PSP settlement; payment remains internal ledger simulation.

**Next task**
- Add optional KDS/order print workflow and real PSP settlement integration when available.

## 3. Guest / Extra Services

**Modified files**
- `backend/guest_services/{models,serializers,views,services,urls,tests}.py`, `backend/guest_services/migrations/0001_initial.py`
- `backend/payments/services.py`, `frontend/src/services/guestServiceService.js`, `frontend/src/pages/guest-services/GuestServicesPage.jsx`

**Features implemented**
- `ServiceRequest` + status log models; guest creation for own active booking, staff creation within hotel, server-side pricing/quantity bounds; lifecycle transitions, assignment to hotel staff, cancellation, completion charge-to-room and cancellation reversal; status history + audit logs.

**Fixes**
- `_charge_to_room` is atomic and validates payment state, non-closed status, positive amount, booking existence, same hotel and active booking status before mutating booking/invoice.
- Double-charge rejected without duplicate ledger/invoice mutations; `settle_request` rejects paid/charged/closed requests and non-positive totals; completion rolls back on inactive/mismatched booking; view catches `ValueError` as 400.

**Tests + results**
- `guest_services/tests.py`: 15 passed (pricing, ownership, hotel isolation, assignment, lifecycle, charge, reversal, cancellation, settle and rollback edge cases).

**Remaining issues**
- No supplier/staff dispatch notifications beyond dashboard/list status; no separate guest-facing payment gateway.

**Next task**
- Wire notifications to assigned staff/guest when service status changes and add optional scheduled reminder jobs.

## 4. Staff & Scheduling

**Modified files**
- `backend/staff/{models,serializers,views,urls,tests}.py`, `backend/staff/migrations/0001_initial.py`
- `frontend/src/services/staffService.js`, `frontend/src/pages/staff/StaffScheduling.jsx`

**Features implemented**
- Departments, positions, and shifts; manager/admin-only master data/shift writes scoped to managed hotels; department/position hotel consistency; staff assignment validation; overlap and end-after-start validation; staff see own shifts and can check in/out; manager transition updates; audit logs.

**Fixes**
- Cross-hotel staff reassignment and mismatched department/position updates rejected; foreign-hotel shift update/delete/check-in/out hidden/denied; front-desk staff cannot manage master data or schedule shifts.

**Tests + results**
- `staff/tests.py`: 15 passed (master data CRUD, scoping, overlap, cross-hotel/foreign staff denial, own-shift access, update/delete denial).

**Remaining issues**
- No recurring shift templates or payroll/export integration.

**Next task**
- Add recurring shift templates and availability calendar if required by timetable integration.

## 5. Payments, Invoices, Reports & Audit

**Modified files**
- `backend/payments/{models,serializers,views,services,tests}.py`, `backend/payments/migrations/0005_*`, `0006_*`
- `backend/reports/{views,tests}.py`
- `backend/core/models.py`, `backend/core/views.py`, `backend/core/serializers.py`, `frontend/src/services/auditService.js`, `frontend/src/pages/admin/AuditLogs.jsx`
- `frontend/src/services/reportService.js`, `frontend/src/pages/reports/ReportsDashboard.jsx`

**Features implemented**
- Shared ledger helpers (`add_charge_to_booking`, `reverse_charge_from_booking`) with source tracing.
- Manager-only partial refunds, partial payment processing, invoice generation/email/audit, saved-card safe storage/default uniqueness.
- Scoped occupancy/revenue/guest demographics/dashboard/service popularity reports for manager/admin only; admin-only audit log viewer.

**Fixes**
- Refund validates positive amount against remaining refundable balance (`amount - refund_amount`), wraps in `transaction.atomic`, catches `ValueError`, updates booking and active invoice balances/status, writes audit log.
- Pending payment processing handles multiple invoices without `MultipleObjectsReturned` and uses `Invoice.mark_paid`.
- Invoice `send_email` now sends real mail via configured backend and audits success/failure rather than returning a fake success.
- Saved-card create returns only safe display fields; `set_default` atomic single default; `default` uses `.filter().first()`; no PAN/CVV model fields and cross-user access hidden.
- Reports reject staff/guest and cross-hotel `hotel_id` filters; guest service/restaurant charge helpers reject inactive bookings/closed requests.

**Tests + results**
- `payments/tests.py` (6), `reports/tests.py` (5), `guest_services/tests.py` (15), `restaurants/tests.py` (16), `core/tests.py` (11) all pass.
- Full backend suite: **152 passed, 9 warnings**.

**Remaining issues**
- No external PSP/webhooks; local saved-card tokens are display-only placeholders.
- Report exports are assembled client-side; no server-side CSV/PDF export endpoints.
- Invoice email depends on deployment SMTP configuration.

**Next task**
- Integrate PSP tokenisation/webhooks and add scoped server-side CSV/PDF report exports.

## 6. Frontend Integration, Documentation & DevSecOps

**Modified files**
- `frontend/src/App.jsx`, `frontend/src/components/layout/{Layout,Sidebar}.jsx`, `frontend/src/components/landing/Hero.jsx`, `frontend/src/context/AuthContext.jsx`, `frontend/src/hooks/useNotification.js`, `frontend/src/services/{api,authService,index}.js`
- `frontend/vite.config.js`, `frontend/Dockerfile.frontend`, `frontend/nginx.conf`
- `.github/workflows/*.yml`, `.env.examples`, `README.md`
- `project-documentation/*.md` (10 required docs + this report)

**Features implemented**
- Service clients/pages for Restaurant POS, Guest Services, Staff Scheduling and Audit Logs; role-protected routes/nav; guest room-service/services links; 15-minute idle logout; refresh token rotation persistence and logout on refresh failure; Vite proxy.
- Non-root hardened Docker images, read-only containers/Compose overrides, TLS edge nginx, healthchecks; CI workflows for lint/tests/checks/migrations/Docker/security scanners with blocking pip-audit and npm audit gates.
- Complete security/status/plan/architecture/STRIDE/OWASP/testing/deployment/incident/changelog/task reports docs.

**Fixes**
- Removed demo routes/imports and stale weak secret examples; documented strong secret generation and production requirements; made CI dependency audits blocking; added safe seed/secure audit guidance.

**Tests + results**
- Backend: `DEBUG=True manage.py check` clean; `makemigrations --check --dry-run` no changes; pytest **152 passed, 9 warnings**.
- Frontend: `node --check` passed for new service modules/hooks; full `npm ci`/`npm run build` not run locally because `node_modules` absent and npm registry access timed out. CI/Docker executes `npm ci`, `npm run lint`, `npm run build` and `npm audit`.

**Remaining issues**
- Frontend automated tests/build not executed locally in this environment due missing network/dependencies.
- No component/e2e test suite; no SIEM/Prometheus/Grafana deployed; CI workers run Postgres/Redis and may flag dependency advisories over time.

**Next task**
- Run `npm ci && npm run build && npm run lint` in an environment with registry access, add Vitest/Playwright security-critical tests, and provision monitoring/log shipping.
