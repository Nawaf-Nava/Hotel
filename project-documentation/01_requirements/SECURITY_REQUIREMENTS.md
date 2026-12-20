# Security Requirements & Controls

> Arabic companion document: [`../01_requirements/SECURITY_REQUIREMENTS_AR.md`](../01_requirements/SECURITY_REQUIREMENTS_AR.md) (CIA asset analysis, stakeholders, threat sources, and functional/non-functional requirements).

Last updated: 2026-12-16

Status key: **Implemented** = present in code/config and covered where practical by tests or CI; **Partial** = primary control present, hardening follow-up recommended; **Planned** = documented only.

## 1. Secrets & Configuration

| ID | Requirement | Implementation | Status |
|----|-------------|----------------|--------|
| SEC-01 | No hard-coded production secrets | `SECRET_KEY` and `FIELD_ENCRYPTION_KEY` required when `DEBUG=False`; ephemeral random keys only in debug/testing. JWT signing key falls back to `SECRET_KEY` unless `JWT_SECRET_KEY` supplied. | Implemented |
| SEC-02 | No weak default credentials | `seed_data` reads `SEED_ADMIN_PASSWORD`/`SEED_MANAGER_PASSWORD`/`SEED_STAFF_PASSWORD`/`SEED_GUEST_PASSWORD` or generates strong one-time passwords and prints them. | Implemented |
| SEC-03 | Safe defaults | `DEBUG=False` by default; explicit CORS/CSRF allowed origins; `CORS_ALLOW_ALL_ORIGINS=False`; secure cookies/HSTS/SSL redirect outside debug/testing. | Implemented |
| SEC-04 | Environment template hygiene | `.env.examples` contains placeholders only; `.env` ignored by git and `.dockerignore`. | Implemented |
| SEC-05 | Production email/third-party secrets | SMTP variables supported via env; production values supplied externally. | Implemented (config) |

## 2. Authentication & Session Management

| ID | Requirement | Implementation | Status |
|----|-------------|----------------|--------|
| AUTH-01 | Strong password storage | Argon2id preferred (`Argon2PasswordHasher`), PBKDF2/Scrypt fallbacks; `argon2-cffi` pinned. | Implemented |
| AUTH-02 | Password policy | Django validators + `ComplexityPasswordValidator` (length 8+, upper/lower/digit/special) + similarity/common/numeric checks. | Implemented |
| AUTH-03 | Brute-force protection | Login lockout after 5 failed attempts for 15 minutes (Redis cache + DB fallback); failed attempts tracked for unknown and disabled users; generic error responses. | Implemented |
| AUTH-04 | Token management | SimpleJWT access 15 min, refresh 7 days, rotation + blacklist, logout blacklists refresh token. | Implemented |
| AUTH-05 | Email verification | Guests require verified email before login; verification and resend endpoints. | Implemented |
| AUTH-06 | MFA | TOTP setup/confirm/verify, encrypted TOTP secret, hashed backup codes, email OTP fallback for staff/manager/admin; temp token attempts limited. | Implemented |
| AUTH-07 | Password lifecycle | Password change/reset endpoints; staff/manager/admin forced change after 180 days via middleware. | Implemented |
| AUTH-08 | Rate limiting | DRF global anon/user throttles configured via env; scoped `auth`/`sensitive` rates defined. Login currently protected by anon throttle + lockout; attaching per-view auth scope is a follow-up. | Partial |

## 3. Authorization & Tenant Isolation

| ID | Requirement | Implementation | Status |
|----|-------------|----------------|--------|
| AZ-01 | Role-based access control | `role` on custom user; `core/permissions.py` helpers + `HasModuleRole` matrix: bookings/rooms/restaurants/extra_services/invoices staff+; payments/reports/staff/audit manager/admin (audit admin only). | Implemented |
| AZ-02 | Hotel-level isolation | `accessible_hotels`, `can_manage_hotel`; querysets and serializers scoped by hotel across bookings, payments, invoices, reports, hotels, restaurants, guest services, staff. | Implemented |
| AZ-03 | Unassigned staff safety | Only single-hotel deployment allows unassigned staff fallback; multi-hotel returns no access. | Implemented |
| AZ-04 | Object-level ownership (IDOR) | Booking owner or authorised hotel staff; guest restaurant/services only own bookings; manager only managed hotels; staff assignment validated against hotel. | Implemented + tested |
| AZ-05 | Guest catalog isolation | Restaurants/menus visible to guests only for hotels where guest has a booking. | Implemented + tested |

## 4. Financial Integrity

