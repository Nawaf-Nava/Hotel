# المرحلة الخامسة — النشر الآمن والحوسبة السحابية

**Secure Cloud Deployment — Phase 5**

| البيان | القيمة |
|--------|--------|
| تاريخ التحديث | 2026-12-20 |
| النشر الحالي | Docker Compose موثق؛ Kubernetes manifests اختيارية؛ cloud deployment غير مفعل |
| البيئة المقترحة | AWS أو Azure أو GCP مع Managed PostgreSQL وWAF/DDoS وSecret Manager |
| خط CI/CD | GitHub Actions موجود؛ `.gitlab-ci.yml` مستخرج كنسخة DevSecOps جاهزة |

## 1. بيئة الإنتاج بـDocker

### Dockerfiles الآمنة

| المكوّن | التنفيذ |
|---------|---------|
| Backend | `python:3.12-slim-bookworm` الرسمية، Multi-stage builder/runtime، virtualenv، Gunicorn، runtime لا يشمل build-essential، مستخدم نظامي `app`، rootless runtime |
| Frontend | `node:20-alpine` للبناء و`nginxinc/nginx-unprivileged:1.27-alpine` للتشغيل، مستخدم غير جذر nginx، static build فقط |
| Images | لا توجد Dockerfiles تطبق تطبيق Django runserver للإنتاج، وتمنع الجذر من تشغيل backend runtime |
| Health | Docker HEALTHCHECK لـBackend وFrontend وDatabase وRedis |
| Secrets | `.env` خارج Git والصورة، placeholders فقط في `.env.examples` |

الملفات:

- `Dockerfile.backend`
- `frontend/Dockerfile.frontend`
- `docker-compose.yml`
- `docker-compose.prod.yml`
- `nginx/nginx.conf`
- `.github/workflows/docker-ci.yml`

### Network Isolation وCompose

- قاعدة `db` وRedis وCelery على شبكة Docker `internal: true`.
- Backend على شبكتي `internal` و`edge` للاتصال بالبيانات وعكس الواجهة.
- Frontend على `edge` فقط.
- المنافذ المباشرة للBackend/Frontend تُربط بـlocalhost في التطوير وتُحجب في الإنتاج.
- Edge nginx هو منفذ الحافة الوحيد في production، وعلى منفذي 80/443 مع redirect وTLS.
- كل الحاويات تطبق `no-new-privileges`, dropped capabilities وread-only rootfs، ما ينطبق على كل خدمة.

## 2. Kubernetes الاختياري

المجلد `k8s/` يحتوي نماذج قابلة للتحقق:

- `namespace.yaml`: Namespace `hms` مع Restricted Pod Security.
- `secret.example.yaml`: قالب سرّي لا يحتوي قيماً حقيقية.
- `configmap.yaml`: إعدادات إنتاج غير سرية.
- `backend-deployment.yaml`, `frontend-deployment.yaml`: replicas وhealth probes وlimits وnon-root/seccomp.
- `services.yaml`: Services داخلية للـbackend/frontend.
- `network-policies.yaml`: سياسة deny افتراضي ومنح ingress/egress محدود.
- `ingress.example.yaml`: TLS ingress وbody/rate limits.

المتطلبات قبل النشر:

1. استبدال registry image/tag بنظم digest وقصر pull policy إلى الجهة المعتمدة.
2. إنشاء Secrets عبر External Secrets أو cloud Secret Manager؛ لا تطبيق secret template بقيم placeholder.
3. تثبيت CNI تدعم NetworkPolicy وIngress Controller وcert-manager.
4. استخدام Managed PostgreSQL وRedis في السحابة بدلاً من StatefulSets ما لم يكن التشغيل الداخلي مطلوباً.
5. تشغيل `kubectl apply --dry-run=server -f k8s/` وفحص Pod Security Admission وRBAC.

## 3. DevSecOps Pipeline

### GitHub Actions الموجود

| Workflow | المراحل |
|----------|----------|
| backend-ci.yml | Lint، Flake8، Bandit، Django check، migrations، pytest، deployment check، pip-audit |
| frontend-ci.yml | npm install، ESLint، build، npm audit |
| security-scan.yml | Sonar optional، OWASP Dependency-Check، ZAP baseline |
| docker-ci.yml | build backend/frontend، تحقق non-root/Gunicorn، Compose config/build/start/health |
| pr-validation.yml | merge conflicts، large files، secret patterns، .env files |

### GitLab Pipeline

الملف `.gitlab-ci.yml` يوفر Pipeline stages:

1. validate
2. sast
3. test
4. dependency
5. build
6. dast
7. deploy

الـbuild يرسل صوراً إلى `CI_REGISTRY` بعلامة commit SHA، وdeployment production يدوي ويمنع نشر غير معتمد.

لا يُعتبر Jenkins/GitLab مطلوباً إذا كان GitHub Actions هو خط النشر المعتمد، لكن النسخة GitLab تسلم كبديل للطلب الأكاديمي.

## 4. Cloud Security — AWS/Azure/GCP

التطبيق غير منشور حالياً على cloud provider في المستودع، لذلك تصميم السحابة أدناه is reference architecture وليس claim لنشر فعلي.

### AWS مرجع

