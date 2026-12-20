# التقرير الفني الشامل لنظام إدارة الفنادق الآمن

**Executive Technical Report — Security Engineering Project**

الإصدار: 1.0 | التاريخ: 2026-12-20

## القسم الأول: الملخص التنفيذي

نظام إدارة الفنادق هو منصة modular monolith مبنية بـDjango REST وReact وPostgreSQL وRedis وDocker، وتغطي المصادقة، الحجوزات، المدفوعات، المطاعم، الخدمات الإضافية، الموظفين، الأقفال الذكية، السجلات والتقارير. أهم الإنجازات هي RBAC وعزل الفندق ومالك الكائن، حساب الأسعار خادمياً، القيود والمعاملات، تشفير الحقول الحساسة، JWT/2FA وقفل الحساب، مراجعة أمنيّة، حاويات غير جذرية، CI security وdashboards للتنبيهات والمراقبة.

التحديات المتبقية: نشر cloud فعلي، SIEM كامل، database audit immutability، OAuth2 third-party، guest MFA والتوسع لNFC/QR بالعتاد الحقيقي، وتجربة Microsoft Threat Modeling Tool وSonar/ZAP/Burp بقواعد اعتماد حقيقية.

## القسم الثاني: المقدمة والخلفية النظرية

تنظم الفنادق PII والمال وبيانات الموظف وسجلات الدخول والأقفال والوثائق المالية. الأمن يتطلب CIA، RBAC/least privilege، secure SDLC، defense in depth، OWASP Top 10، STRIDE، غير قابلية الإنكار، والامتثال لـPCI DSS/GDPR. المشروع يفصل الحافة والواجهة والبيانات، ويحول المدفوعات إلى Hosted Checkout ولا يخزن PAN/CVV.

## القسم الثالث: التحليل والتصميم

راجع الوثائق:

- `PHASE1_SECURITY_REQUIREMENTS.md`: الأصول وCIA والمتطلبات وأصحاب المصلحة ومصادر التهديد.
- `PHASE2_SECURE_DESIGN_THREAT_MODEL.md`: High-level architecture وDFD والشبكة وSTRIDE وMicrosoft Tool وأدلة الأنماط.
- `SECURITY_REQUIREMENTS_AR.md`: المتطلبات الوظيفية وغير الوظيفية والتتبع والفجوات.
- `THREAT_MODEL_STRIDE.md`: STRIDE وResidual risks وسيناريوهات abuse.
- `SECURITY_ARCHITECTURE.md`: حدود الثقة والأدوار والطبقات والماليات والتدقيق.

الأصول تشمل PII، الدفع والفواتير، الموظفين والصلاحيات، AuditLog، الأسرار، الغرف والأقفال. Defense in Depth يغطي TLS/Nginx، JWT/RBAC، ORM/transactions، encryption، containers، CI/logging.

## القسم الرابع: التطوير والتنفيذ

التقنيات: Django/DRF، React 19، PostgreSQL، Redis، Celery، Docker Compose، Gunicorn وnginx. اختيرت لأنها تدعم RBAC وORM وmiddleware وAPI، وتفصل الواجهة عن التطبيق وتسمح بعزل الشبكات وقواعد القيود.

أمثلة أمنية:

- `core/permissions.py`: helpers للعزل والفندق والmodule role matrix.
- `bookings/pricing.py`: الحساب على الخادم ولا اعتماد على أسعار العميل.
- `payments/gateways.py` و`payments/providers/stripe_gateway.py`: Adapter وWebhook HMAC وHosted Checkout ولا PAN/CVV.
- `restaurants/services.py`: `OrderFactory` و`RoomChargeAdapter` وإنشاء آمن وعزل ledger.
- `room_access/services.py`: time-limited encrypted credentials وإلغاء عند الخروج.
- `core/audit.py` و`core/alerts.py`: AuditLog وJSON security logger وتنبيهات.

حماية OWASP Top 10:

1. Broken Access Control وIDOR: ownership وhotel scope وtests.
2. Cryptographic Failures: TLS، HSTS، Argon2، Fernet، مفاتيح Env/Secret Manager.
3. Injection: ORM وDRF validation؛ لا SQL raw من client أو OS shell من مدخلات.
4. Insecure Design: server pricing، state machines، least privilege، Secure Fail وtransactions.
5. Misconfiguration: DEBUG=False، أسرار إلزامية، CORS/CSRF allow-lists، non-root containers.
6. Vulnerable Components: Bandit/pip-audit/npm audit/Dependency-Check/ZAP.
7. Authentication Failures: JWT قصير، refresh rotation، 2FA، lockout 5/15، password policy.
8. Integrity Failures: HMAC webhook، idempotency وProvider-neutral adapter.
9. Logging Failures: AuditLog، LoginAuditLog، SecurityAlert وstdout JSON؛ SIEM external remains deployment responsibility.
10. SSRF: مدخلات خارجية لا تحكم HTTP targets؛ HTTPS API، provider allow-list and timeout required operational hardening.

