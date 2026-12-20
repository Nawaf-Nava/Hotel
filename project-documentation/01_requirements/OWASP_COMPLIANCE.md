# OWASP Top 10 Compliance Mapping

Last updated: 2026-12-16

Status reflects implemented controls in the current codebase; residual items are listed explicitly.

## 1. OWASP Top 10:2021

| Category | Controls Implemented | Evidence | Remaining Gaps |
|----------|----------------------|----------|----------------|
| **A01:2021 – Broken Access Control** | Central RBAC/hotel scoping (`core/permissions.py`), `HasModuleRole` matrix, queryset/object-level scoping across bookings/payments/invoices/reports/hotels/restaurants/guest-services/staff; guest ownership checks; strict multi-hotel unassigned-staff denial; manager role/hotel assignment restrictions; admin-only audit endpoint. | `authentication/tests.py`, `core/tests.py`, `payments/tests.py`, `reports/tests.py`, `restaurants/tests.py`, `guest_services/tests.py`, `staff/tests.py` cross-hotel/IDOR/RBAC tests. | DB-level audit immutability trigger recommended; periodic authorization regression tests on new endpoints. |
| **A02:2021 – Cryptographic Failures** | Argon2id password hashing; Fernet field encryption for 2FA secrets and saved-card cardholder/expiry/token; no PAN/CVV storage; TLS-ready edge nginx; HSTS/SSL redirect/secure cookies when not DEBUG/TESTING; required production secrets. | `authentication/models.py`, `core/fields.py`, `payments/models.py`, `settings.py`, nginx configs; password hasher and card encryption tests. | JWT stored in browser localStorage; HttpOnly cookie migration recommended. Secret rotation automation not implemented. |
| **A03:2021 – Injection** | Django ORM parameterisation; DRF serializer validation; React output escaping; strict validation of numeric/date/enum fields; no raw SQL from input. | Serializers/views; validation tests; blocking pip-audit in CI. | No dedicated SAST runtime instrumentation; Dependency-Check/ZAP run in CI. |
| **A04:2021 – Insecure Design** | Server-side pricing and ledger design; immutable financial fields; explicit state machines for orders/service requests/shifts; abuse limits (throttles, lockout, stock atomicity, quantity bounds); design patterns applied deliberately (Factory/Adapter/service layer). | `bookings/pricing.py`, `payments/services.py`, restaurants/guest_services services and tests. | No PSP integration/threat model review cadence formalised beyond docs. |
| **A05:2021 – Security Misconfiguration** | `DEBUG=False` default; required keys in prod; explicit ALLOWED_HOSTS/CORS/CSRF; non-root multi-stage containers; read-only FS/cap_drop/no-new-privileges; internal DB/Redis network; security headers/CSP; `server_tokens off`; `.env.examples` placeholders; deploy check in CI. | `settings.py`, Docker/Compose/nginx files, CI workflows. | Monitoring stack not provisioned; environment hardening depends on deployment platform (TLS cert provisioning, secret manager). |
| **A06:2021 – Vulnerable & Outdated Components** | Minimum-version pins for backend; `requirements-dev.txt`; blocking CI pip-audit and `npm audit` gates, Bandit, OWASP Dependency-Check (fail on CVSS ≥7), Dependabot-friendly branch config; container base images current majors; Docker build CI. | `requirements*.txt`, `.github/workflows/security-scan.yml`, `backend-ci.yml`, `frontend-ci.yml`, `docker-ci.yml`. | No automated Renovate/Dependabot config committed yet; lockfile uses minimum version ranges for Python. |
| **A07:2021 – Identification & Authentication Failures** | Argon2, password complexity, lockout, JWT rotation/blacklist, email verification, password reset/expiry, 2FA TOTP/email/backup codes, audit of auth events, global throttling. | Auth views/serializers/models/tests. | Scoped auth throttle not yet attached per view; session/JWT in localStorage; no SSO. |
| **A08:2021 – Software & Data Integrity Failures** | Server-side price/amount calculation and ledger source tracing; immutable payments (except admin); invoice line source mapping; CI builds images and validates Compose; Docker images built from locked requirements; refresh token rotation/blacklist. | `bookings/pricing.py`, `payments/services.py`, models, CI workflows. | No signed container images/SBOM generation yet; lockfile not used for Python (version ranges with minimums). |
| **A09:2021 – Security Logging & Monitoring Failures** | `AuditLog` + `security` JSON logger for auth/admin/financial/operational events; admin-only filtered audit API; login audit model; no secrets logged; healthchecks. | `core/audit.py`, `core/views.py`, module audit tests. | No deployed SIEM/alerting/Prometheus stack; DB-level audit immutability absent. |
| **A10:2021 – Server-Side Request Forgery (SSRF)** | No user-supplied URL fetch endpoints; external calls limited to configured SMTP; frontend nginx proxies fixed internal backend upstreams. | URL/service scans, nginx config. | Re-review if future features add URL fetch/webhooks/imports. |

## 2. Alignment with OWASP Top 10:2025 Themes

| 2025 Theme | Alignment in Current Implementation |
|------------|--------------------------------------|
| Broken Access Control (incl. SSRF) | Central RBAC/hotel scoping, ownership checks, cross-hotel tests; no outbound fetch primitives (SSRF review required for future integrations). |
| Security Misconfiguration | Secure production defaults, hardened containers/nginx, CI deploy check; monitoring/deployment platform config remains operational responsibility. |
| Software Supply Chain Failures | Pinned minimum requirements, CI Bandit/pip-audit/Dependency-Check, Docker builds; SBOM/signed images are future work. |
| Cryptographic Failures | Argon2, Fernet encryption, TLS/HSTS/secure cookies, no PAN/CVV storage; localStorage token caveat documented. |
| Injection | ORM and DRF validation, React escaping, CSP. |
| Insecure Design | Server-side financial computation, state machines, atomic stock, lockout/throttle; threat model and design docs in this folder. |
| Authentication Failures | Lockout, MFA, JWT rotation/blacklist, email verification, password policy/expiry. |
| Software or Data Integrity Failures | Ledger source tracing, immutable payments, audit trail, token rotation, CI validation; signed artifacts/SBOM not yet implemented. |
| Security Logging & Alerting Failures | Structured audit + JSON security logs, admin audit viewer; alert routing/SIEM integration not yet provisioned. |
| Mishandling of Exceptional Conditions | Validation and transaction handling in services; audit persistence exceptions are caught so business flows continue; global error pages/alerting for 5xx should be configured at deployment. |

## 3. Verification References

- Backend tests: 152 passed (`pytest` command/result in `../04_testing_verification/SECURITY_TESTING.md`).
- CI: `.github/workflows/backend-ci.yml` (Flake8, Bandit, Django tests/migrations/deploy check, pip-audit), `.github/workflows/security-scan.yml` (SonarQube when `SONAR_TOKEN` configured, OWASP Dependency-Check, ZAP baseline), `.github/workflows/docker-ci.yml` (image build, non-root/Gunicorn assertions, Compose validation and healthcheck).
- Deployment guidance: `../05_deployment_cloud/DEPLOYMENT_SECURITY.md`; incident handling: `../06_monitoring_incidents_maintenance/INCIDENT_RESPONSE.md`.
