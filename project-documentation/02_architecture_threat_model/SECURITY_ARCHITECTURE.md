# Security Architecture

Last updated: 2026-12-16

## 1. High-Level Architecture

```
                     Internet / Guest Browser / Staff Browser
                                     |
                              HTTPS (TLS 1.2/1.3)
                                     |
                     +-------------------------------+
                     |  Edge nginx (prod override)   |
                     |  TLS, HSTS, rate limit, proxy |
                     +---------------+---------------+
                                     |
              +----------------------+-----------------------+
              |                                              |
     +--------v---------+                          +---------v---------+
     | Frontend nginx   |  same-origin /api /auth  |  Django + DRF     |
     | React static     |------------------------->|  Gunicorn (app)   |
     | CSP/headers      |                          |  JWT / RBAC / API |
     +------------------+                          +----+---------+----+
                                                        |         |
                                          +-------------+         +----------------+
                                          |                                   |
                                  +-------v-------+                   +-------v-------+
                                  | PostgreSQL 15 |                   | Redis 7       |
                                  | internal net  |                   | cache, locks, |
                                  +---------------+                   | sessions,     |
                                                                      | Celery broker |
                                                                      +---------------+
                                                                              |
                                                                       +------v------+
                                                                       | Celery      |
                                                                       | Worker/Beat |
                                                                       +-------------+
```

Trust boundaries:

1. **External → Edge proxy:** untrusted network; TLS terminates at edge nginx (production override). Direct backend/frontend ports are removed in production.
2. **Frontend → Backend:** untrusted client requests; authenticated with JWT bearer tokens, validated and authorised server-side on every request.
3. **Backend → PostgreSQL/Redis:** internal Docker network only; not published in production.
4. **Application → External services:** email/SMTP credentials supplied via environment; no card data leaves the system because no PSP integration currently exists.

## 2. Authentication & Session Flow

- **Registration:** guests register with password complexity validation; verification email token issued. Guests must verify email before login.
- **Login:** `POST /auth/login/` → lockout check (Redis + DB) → active/email-verified checks → password authentication → optional 2FA challenge (`temp_token` with attempt limit and TTL) → JWT access (15 min) in the response and refresh (7 days) in an HttpOnly cookie.
- **Token use:** `Authorization: Bearer <access>` for API; frontend Axios interceptors attach token and refresh on 401, rotating and persisting refresh tokens.
- **Logout:** refresh token blacklisted.
- **2FA:** TOTP secret encrypted at rest via `EncryptedCharField`; backup codes stored hashed; staff/manager/admin only; email OTP supported.
- **Password expiry:** `PasswordExpirationMiddleware` blocks staff roles with passwords older than 180 days except exempt auth endpoints.

## 3. Authorisation Model

`core/permissions.py` centralises:

- Role helpers: `is_admin`, `is_manager`, `is_staff_role`, `is_authenticated`.
- Hotel helpers: `can_manage_hotel(user, hotel, allow_front_desk)`, `accessible_hotels(user)`, `get_obj_hotel`.
- `HasModuleRole` matrix:
  - `bookings`, `rooms`, `restaurants`, `extra_services`, `invoices`: staff/manager/admin.
  - `payments`, `reports`, `staff`: manager/admin (plus module-specific checks).
  - `audit`: admin only.
- Module ViewSets additionally filter querysets by `accessible_hotels` and check object hotel before writes.
- Guest-owned data (`bookings`, `payments`, `invoices`, `service_requests`, room-service orders) filtered by `user`/`guest` ownership.
- Unassigned staff: only permitted when exactly one hotel exists (`Hotel.objects.count() == 1`); otherwise no hotel access.

## 4. Data Protection

