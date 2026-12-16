# Security Testing Guide

Last updated: 2026-12-16

## 1. Automated Backend Test Suite

Command used locally:

```bash
cd backend
cd backend
DEBUG=True /tmp/testvenv/bin/python -m pytest -o addopts='' -q
```

Result (2026-12-16): **152 passed, 9 warnings** (warnings are Django 6.1 deprecation notices about email settings in the local Django 6.1.4 test environment; CI pins Django `>=5.2,<6.0`).

Also verified:

```bash
DEBUG=True DB_ENGINE=django.db.backends.sqlite3 RDS_DB_NAME=/tmp/hms_test.sqlite3 \
  /tmp/testvenv/bin/python manage.py check
# System check identified no issues (0 silenced).

DEBUG=True DB_ENGINE=django.db.backends.sqlite3 RDS_DB_NAME=/tmp/hms_test.sqlite3 \
  /tmp/testvenv/bin/python manage.py makemigrations --check --dry-run
# No changes detected
```

> Environments without PostgreSQL can run tests with the SQLite override shown above. CI uses PostgreSQL 15 + Redis services via `.github/workflows/backend-ci.yml`.

### Test Distribution

| File | Tests | Focus |
|------|-------|-------|
| `authentication/tests.py` | 40 | Registration validation, weak/duplicate input, login success/failure/lockout/reset, JWT access/refresh/blacklist logout, profile/password change/reset, 2FA setup/confirm/status/disable/backup codes, email verification endpoints, role assignment, admin/staff permission checks, password expiry, manager staff-creation escalation/foreign-hotel denial and update restrictions. |
| `hotels/tests.py` | 24 | Hotel/room/room-type/pricing/seasonal/amenity/gallery/policy/ancillary service model and charge logic, room availability. |
| `bookings/tests.py` | 20 | Booking creation/reference/nights/status checks, check-in/out/no-show/cancel, overlap prevention, order creation/updating, pricing totals, promo codes. |
| `payments/tests.py` | 6 | Payment creation model behavior and saved-card encryption; manager-only partial/remaining-balance refunds with booking+invoice updates and audit; pending payment processing with multiple invoices; real invoice email send/audit; saved cards never store PAN/CVV, expose only safe fields, unique defaults and deny cross-user access. |
| `reports/tests.py` | 5 | Reports module availability and occupancy calculation; staff/guest access denied; manager scope enforced and cross-hotel `hotel_id` rejected; admin sees all hotels. |
| `core/tests.py` | 11 | Health endpoint public, audit API admin-only, audit API read-only/immutability, unassigned staff multi-hotel denial, Argon2 hasher, CSRF middleware present, DB/encrypted field basics; seed password env/random strong generation, clear_data removes new module tables/dependencies, seed command creates users with supplied strong passwords. |
| `restaurants/tests.py` | 16 | Guest catalog scoping; cross-hotel manager write denial; guest create denial; server-side room-service pricing/stock/charging; booking ownership/hotel/order-type restrictions; insufficient stock atomic rejection; guest order scoping; POS order creation/payment settlement; cross-hotel access denial; status transitions + cancellation reversal (charge/invoice/stock); guest cannot charge/mark paid; cross-hotel inventory write block. |
| `guest_services/tests.py` | 15 | Server-side pricing; optional fields for own booking; other guest booking denial; cross-hotel service/quantity validation; guest cannot set priority; staff assignment/transition/completion charging to room; charge then cancellation reverses charge/invoice item; guest cancellation; cross-hotel/guest access denial; guest cannot charge/change status; assigning staff from another hotel rejected; cancelled-booking and double-charge rejection without mutation; completion rollback on inactive/mismatched booking; settle rejects cancelled/already settled. |
| `staff/tests.py` | 15 | Manager creates department/position; cross-hotel create/move denial; department/hotel consistency; manager list scoping; front-desk cannot manage master data; manager schedules shift with overlap rejection; end-before-start rejection; cross-hotel/foreign staff scheduling denial; staff cannot create shift; staff sees only own shifts and checks in/out; other staff cannot operate foreign shift; manager status updates/scoping; cross-hotel shift reassignment/department mismatch rejected; foreign shift update/delete hidden. |

### Security Properties Explicitly Covered

