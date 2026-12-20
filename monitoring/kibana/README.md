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

## Kibana saved searches and application alerts

`alert-rules.ndjson` currently contains saved searches that can be imported
from Kibana **Stack Management → Saved Objects**. These searches are not
scheduled Kibana rule objects. For scheduled email/webhook notifications,
configure a Kibana connector and create an Elasticsearch query rule in the
target deployment. The application separately creates persisted `SecurityAlert`
records and in-app notifications for account lockouts and suspicious payment
webhooks.

- More than 10 login failures or account lockouts in 5 minutes.
- Any critical audit or payment alert.
- More than 5 forbidden authorization events in 10 minutes.
- Any card PAN/CVV or secret exposure pattern in logs.
- 5xx rate above 2 percent or p95 latency above 2 seconds.
- Container health failure or PostgreSQL/Redis availability failure.

## Data protection

The `security` logger emits one JSON object per line for Filebeat/Logstash. Its
`hms` fields include `event_type`, `action`, `category`, `severity`, `success`,
actor ID/name and source IP. Passwords, JWTs, cardholder data, CVV/PAN and
provider secrets must never be included. Restrict index access and configure
retention and TLS in each deployment.

## Local stack

The optional stack in `docker-compose.monitoring.yml` collects Docker container
stdout. It does not collect processes started directly on the host. Use the
application Security Center and database audit tables for host-run development,
or add an approved host log shipper before relying on ELK for those processes.
