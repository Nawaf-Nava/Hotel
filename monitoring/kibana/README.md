# Security Monitoring Dashboard

The optional ELK stack is implemented through `docker-compose.monitoring.yml`.

## Required secret values

- `ELASTIC_PASSWORD`
- `KIBANA_SYSTEM_PASSWORD`

Do not commit real passwords. Initialize Kibana system credentials before opening the dashboard.

## Suggested dashboard panels

1. Login success and failures over 24 hours.
2. Account lockouts by username and IP.
3. Audit events by severity/category/action.
4. Critical/warning security alerts and acknowledgement status.
5. Payment/refund/charge reversal activity.
6. Unauthorized 403/404 attempts and cross-hotel/hotel object access.
7. Lock events: issued, revoked, denied, tampered, battery low.
8. Application 5xx and container health failures.

## Alert rules

- More than 10 login failures or account lockouts in 5 minutes.
- Any critical audit or payment alert.
- More than 5 forbidden authorization events in 10 minutes.
- Any card PAN/CVV or secret exposure pattern in logs.
- 5xx rate above 2 percent or p95 latency above 2 seconds.
- Container health failure or PostgreSQL/Redis availability failure.

## Data protection

Only structured security event fields may be ingested. Passwords, JWTs, cardholder data, CVV/PAN and provider secrets are excluded by application audit helpers. Retention and TLS must be configured per environment.
