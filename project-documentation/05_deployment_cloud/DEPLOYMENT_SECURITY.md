# Secure Deployment Guide

Last updated: 2026-12-16

## 1. Deployment Architecture

Default `docker-compose.yml` runs the application in production mode:

- `db` (PostgreSQL 15 alpine) and `redis` (Redis 7 alpine) on an internal-only bridge network; no host port publishing.
- `backend`: multi-stage image running Gunicorn as non-root `app` user, read-only root filesystem, tmpfs `/tmp`, capabilities dropped, `no-new-privileges`, healthcheck on `/health/`.
- `celery` and `celery-beat`: same hardened backend image, internal network, read-only filesystem.
- `frontend`: multi-stage build served by `nginxinc/nginx-unprivileged` as user `nginx`, CSP/security headers, proxies `/api/`, `/auth/`, `/media/`, `/health/` to `backend` for same-origin deployment, read-only filesystem, ports bound to localhost only.

`docker-compose.prod.yml` (override) adds:

- Edge nginx `hms_proxy` with TLS 1.2/1.3 on ports 80/443, HTTP→HTTPS redirect, HSTS, security headers, request rate limiting and body size cap.
- Removes host ports from `backend`, `frontend`, `db`, `redis`.
- Enforces `DEBUG=False`, `SECURE_SSL_REDIRECT=True`, `USE_X_FORWARDED_PROTO=True`.

`docker-compose.dev.yml` is strictly for local hot-reload (`runserver`, Vite dev server) and must never be used in production.

## 2. Required Environment Variables

Copy `.env.examples` to `.env` (never commit) or inject via a secret manager. Minimum production values:

| Variable | Requirement |
|----------|-------------|
| `DEBUG` | `False` |
| `SECRET_KEY` | Long random unique Django secret (≥50 chars recommended) |
| `JWT_SECRET_KEY` | Separate long random secret for JWT signing |
| `FIELD_ENCRYPTION_KEY` | Fernet key generated with `cryptography.fernet.Fernet.generate_key()`; loss makes encrypted fields unrecoverable |
| `ALLOWED_HOSTS` | Exact production hostnames (comma-separated) |
| `CORS_ALLOWED_ORIGINS` | Exact frontend origins (https) |
| `CSRF_TRUSTED_ORIGINS` | Exact frontend origins (https) |
| `USE_X_FORWARDED_PROTO` | `True` behind the trusted TLS proxy |
| `RDS_DB_NAME`, `RDS_USERNAME`, `RDS_PASSWORD`, `RDS_HOST`, `RDS_PORT` | Strong DB credentials; avoid default `postgres` user in production |
| `REDIS_URL`, `CELERY_BROKER_URL`, `CELERY_RESULT_BACKEND` | Redis connection strings |
| `EMAIL_*`, `DEFAULT_FROM_EMAIL` | Real SMTP provider credentials for verification/reset/notifications |
| `SECURE_HSTS_SECONDS`, `SECURE_SSL_REDIRECT` | Keep HSTS enabled (default 31536000) once HTTPS is verified |
| `THROTTLE_*` | Tune throttle rates for expected traffic |

Generate secrets:

```bash
python -c "import secrets; print(secrets.token_urlsafe(50))"
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Never reuse the Django secret, JWT secret, DB password or Fernet key. Rotate secrets on suspected compromise (note: rotating `FIELD_ENCRYPTION_KEY` requires re-encryption/migration of stored encrypted fields; plan carefully).

## 3. TLS Certificates

Production override expects certificates mounted read-only:

- `./nginx/certs/fullchain.pem`
- `./nginx/certs/privkey.pem`

Obtain from a trusted CA (e.g., ACME client) and automate renewal with reload hook. Verify with:

```bash
curl -sI https://<host>/
curl -sI https://<host>/api/schema/
```

Check `Strict-Transport-Security`, `Content-Security-Policy` (frontend), `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, and absence of `Server` version disclosure.

## 4. Deployment Procedure

1. Provision host, DNS and TLS certificates; install Docker/Compose; restrict SSH access and firewall to ports 80/443 only.
2. Populate secrets via deployment secret store or protected `.env` (permissions `600`, owner deploy user/root; not in git).
3. Build and start:

   ```bash
   docker compose -f docker-compose.yml -f docker-compose.prod.yml build
   docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d
   ```

4. Backend container runs migrations and `collectstatic` on start before Gunicorn. For larger deployments run migrations as a one-off job before rolling workers.
5. Verify health: `curl -fsS https://<host>/health/` returns `{"status": "ok"}`; `docker compose ps` shows healthy services.
6. Run Django deployment check in the backend container/environment:

   ```bash
   python manage.py check --deploy --fail-level ERROR
   ```

7. Smoke-test login, booking flow, restaurant order/charge, guest service, staff shift and admin audit log pages.
8. Configure scheduled encrypted PostgreSQL backups and test restore before going live.

## 5. Hardening Checklist

- [ ] `DEBUG=False`, strong unique secrets, no placeholder env values.
- [ ] DB/Redis not publicly reachable; internal network only.
- [ ] Containers run non-root, read-only rootfs, `no-new-privileges`, `cap_drop: ALL` (edge proxy only `NET_BIND_SERVICE`).
- [ ] TLS valid, auto-renewed, HSTS enabled; HTTP redirects to HTTPS.
- [ ] CORS/CSRF origins restricted to production frontend only; no wildcards.
- [ ] SMTP configured with TLS; SPF/DKIM/DMARC configured for sender domain.
- [ ] `FIELD_ENCRYPTION_KEY` stored securely and backed up (separate from DB backups).
- [ ] Frontend build uses same-origin `VITE_API_BASE_URL=""` (default) behind nginx proxy.
- [ ] Logs shipped to central store/SIEM; alert rules configured (see `../06_monitoring_incidents_maintenance/INCIDENT_RESPONSE.md`).
- [ ] CI security workflows green; SonarQube secrets configured if using Sonar; dependency scan suppressions reviewed with expiry dates.
- [ ] Database backup encryption and restore drill completed.
- [ ] Time synchronization (NTP) enabled for JWT/2FA validity.

## 6. Monitoring & Alerting Baseline

Current implementation provides:

- `/health/` liveness endpoint (public, no sensitive data).
- Docker healthchecks for DB, Redis, backend, frontend.
- Structured audit records and JSON `security` logs on stdout.
- Admin audit viewer `/api/audit-logs/` with severity/action/success filters.

Recommended measured alerts (to be wired into the chosen logging/metrics stack):

| Signal | Suggested Alert |
|--------|-----------------|
| Repeated failed logins / lockouts | >10 `account_locked`/`login_failed` in 5 min for a user or IP |
| Critical/warning audit events | Any `severity=critical`; spikes in `financial:*` refunds/cancellations/reversals |
| 5xx rate / latency | >2% 5xx or p95 latency > 2s over 5 min |
| Healthcheck failures | Container unhealthy >2 intervals |
| Disk/DB capacity | DB volume >80%, connection saturation |
| TLS expiry | Certificate <14 days to expiry |
| Backup job failure | Any failed/missed backup |

## 7. Rollback & Maintenance

- Keep previous image tags/digests; roll back by checking out previous version and rebuilding/redeploying; use backward-compatible migrations where possible.
- Never run destructive migrations without verified backup and tested rollback/forward-fix plan.
- Apply dependency/security updates regularly; review `.dependency-check-suppressions.xml` and remove/expire suppressions.
- Rotate credentials on schedule and after any suspicion; revoke all refresh tokens by clearing blacklist/rotating signing key if JWT compromise suspected.