1. **Tenant isolation / IDOR:** cross-hotel manager/staff access attempts, report filter escalation, saved-card access and other-guest access attempts rejected or hidden across modules and core permission fallback.
2. **Server-side financial integrity:** client can only send menu item IDs/quantities or booking/service choices; totals match server prices; insufficient stock rolls back atomically; POS payment amount must match total; charge-to-booking and cancellation reversal preserve ledger/invoice/stock consistency; refunds validate remaining balance and sync booking/invoice totals atomically.
3. **RBAC:** guests cannot create/config resources or invoke staff lifecycle/payment actions; front-desk staff cannot manage staff master data; audit logs admin-only; managers scoped to managed hotels.
4. **Audit logging:** sensitive actions produce `AuditLog` records (restaurant order create/status/payment/cancel, charge reversal, guest service charge/assignment, shift create/actions, payments).
5. **Auth controls:** Argon2 hashing, lockout after 5 failed attempts, JWT refresh/blacklist, 2FA flow.
6. **Configuration:** CSRF middleware active, public health endpoint returns no sensitive info.

## 2. Static & CI Security Checks

Defined in `.github/workflows/`:

- `backend-ci.yml`
  - Flake8 syntax/undefined-name errors, Black advisory.
  - Bandit SAST on backend excluding migrations/tests, fails at medium/high (`-ll -ii`).
  - Django `check`, `migrate`, `makemigrations --check --dry-run`, full pytest against PostgreSQL/Redis.
  - Django `check --deploy --fail-level ERROR` with production-like env.
  - `pip-audit -r backend/requirements.txt --strict` (blocking).
- `frontend-ci.yml` — ESLint, production build, `npm audit --production --audit-level=moderate` (blocking) and informational outdated check.
- `security-scan.yml`
  - SonarQube/SonarCloud scan when `SONAR_TOKEN` and `SONAR_HOST_URL` secrets are configured (otherwise logs a skip message).
  - OWASP Dependency-Check on backend path → SARIF upload, fails on CVSS ≥ 7 with suppression file `.dependency-check-suppressions.xml`.
  - OWASP ZAP baseline against local Gunicorn `/health/` target using `.zap/rules.tsv` (`-I` informational mode).
- `docker-ci.yml`
  - Builds backend/frontend images, asserts backend image user is `app` and command uses Gunicorn, validates default Compose and prod override, starts stack and waits for `/health/`.

## 3. Frontend Verification Status

- `node --check` passed for `src/services/restaurantService.js`, `guestServiceService.js`, `staffService.js`, `auditService.js`, `src/hooks/useNotification.js`.
- Pages/routes manually reviewed for API paths/fields: DRF action paths use underscores (`update_status`, `charge_to_booking`, `mark_paid`, `check_in`, `check_out`).
- Full `npm ci`/`npm run build` was not completed locally due npm registry network timeout (`ETIMEDOUT` fetching `source-map`). `frontend/Dockerfile.frontend`/CI executes `npm ci` and `npm run build`; run locally when network is available:

```bash
cd frontend
npm ci
npm run build
```

## 4. Manual Security Verification Checklist (Pre-Release)

- [ ] Confirm `.env` is not tracked and contains strong unique `SECRET_KEY`, `JWT_SECRET_KEY`, `FIELD_ENCRYPTION_KEY`, DB password.
- [ ] Start production Compose: `docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d`; verify TLS, HSTS, CSP and security headers (`curl -I`).
- [ ] Verify `/health/` responds 200 and exposes only status.
- [ ] Attempt cross-hotel API access with manager/staff tokens (bookings, payments, invoices, reports, restaurants, guest services, staff).
- [ ] Attempt guest access to other guest booking/service request/order by ID.
- [ ] Attempt payment overpayment/negative/refund by staff; verify rejection/403 and audit log.
- [ ] Verify audit log API returns 403 for non-admin and 405 for write methods.
- [ ] Confirm login lockout after 5 failures and unlock after 15 minutes.
- [ ] Run `python manage.py check --deploy` with production env and address warnings.
- [ ] Review CI security workflow results (Bandit, pip-audit, Dependency-Check, ZAP, Sonar if configured, Docker checks).
- [ ] Verify backups exist and restore procedure tested.

## 5. Known Testing Gaps

- No automated frontend unit/component/e2e tests yet.
- No load/performance or concurrency stress tests for booking/inventory under contention beyond transactional unit tests.
- ZAP baseline runs against `/health/` only; full authenticated DAST crawling is not configured.
- Payment gateway integration and webhook security tests cannot exist until a PSP is integrated.
- Local test environment used SQLite/Django 6.1.4 due network constraints; CI runs PostgreSQL 15 + Redis with pinned Django range.