| ID | Requirement | Implementation | Status |
|----|-------------|----------------|--------|
| FIN-01 | Server-side pricing | Booking totals, ancillary charges, restaurant order item prices/totals and guest-service totals computed on server; client prices/status/payment fields read-only. | Implemented + tested |
| FIN-02 | Payment validation | Positive amount, cannot exceed booking outstanding balance, ownership/hotel staff check; manager-only refund validation against positive remaining refundable balance inside a transaction, syncing booking and invoice balances. | Implemented + tested |
| FIN-03 | No raw card data storage | `SavedCard` stores last four, card type, encrypted cardholder/expiry/token only; CVV validated and discarded; no PAN/CVV fields; API responses return only safe display fields and default card selection is unique per user. | Implemented + tested (see limitation: local token, no PSP) |
| FIN-04 | Ledger traceability & reversal | Shared `add_charge_to_booking` / `reverse_charge_from_booking`; `source_type`/`source_id` on charges and invoice items; cancellation reverses linked charge and invoice lines, recalculating totals. | Implemented + tested |
| FIN-05 | Financial audit | Payment create/process/refund, booking lifecycle, restaurant/guest-service charges/cancellations, shifts and admin actions write audit entries; security logger emits JSON. | Implemented |

## 5. Input Validation, Injection & File Handling

| ID | Requirement | Implementation | Status |
|----|-------------|----------------|--------|
| VAL-01 | ORM-only data access | Django ORM used throughout; no raw SQL construction from user input. | Implemented |
| VAL-02 | Serializer validation | DRF serializers enforce types/ranges/enums, cross-field consistency (hotel/booking/service/restaurant), status transitions, time ordering, shift overlap. | Implemented + tested |
| VAL-03 | Output encoding/XSS | React escapes by default; no `dangerouslySetInnerHTML` introduced; frontend CSP restricts scripts to self. | Implemented |
| VAL-04 | CSRF | Django CSRF middleware retained for session/browser flows; only stateless JWT API auth endpoints explicitly exempted; admin/template views remain CSRF-protected. | Implemented |
| VAL-05 | CORS | Explicit allow-list, `CORS_ALLOW_ALL_ORIGINS=False`, credentials configurable. | Implemented |
| VAL-06 | Upload/request size limits | `DATA_UPLOAD_MAX_MEMORY_SIZE` and `FILE_UPLOAD_MAX_MEMORY_SIZE` 10 MB default; nginx `client_max_body_size 10m`. | Implemented |
| VAL-07 | Security headers | Django nosniff/referrer/frame/COOP; nginx CSP, X-Frame-Options, Referrer-Policy, Permissions-Policy, `server_tokens off`; HSTS at edge and Django in production. | Implemented |

## 6. Container, Deployment & Supply Chain Security

| ID | Requirement | Implementation | Status |
|----|-------------|----------------|--------|
| DEP-01 | No root containers | Backend runs as `app`, frontend as `nginx`, Compose `no-new-privileges` + `cap_drop: ALL`; nginx edge proxy adds only `NET_BIND_SERVICE`. | Implemented |
| DEP-02 | No dev server in production | Gunicorn in backend image/default Compose; `runserver` only in `docker-compose.dev.yml`. | Implemented |
| DEP-03 | Read-only runtime & isolation | Compose `read_only`, tmpfs, DB/Redis on internal-only network, backend/frontend ports bound to localhost in default stack, prod override removes direct ports. | Implemented |
| DEP-04 | TLS | `nginx/nginx.conf` HTTP→HTTPS redirect, TLS1.2/1.3, HSTS, cert mount in prod override. | Implemented |
| DEP-05 | Healthchecks | `/health/` endpoint + Docker healthchecks for DB, Redis, backend, frontend. | Implemented |
| DEP-06 | Dependency hygiene | Minimum-version pins in requirements; `requirements-dev.txt` tooling; pip-audit + OWASP Dependency-Check + Dependabot-style CI triggers. | Implemented |
| DEP-07 | SAST/DAST/CI | Flake8, Black advisory, Bandit, Django deploy check, SonarQube (when secrets configured), ZAP baseline against local test target, Docker build + Compose validation. | Implemented (Sonar needs secrets) |

## 7. Logging, Monitoring & Incident Response

| ID | Requirement | Implementation | Status |
|----|-------------|----------------|--------|
| LOG-01 | Structured security events | `core.audit.log_event` / `log_security_event` persist `AuditLog` and emit JSON to `security` logger; never logs passwords/tokens/card data. | Implemented |
| LOG-02 | Audit access control | `/api/audit-logs/` authenticated + admin-only, read-only viewset (POST/PUT/PATCH/DELETE return 405), filters and pagination. | Implemented + tested |
| LOG-03 | Alerting/aggregation | JSON logs on stdout suitable for Docker/SIEM shipping; alerting rules documented in `../06_monitoring_incidents_maintenance/INCIDENT_RESPONSE.md`; full Prometheus/Grafana stack not yet deployed. | Partial |
| IR-01 | Incident response plan | Roles, severity, detection sources, procedures and post-incident actions documented in `../06_monitoring_incidents_maintenance/INCIDENT_RESPONSE.md`. | Implemented (doc) |