- **Passwords:** Argon2id (preferred), never logged or returned.
- **Sensitive fields:** `EncryptedCharField` uses AES-256-GCM for new writes and can read legacy Fernet values for migration. Encryption is field-selective, not blanket encryption of all personal data or database storage. Key from `FIELD_ENCRYPTION_KEY`, required in production.
- **Saved cards:** only card type, last four, encrypted display data and encrypted local token; CVV discarded after validation; full PAN never persisted.
- **Transport:** TLS at edge proxy; HSTS; secure/HttpOnly/SameSite=Lax cookies; `USE_X_FORWARDED_PROTO` opt-in when behind trusted proxy.
- **Secrets:** supplied via environment/.env or deployment secret manager; `.env.examples` placeholders only.

## 5. Financial Ledger Architecture

- `bookings/pricing.py`: `calculate_room_stay_price` and `get_service_charge_details` compute room and ancillary charges from DB pricing/seasonal rules (with documented default tariff fallback).
- `payments/services.py`:
  - `add_charge_to_booking(booking, amount, description, source_type, source_id, user, ...)`: creates `BookingServiceCharge`, increments/records booking additional charges, appends matching `InvoiceItem` only if an open (`draft`/`issued`/`partially_paid` per helper) invoice exists. No incomplete invoice is auto-created.
  - `reverse_charge_from_booking(...)`: finds linked charge/invoice item by `source_type`/`source_id`, removes them, recalculates invoice totals and decrements booking additional charges.
- Restaurants use `RoomChargeAdapter.charge_order_to_booking` to call the shared helper; guest services use `GuestServiceManager._charge_to_room`; both support cancellation reversal.
- Payments are server-validated against booking outstanding balances and cannot be modified/deleted except by admin.

## 6. Audit & Logging

- `core.audit.log_event` and `log_security_event` write to `core.AuditLog` (actor, target user, action type, severity, success flag, hotel, target object/id, IP, metadata, description) and emit a JSON line to the `security` logger.
- `AuditLog` API is read-only and admin-only (`AuditLogViewSet`), filtered server-side; app users cannot modify/delete via API.
- Logging config sends app and `security` logs to stdout (container-friendly). No secrets/tokens/card data are included in audit metadata.
- Note: audit immutability is enforced at the API layer; DB-level immutability trigger is a recommended follow-up.

## 7. Resiliency & Abuse Controls

- DRF throttling: `AnonRateThrottle` (default 60/min), `UserRateThrottle` (300/min), `ScopedRateThrottle` configured with `auth` (10/min) and `sensitive` (30/min) rates (views may opt in via `throttle_scope`).
- `PasswordExpirationMiddleware`, account lockout, JWT rotation/blacklist.
- Edge nginx request rate limiting (`limit_req`, 30 r/s burst 60) and body size limit 10m.
- Upload/request memory limits in Django.
- Containers: read-only root filesystem, dropped capabilities, `no-new-privileges`, internal network segmentation, healthchecks.

## 8. Design Patterns Used

| Pattern | Where | Purpose |
|---------|-------|---------|
| Factory | `restaurants/services.py: OrderFactory` | Centralised construction of `RestaurantOrder` with validated order type/booking/table rules before pricing and stock handling. |
| Adapter | `restaurants/services.py: RoomChargeAdapter` | Adapts restaurant order charging to the shared booking/payment ledger API (`payments/services.py`). |
| Adapter | `payments/gateways.py`, `payments/providers/stripe_gateway.py` | Resolves a server-configured provider behind a contract; validates signed webhooks and keeps raw card details out of the application. |
| Service layer / Manager | `RestaurantOrderService`, `GuestServiceManager`, `payments/services.py` | Encapsulates state transitions, pricing, stock changes and ledger operations away from views/serializers. |
| Proxy | `nginx/nginx.conf`, frontend nginx proxy | Reverse proxy/TLS termination and same-origin API gateway in production. |

Classic GoF Singleton is intentionally not forced. Django manages database connection lifecycle through its ORM; a custom global connection singleton could share connection or request state unsafely.

## 9. Current Architecture Gaps

- No external payment processor; card tokenisation is local display-oriented only.
- No dedicated API gateway/WAF service; edge nginx provides security headers, TLS and basic rate limiting.
- No metrics/tracing exporter; only stdout logs and healthchecks.
- No database-level append-only trigger for audit logs.
