# Threat Model (STRIDE)

> Arabic threat/stakeholder model companion: [`../01_requirements/SECURITY_REQUIREMENTS_AR.md`](../01_requirements/SECURITY_REQUIREMENTS_AR.md).

Last updated: 2026-12-16

## 1. Scope & Assets

**In scope:** Django REST API, authentication, bookings/payments/invoices ledger, restaurants/POS/room service, guest extra services, staff scheduling, audit logs, React frontend, Docker Compose deployment.

**Key assets:**

1. Guest/staff accounts, credentials, MFA secrets, backup codes, JWTs.
2. Booking, payment, invoice and service-charge financial records.
3. Hotel-scoped operational data (rooms, bookings, restaurants, service requests, shifts).
4. Audit trail and security logs.
5. Application secrets (`SECRET_KEY`, `FIELD_ENCRYPTION_KEY`, DB/Redis credentials, SMTP credentials).

**Actors:** unauthenticated visitor, guest, front-desk staff, hotel manager, administrator, external attacker, malicious/compromised insider, automated bots.

**Trust boundaries:** Internet → edge nginx; browser/SPA → Django API; Django → PostgreSQL/Redis; application → SMTP/email provider; CI/CD → deployment environment.

## 2. STRIDE Threat Analysis

### Spoofing

| Threat | Mitigation | Validation / Status |
|--------|-----------|---------------------|
| Credential stuffing / brute force on login | Account lockout 5 attempts/15 min (cache + DB), generic error messages, audit of failed attempts, global rate throttling. | `authentication/tests.py` lockout/failure tests. Scoped auth throttle attachment is a planned hardening item. |
| Stolen JWT replay | Short access lifetime (15 min), refresh rotation + blacklist on logout, HTTPS-only transport in production (HSTS/secure cookies). The SPA keeps the access token in memory; the refresh token is an HttpOnly cookie. | JWT refresh/logout flow; browser storage implementation. |
| Bypass MFA | 2FA temp token single-use, attempt-limited, TTL-bounded; account active/lock/email-verified checks repeated at verify; secrets encrypted; backup codes hashed. | `authentication/tests.py` 2FA tests. |
| Impersonation via weak password | Argon2id hashing, complexity validator + common/numeric/similarity checks. | Password validator tests/config. |

### Tampering

| Threat | Mitigation | Validation / Status |
|--------|-----------|---------------------|
| Client tampers prices/totals/status/payment status in booking/restaurant/service requests | Server recomputes prices from DB pricing tables; totals/status/ownership fields read-only; serializer ignores client-supplied totals; POS `mark_paid` validates amount equals order total. | `restaurants/tests.py` server pricing & payment tests; `guest_services/tests.py` pricing tests. |
| Unauthorised modification of payments/refunds | Payments immutable except admin; refunds manager/admin-only; amounts validated positive and within remaining refundable balance in atomic transactions; booking/invoice balances synced; audit events. | `payments/views.py`, `payments/tests.py` partial/remaining refund, denial and audit tests. |
| Cross-hotel data modification (IDOR) | `accessible_hotels`/`can_manage_hotel` checks in querysets and writes; serializer cross-hotel validation (restaurant/menu/inventory/service/department/position/staff). | Restaurants, guest_services, staff, core tests cover cross-hotel writes. |
| Direct audit log tampering | `/api/audit-logs/` read-only admin-only; POST/PUT/PATCH/DELETE rejected. DB-level trigger not yet implemented. | `core/tests.py` audit immutability test; DB trigger noted as residual risk. |
| CSRF on session flows | `CsrfViewMiddleware` retained; only JWT stateless API endpoints `csrf_exempt`; secure CSRF cookie settings in production. | `core/tests.py` CSRF middleware presence test. |

### Repudiation

| Threat | Mitigation | Validation / Status |
|--------|-----------|---------------------|
| User denies sensitive action (booking change, check-in, payment, charge, cancellation, shift change) | `log_event` writes audit entries with actor, IP, hotel, target, description/metadata for bookings, payments, restaurants, guest services, staff, admin user changes; login audit log tracks auth events. | Module tests assert `AuditLog` entries for restaurant order create/pay/cancel, guest-service charge, shift create, etc. |
| Logs insufficient for investigation | `security` logger emits JSON lines to stdout; audit filter API by action/severity/hotel/actor/success. Log shipping/SIEM configuration is deployment responsibility. | Manual/config inspection; monitoring stack partial. |

### Information Disclosure

