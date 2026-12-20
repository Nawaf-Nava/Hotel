# Incident Response Plan

Last updated: 2026-12-16

## 1. Purpose & Scope

This plan covers security and availability incidents affecting the Hotel Management System: account compromise, credential stuffing, authorization bypass/tenant data leak, financial manipulation, payment data exposure, dependency compromise, data loss/corruption, container/host compromise, and prolonged service outage.

## 2. Roles & Contacts

| Role | Responsibility | Assigned To |
|------|----------------|-------------|
| Incident Commander (IC) | Declares severity, coordinates response, approves communications | On-call lead / Engineering Manager (fill in) |
| Security Lead | Investigation, containment, evidence handling, secret rotation | Security on-call (fill in) |
| Platform/DevOps | Infrastructure isolation, logs, backups, restoration, TLS/DNS | Platform on-call (fill in) |
| Data/DB Owner | DB integrity checks, backups, evidence snapshots | DBA/Backend on-call (fill in) |
| Communications | Customer/regulator/internal updates | Product/Management (fill in) |

Maintain an up-to-date private contact roster and out-of-band communication channel (not dependent on the compromised system).

## 3. Severity Levels

| Severity | Definition | Examples | Response Target |
|----------|------------|----------|-----------------|
| **SEV-1 Critical** | Active data breach, admin compromise, financial loss in progress, full outage | Cross-tenant data exposure, leaked encryption keys, unauthorized refunds, ransomware | Immediate (≤15 min), IC + Security + Platform |
| **SEV-2 High** | Confirmed vulnerability exploitable with limited scope or major feature outage | Single-account takeover, auth bypass on one module, payment ledger corruption | ≤1 hour |
| **SEV-3 Medium** | Suspicious activity, contained misconfiguration, degraded service | Repeated failed logins on one account, missing header after deploy, partial Celery backlog | ≤4 hours |
| **SEV-4 Low** | Minor policy/config issue, no confirmed impact | Dependency alert requiring triage, non-exploitable scanner finding | Next business day |

## 4. Detection Sources

- **Audit trail:** `core.AuditLog` / admin viewer `/api/audit-logs/` — actions such as `payment_refund`, `financial:charge_reversed`, `restaurant_order_paid`, `service_charge_to_booking`, admin user updates, shift actions.
- **Security logger:** JSON lines from logger `security` (stdout/container logs) — login failures, lockouts, denied actions.
- **Django `LoginAuditLog`:** login success/failure/lockout/token refresh/2FA/password change with IP and user agent.
- **Container healthchecks:** `docker compose ps`, `/health/`, edge nginx errors.
- **CI/security tooling:** Bandit, pip-audit, OWASP Dependency-Check, ZAP baseline, SonarQube (when configured), Docker build failures.
- **User/guest reports** and upstream provider notices.

## 5. Response Lifecycle

1. **Triage & Declare:** Validate report, assign severity, open incident channel/ticket, designate IC and scribe. Preserve evidence before changes.
2. **Contain:** Revoke tokens/sessions, disable compromised accounts, rotate exposed secrets, block offending IPs at edge, isolate affected containers/hosts, stop vulnerable component if needed.
3. **Eradicate:** Patch root cause, remove malicious artifacts/accounts, fix misconfiguration, update dependencies, rotate all potentially exposed credentials.
4. **Recover:** Restore from verified clean backups if integrity is uncertain, redeploy hardened images, verify healthchecks and smoke tests, monitor closely for recurrence.
5. **Notify:** Inform affected users/management/regulator per legal/policy timelines; avoid disclosing unverified specifics; document facts only.
6. **Post-Incident:** Complete blameless postmortem within 5 business days, add regression/security tests, update threat model/controls/docs, track remediation actions.

## 6. Scenario Playbooks

### 6.1 Credential Stuffing / Account Takeover

- Identify targeted accounts/IPs via `LoginAuditLog` and `AuditLog` (`login_failed`, `account_locked`), plus `security` logs.
- Confirm lockout behavior; block source IPs at edge nginx/firewall if abusive.
- Force password reset and revoke refresh tokens for affected users (token blacklist; rotate `JWT_SECRET_KEY` if widespread compromise suspected).
- Review actions performed by compromised accounts (bookings, payments, refunds, audit logs); revert unauthorized changes via audited workflow.
- Notify affected users; enable/require 2FA for staff roles (already available via TOTP).