## القسم الخامس: الاختبار والتحقق

راجع `PHASE4_SECURITY_VERIFICATION_TESTING.md` و`reports/phase4-bandit.json`.

نتائج محلية:

- Django system check: 0 issues.
- Backend test suite: 267 passed.
- Stripe gateway tests: 9 passed.
- Bandit: كان MEDIUM B310 في Stripe urlopen؛ بعد تقييد API base بـHTTPS وإضافة nosec موثقة، أعاد الفحص 0 findings.
- pip-audit: لا تقرير نهائي بسبب timeout شبكة PyPI، ويجب تشغيله في CI/شبكة مستقرة.

SAST/DAST: GitHub workflows للبندقية، Dependency-Check، ZAP، Docker، Sonar optional. يحتاج تنفيذ authenticated ZAP/Burp/Sonar PDF فعلي من بيئة المعتمد أو GitHub Secrets لإغلاق تسليم الدكتور بشكل خارجي.

## القسم السادس: النشر والمراقبة

Docker وCompose وproduction TLS موجودة، Docker images multi-stage، non-root وread-only/Network isolation. Kubernetes templates في `k8s/` وGitLab alternative في `.gitlab-ci.yml`.

المراقبة: Security Center، `/api/monitoring/overview/`, `/api/audit-logs/`, `/api/security-alerts/`, health, Docker healthchecks وstructured JSON logs. LoginAuditLog emits success/failure/lockout and related auth events to the `security` logger for SIEM collection. ELK optional in `docker-compose.monitoring.yml` with Filebeat/Logstash/Elasticsearch/Kibana. Kibana NDJSON files are saved searches, while immediate application alerts are persisted in SecurityAlert; scheduled external Kibana alerts require a configured connector and query rules. Filebeat reads Docker stdout only, not local host-run Django/Vite processes.

## القسم السابع: الحوادث والصيانة

`INCIDENT_RESPONSE.md` و`PHASE6_MONITORING_INCIDENTS.md` تحددان Identification وContainment وEradication وRecovery وLessons Learned. سيناريو 500 card exposure يتبع SEV-1، evidence preservation، revoke/rotate، search PAN/CVV، eradication، recovery، notifications وفقPCI/GDPR، وpostmortem.

`PATCH_MANAGEMENT_PLAN.md` يحدد Critical 24 ساعة، High 7 أيام، Medium 30 يوماً وLow 90 يوماً، مع staging tests وrollback وapprovals وCVE suppression expiry.

## القسم الثامن: الخلاصة والتوصيات

الإنجازات الأساسية هي بنية آمنة، فصل صلاحيات وhotel tenancy، payment/ledger integrity، تقنيات المصادقة والتشفير، حماية حاويات، CI وdocumentation كاملة.

التوصيات: تشغيل SIEM/SAST/DAST خارجي، migrating JWT to HttpOnly cookies، database trigger/audit immutability، real PSP/QR/NFC، automated backups and restore, OAuth2 for third-party clients، load test and WAF، وcloud deployment in one of AWS/Azure/GCP with OIDC least privilege.

## المراجع

- OWASP Foundation. *OWASP Top 10:2021 and 2025 Edition*. https://owasp.org/Top10/
- OWASP Foundation. *OWASP API Security Top 10*. https://owasp.org/API-Security/
- OWASP Foundation. *Application Security Verification Standard (ASVS)*.
- OWASP ZAP. *ZAP Documentation*. https://www.zaproxy.org/docs/
- OWASP Dependency-Check. https://owasp.org/www-project-dependency-check/
- Microsoft. *Threat Modeling Tool*. https://learn.microsoft.com/azure/security/develop/threat-modeling-tool
- PCI Security Standards Council. *PCI DSS* and SAQ-A guidance.
- European Commission. *General Data Protection Regulation (GDPR)*.
- Django Software Foundation. *Django Security Documentation*.
- Docker. *Docker Security and Docker Compose Documentation*.
- Elastic. *Elastic Stack Documentation*.