| الطبقة | خدمة مرشحة | الضابط |
|--------|------------|--------|
| Entry/DDoS | CloudFront + AWS WAF + Shield | TLS، geo/managed rules، rate limits |
| Compute | ECS Fargate أو EKS | private subnets، non-root، no public IP |
| Database | RDS PostgreSQL Multi-AZ | encryption at rest, private endpoint, least privilege DB role |
| Cache | ElastiCache Redis TLS | private subnet, auth token, ACL, no public access |
| Secrets | AWS Secrets Manager / KMS | rotation, workload identity، لا secrets في env صورة |
| Logs | CloudWatch Logs/Alarms | Audit/security JSON، metric alarms، retention |
| Network | ALB/NLB، Security Groups، NACL | ingress 443 only، internal backend/data ports |
| IAM | OIDC deployment role/workload role | least privilege، MFA، لا long-lived access keys |

### Azure مرجع

- Azure Front Door/WAF + DDoS Protection.
- AKS أو Container Apps private ingress.
- Azure Database for PostgreSQL Flexible Server وAzure Cache for Redis.
- Key Vault وManaged Identity.
- Azure Monitor وLog Analytics/Defender.

### GCP مرجع

- Cloud Armor + External HTTPS Load Balancer.
- GKE أو Cloud Run private access.
- Cloud SQL PostgreSQL وMemorystore Redis.
- Secret Manager وCloud KMS/Workload Identity.
- Cloud Logging/Monitoring وCloud Audit Logs.

## 5. IAM Least Privilege

سياسات IAM يجب أن تفصل أدواراً إلى:

- CI role: push images، read/approve deployment، بدون admin access أو database access.
- Runtime backend role: read application secrets فقط، لا permission لإدارة clusters أو secrets غير المشروع.
- Database role: schema/application privileges فقط، لا owner/iam admin للمسؤولين العاديين.
- Monitoring role: read metrics/logs فقط.
- Operator role: deploy/restart بالـapproval، والـbreak-glass موقت ومُدقّق.

لا تستخدم access keys ثابتة في الـCI؛ استخدم GitHub OIDC أو GitLab OIDC إلى AWS/Azure/GCP.

## 6. التشفير والمراقبة

| المجال | المتطلب | الحالة |
|--------|---------|--------|
| البيانات أثناء النقل | TLS 1.2/1.3 + HTTPS فقط | منفذ في Edge nginx؛ cloud LB يسجل شهادة مزود |
| البيانات عند السكون | Managed DB/TLS volume وKMS key | إلزامي تشغيلياً؛ لا claim cloud real |
| النسخ الاحتياطي | EBS/PV/DB snapshot مشفر | مطلوب RPO/backup policy |
| الأسرار | Secret Manager/KMS | `.env` local فقط؛ K8s template بدون قيم |
| DDoS/WAF | Cloud WAF/Shield/Armor | cloud design only |
| Logging | security JSON to stdout -> shipping | جاهز؛ collector/SIEM cloud غير مفعل |
| Monitoring | health/metrics/alerts | healthchecks موجودة؛ cloud alarms مطلوب إنشاءها |

## 7. مخطط البنية السحابية

```mermaid
flowchart TB
    Internet[Internet Users] --> WAF[WAF / DDoS Protection]
    WAF --> LB[HTTPS Load Balancer / Ingress]
    LB --> Frontend[Frontend / React nginx]
    LB --> Backend[Backend / Gunicorn]
    Backend --> DB[(Managed PostgreSQL)]
    Backend --> Redis[(Managed Redis)]
    Backend --> Celery[Workers / Beat]
    Celery --> Redis
    Backend --> Secrets[Secret Manager / KMS]
    Backend --> Stripe[Stripe Hosted Checkout]
    Backend --> SMTP[SMTP Provider]
    Backend --> Lock[Smart Lock Provider]
    Backend --> Logs[Cloud Logging / SIEM]
    CI[GitHub/GitLab CI] --> Registry[Image Registry]
    Registry --> Backend
    Registry --> Frontend
    Monitor[Cloud Monitor / Alerts] --> OnCall[Security/Operations]
    Logs --> Monitor
```

## 8. قائمة تشغيل قبل الإنتاج

- [ ] إنشاء DNS وشهادة TLS وتجربة TLS 1.2/1.3 وHSTS.
- [ ] تفعيل private subnets وmanaged DB/Redis بدون public IP.
- [ ] تفعيل Cloud WAF/Shield/Armor وrate limits.
- [ ] إعداد KMS encryption وDB/backup encryption.
- [ ] إنشاء Cloud IAM roles بأقل صلاحية واستخدام OIDC.
- [ ] شحن Security/Audit logs، retention وreal-time alerts.
- [ ] تشغيل PostgreSQL backup وآلية restore drill.
- [ ] تشغيل image scanning وSAST/DAST في CI قبل نشر الـmain/staging.
- [ ] استبدال secret placeholders بمراجع Secret Manager.
- [ ] تشغيل smoke test وhealth check بعد deployment.

## 9. حالات التسليم المطلوبة

- Docker artifacts وCompose/Pipeline: تم توثيقها والـCI موجود.
- Kubernetes Deployment/NetworkPolicy/Secrets template: متوفر في `k8s/`.
- GitLab CI alternative: `.gitlab-ci.yml` متوفر.
- Cloud architecture/policies: موثقة في هذه المرحلة.
- Production screenshot evidence: يجب تصوير Dashboard CI/cloud عند التنفيذ.
- Actual cloud deployment: غير منفذ حتى وجود حساب cloud ومفاتيح and approved account.

## 10. المرجعيات

- `docker-compose.yml`, `docker-compose.prod.yml`, `Dockerfile.backend`, `frontend/Dockerfile.frontend`
- `.github/workflows/docker-ci.yml`, `.github/workflows/security-scan.yml`, `.gitlab-ci.yml`
- `k8s/`
- `../05_deployment_cloud/DEPLOYMENT_SECURITY.md`
- `../06_monitoring_incidents_maintenance/INCIDENT_RESPONSE.md`