### 6.2 Suspected Tenant Isolation / Authorization Breach

- Determine endpoints/objects and time window from access logs and audit entries.
- Disable affected API route/feature or restrict role if ongoing.
- Patch permission/queryset/serializer issue, add regression tests reproducing the cross-hotel or cross-user access.
- Assess data exposed, rotate secrets if responses leaked sensitive fields, notify affected hotels/guests per policy.

### 6.3 Financial Manipulation / Fraudulent Refund or Charge

- Query `AuditLog` for `payment_*`, `financial:*`, `restaurant_order_*`, `service_*` actions around incident window.
- Freeze suspect accounts; preserve DB snapshots of `Payment`, `Invoice`, `InvoiceItem`, `BookingServiceCharge`, `RestaurantOrder`, `ServiceRequest` and audit rows.
- Reconcile booking balances, invoice totals and order/request statuses; reverse invalid charges/refunds through application logic where correction is needed and document every manual adjustment.
- Rotate credentials if staff account compromise suspected; review manager/admin role assignments.

### 6.4 Payment Card / Sensitive Data Exposure

- Remember no full PAN/CVV should exist in the system; if found in logs/DB/backups treat as high severity and remove, rotate `FIELD_ENCRYPTION_KEY` if encrypted fields may be exposed (requires migration plan), rotate DB/secret credentials.
- Notify Security Lead/management and follow applicable PCI/legal obligations.

### 6.5 Compromised Host / Container

- Isolate host/container from network; preserve disk/memory evidence if feasible; do not destroy logs.
- Rebuild images from known-good pipeline commit, redeploy to clean host, rotate all secrets reachable from compromised environment (DB, Redis, JWT, Django, Fernet, SMTP, CI tokens).
- Audit CI/CD for unauthorized changes (workflow files, branch protections, secrets access).

### 6.6 Dependency / Supply Chain Vulnerability

- Confirm affected package/version against vulnerability advisory (Dependency-Check/pip-audit/npm audit/CVE).
- Patch/upgrade, rebuild, run full tests and deploy; if active exploitation suspected follow breach playbook.
- Record suppression rationale only for confirmed false positives with review/expiry.

### 6.7 Data Loss / Database Corruption

- Stop writes if corruption is ongoing; snapshot current DB state for analysis.
- Restore latest verified encrypted backup into isolated environment, validate integrity, then cut over with data-loss window clearly documented.
- Reconcile bookings/payments/charges created after backup timestamp if recoverable from logs/audit.

## 7. Evidence Handling

- Preserve logs, audit records, DB snapshots, container images and command history; hash evidence files and store in restricted location.
- Record timeline (UTC), actions taken, operators and decisions in incident ticket.
- Do not store secrets/tokens/card data in incident tickets or chat.

## 8. Communication Templates

- **Internal initial:** "SEV-X declared at <UTC time> affecting <system/component>. IC: <name>. Current understanding: <facts>. Next update by <time>."
- **User-facing (after factual validation):** "We identified and contained a security incident affecting <scope>. <What we did>. <What users should do>. For questions contact <channel>."
- **Closure:** "Incident SEV-X resolved at <time>. Root cause: <summary>. Remediation and monitoring in place. Postmortem scheduled."

## 9. Post-Incident Requirements

- Blameless postmortem covering root cause, detection gap, response timeline, impact and contributing factors.
- Action items with owners/due dates: code fixes, tests, monitoring/alert tuning, documentation/threat-model updates, credential rotation confirmation.
- Verify fixes in CI and production; update `../00_project_management/CHANGELOG.md` where appropriate.

## 10. Quick Reference Commands

```bash
# Service status & health
docker compose ps
curl -fsS https://<host>/health/

# Recent security/audit logs
docker compose logs --since=1h backend | grep -iE 'security|audit|error'
docker compose logs --since=1h nginx

# Stop/deploy controlled state (prod)
docker compose -f docker-compose.yml -f docker-compose.prod.yml down
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d

# DB snapshot (adapt names/credentials)
docker compose exec -T db pg_dump -U "$RDS_USERNAME" "$RDS_DB_NAME" > incident-snapshot.sql
```

(Ensure `RDS_USERNAME`/`RDS_DB_NAME` are set in the shell or source a protected environment; never commit incident snapshots or secrets.)