| Threat | Mitigation | Validation / Status |
|--------|-----------|---------------------|
| Guest reads other guest's bookings/orders/services | Querysets filter by owner; object-level permissions; tests assert other guest denied/unable to see. | Restaurants/guest_services tests. |
| Staff/manager reads other hotel data | All module querysets scoped to `accessible_hotels`; reports scoped; audit admin-only. | Staff/restaurants/guest_services/core tests. |
| Card data exposure | No PAN/CVV persistence; only last four/card type and encrypted cardholder/expiry/token; create response excludes PAN/CVV and cross-user card access is hidden. | `payments/tests.py` encryption/no-PAN/CVV/default/cross-user tests; serializer inspection. |
| Sensitive fields exposure in responses | `UserSerializer`/payment serializers use write_only/read_only appropriately; audit serializers read-only. | Serializer inspection. |
| Verbose errors / debug leakage | `DEBUG=False` default and required secrets in production; generic auth errors. | Settings review; Django deploy check in CI. |
| Security headers missing / clickjacking / MIME sniffing | Django and nginx security headers; CSP on frontend nginx; HSTS/TLS on edge; `server_tokens off`. | nginx configs, settings, ZAP baseline workflow. |
| Logs leaking secrets | Audit/log helpers avoid passwords/tokens/card data. | Code inspection. |

### Denial of Service

| Threat | Mitigation | Validation / Status |
|--------|-----------|---------------------|
| Brute-force / request flooding | DRF throttles, account lockout, edge nginx `limit_req`, request/upload size caps. | Config present; load testing not performed. |
| Inventory/room exhaustion or overselling | Booking overlap/availability validation; restaurant stock consumed atomically inside transaction with insufficient-stock rejection; cancellation restores stock. | `restaurants/tests.py` stock rejection & restore; bookings tests overlap. |
| Resource abuse in service requests | Quantity/persons/days bounds (1–100 / 1–100 / 1–365) in serializer and model validation. | `guest_services/tests.py` invalid quantity test. |
| Container compromise persistence | Read-only filesystems, dropped capabilities, `no-new-privileges`, non-root users, internal networks. | Dockerfile/Compose inspection. |

### Elevation of Privilege

| Threat | Mitigation | Validation / Status |
|--------|-----------|---------------------|
| Guest accesses staff/admin endpoint | `HasModuleRole`, role checks, viewset permissions; guest-only routes are frontend UX only, backend enforces. | Tests for guest forbidden on restaurant create/order charge/mark paid/guest-service status update. |
| Front-desk staff performs manager/admin operations | Manager/admin checks on master data, payments refunds, staff scheduling, audit logs; module matrix. | `staff/tests.py` front-desk cannot manage master data; core audit admin-only tests. |
| Manager escapes assigned hotel | `can_manage_hotel` verifies `hotel.manager_id == user.id`; serializer/queryset checks; staff assignment locked to managed hotels in auth admin views. | Cross-hotel tests across modules. |
| Unassigned staff gains broad access | Multi-hotel deployments return no access; only single-hotel fallback. | `core/tests.py` unassigned staff test. |
| Mass assignment of role/status/price fields | Read-only serializer fields; admin user update restricts managers from changing roles/other hotel staff. | Serializer inspection + staff/core tests. |

## 3. Attack Scenarios & Expected Defences

1. **Guest tries to charge someone else's booking from a restaurant order:** serializer requires `booking.user_id == request.user.id`, hotel match, active booking; order queryset scoped to own room-service orders; test `test_guest_cannot_order_for_another_users_booking`.
2. **Manager from Hotel B edits Hotel A menu/inventory/shift:** querysets exclude Hotel A; serializer/hotel checks reject; tests cover cross-hotel manager writes.
3. **Client posts negative/zero/forged item price or total:** price ignored/read-only; server computes from `MenuItem.price`; amounts validated on payment/refund.
4. **Malicious script upload / XSS payload in notes:** React escapes output; API stores plain text; CSP restricts script sources to self.
5. **Attacker deletes audit log via API:** read-only viewset returns 405; test asserts persistence.
6. **Insider cancels a charged order/request to hide revenue:** reversal removes linked invoice line and records `financial:charge_reversed` / cancellation audit event.

## 4. Residual Risks

- The access token remains readable by JavaScript in memory and can be exposed by a successful XSS; the refresh token is HttpOnly. Cookie/CSRF and proxy-origin settings need verification in the production deployment.
- No database-level audit immutability trigger; DB admin compromise could alter audit rows.
- No real payment gateway; local saved-card tokens are not PSP-grade references.
- No WAF/mTLS between edge/backend; internal Docker network is the primary segmentation boundary.
- Monitoring/alerting stack is not deployed; detection depends on log shipping and manual review until configured.
- Dependency/container vulnerability scanning runs in CI but runtime image scanning/renovation policy should continue.
