# المرحلة السادسة — المراقبة والاستجابة للحوادث والترقيعات

**Monitoring, Incident Response & Patch Management — Phase 6**

| البيان | القيمة |
|--------|--------|
| تاريخ التحديث | 2026-12-20 |
| المراقبة الحالية | Security Center، AuditLog، LoginAuditLog، structured JSON security stdout، Docker/DB/Redis health |
| المراقبة الموسعة | ELK Docker stack اختياري في `docker-compose.monitoring.yml`؛ Docker stdout فقط |
| الاستجابة | خطة خمس مراحل وسيناريو تسريب 500 بطاقة |
| الترقيعات | ملف سياسة ومواعيد وrollback مخصص |

## 1. نظام المراقبة والتسجيل

### 1.1 مصدر البيانات المراقب

| المصدر | الأحداث | الهدف |
|--------|---------|--------|
| LoginAuditLog | نجاح/فشل دخول، قفل، refresh، logout، 2FA | كشف credential stuffing وaccount takeover |
| AuditLog | عمليات مالية، صلاحيات، حجوزات، تدقيق، أقفال | كشف misuse، repudiation، تسريب، تغيير صلاحية |
| SecurityAlert | lockout، Webhook فشل، lock tamper، credential issue failure | تنبيه لحظي وأولوية أحداث حساسة |
| Docker/Nginx | health, 5xx, ingress, request limits | توفر وخريطة هجوم وDoS |
| CI Security | dependency, SAST, DAST, image scans | منع إصدار ثغرة أو اعتماد ضعيف |
| Cloud SIEM | ELK/Splunk/Cloud logs | correlation واحتفاظ وتحقيقات خارجية |

### 1.2 لوحة المراقبة — Security Center

الواجهة المتاحة في `frontend/src/pages/security/SecurityCenter.jsx` تعرض:

- إحصاء التنبيهات غير المعتمدة.
- تنبيهات حسب الشدة والفئة والحالة.
- acknowledge للتنبيه مع سجل تدقيق.
- Admin Monitoring Overview مع:
  - Database/Cache health
  - عدد المستخدمين والفنادق والغرف والحجوزات والمدفوعات والأقفال
  - open alerts وcritical alerts خلال 24 ساعة
  - failed logins وsecurity/audit events
  - recent alerts/recent events

مركز الأمن هو لوحة التطبيق الفعلية. ملفات Kibana في `monitoring/kibana/alert-rules.ndjson` هي **Saved Searches قابلة للاستيراد** وليست Kibana scheduled rule objects؛ التنبيه الفوري المفعّل في التطبيق ينتج `SecurityAlert` وإشعارًا داخليًا عند قفل الحساب وبعض إشعارات webhook المشبوهة. يلزم إنشاء Connector وElasticsearch query rules في Kibana لإرسال تنبيهات SIEM مجدولة خارج التطبيق. ELK يجمع Docker stdout عبر Filebeat؛ لا يجمع عمليات Django/Vite التي تعمل مباشرة على Linux.

سجلات logger `security` تخرج كسطر JSON خام يحوي `event_type`, `category`, `action`, `severity`, `success`, actor وIP. لا تضع في هذه السجلات كلمات مرور أو tokens أو PAN/CVV أو أسرار مزود الدفع. صلاحيات ELK والاحتفاظ والتشفير أثناء النقل إعدادات نشر مطلوبة.

### 1.3 قواعد التنبيه

| القاعدة | الشرط المقترح | الأولوية |
|---------|---------------|----------|
| فشل دخول متكرر | ≥10 lockout/login_failed خلال 5 دقائق لمستخدم أو IP | High |
| ثغرة صلاحيات | ≥5 403/404 من طلبات objects في 10 دقائق | High |
| حدث حرج | severity=critical أو security_alert category=payment/data | Critical |
| تلاعب مالي | payment_refund/refund/financial reversal غير متوقع داخل نافذة قصيرة | Critical |
| تغيير صلاحية | role/status/privilege change خارج صف المسؤولين المعتمدين | Critical |
| اختراق أقفال | tamper/access_denied/battery_low spike | High |
| 5xx/latency | 5xx >2% أو p95 >2s لمدة 5 دقائق | High |
| صحة الحاوية | health failure لأكثر من فترتين | High |
| سعة DB/Disk | utilization >80% أو backup failure | Medium |
| TLS | expiry <14 يوماً | Medium |

## 2. خطة الاستجابة للحوادث

### المرحلة 1 — Identification والتصنيف

- يُسجل Incident ID وUTC timeline ومصدر الكشف.
- الأولوية: SEV-1 حرج، SEV-2 عالي، SEV-3 متوسط، SEV-4 منخفض.
- يُعين Incident Commander وSecurity Lead وPlatform/DB/Communications owners.
- الأدلة محفوظة قبل التغيير.

### المرحلة 2 — Containment

- عزل الحسابات والحاويات المصابة ورفض IP abusive وblock مؤقت للfeature المؤثرة.
- إبطال JWT refresh، reset كلمات مرور، rotate secrets وprovider keys بحسب الشبهة.
- قطع network إلى DB/Redis أو عزل host دون حذف الأدلة.
- حفظ snapshots وLogs وcontainer image hashes.

### المرحلة 3 — Eradication

- patch root cause، حذف حسابات أو artifacts خبيثة، إغلاق misconfiguration.
- إضافة regression test ورفع dependency/container fixes.
- تدوير Django/JWT/Fernet/DB/Redis/SMTP/Stripe/CI credentials التي وصل إليها المهاجم.

### المرحلة 4 — Recovery

- إعادة بناء الصور من commit موثوق، نشر staging ثم production تدريجياً.
- استعادة backup مشفر عند تعطل سلامة البيانات والتحقق من Integrity.
- health/Smoke tests، رصد heightened، مراقبة recurrence 24–72 ساعة.

### المرحلة 5 — Lessons Learned

- Blameless postmortem خلال 5 أيام عمل.
- تحليل root cause وMTTD/MTTR وdetection gaps.
- تحديث threat model وmonitoring rules وpolicy وpatch SLA وtraining.

## 3. سيناريو عملي — تسريب 500 بطاقة ائتمان

> افتراض: توجد مؤشر إلى 500 بطاقة ائتمانية في database أو files/logs/backups أو exposure خارجي.

### التقدير الأولي

- تصنيف الحدث: SEV-1 Critical. الخطر يشمل fraud، GDPR/PCI DSS notification، وفقد الثقة.
- نقطة الحقيقة: المشروع مصمم ألا يخزن PAN/CVV، لذلك يتم التحقق أولاً من وجود بيانات بطاقات حقيقية خارج نطاق التصميم، في SavedCard أو logs أو backup أو provider response.
- لا يفترض أن كل 500 رقم هو PAN صالح؛ يجري tokenization/minimization فقط دون كتابة بيانات البطاقة في tickets.

### Identification — التوقيت والسياق

1. احفظ `/api/audit-logs/`, `LoginAuditLog`, `SecurityAlert`, `GatewayEvent`, DB logs، container logs وbackup inventory.
2. حدد النافذة: أول exposure وآخر exposure ووقت الاكتشاف، واحسب 500 record وطرق الحساب وحجم البيانات.
3. استعلم عن API viewers/export/s3/storage/backup/admins وممن لهم access إلى SavedCard وpayment tables.
4. راجع `StripeGateway` logs، provider portal، ووجود PAN/CVV في request/response/gateway metadata.
5. حدد affected merchants/cardholders/last4/issuer jurisdictions دون كشف full PAN في التقرير.

### Containment خلال أول ساعة

- عزل endpoint/export/admin/worker المرتبط بـexposure إن كان نشطاً.
- إبطال refresh/JWT للأجهزة ذات الوصول المشكوك، قفل الحسابات عالية الامتياز، تغيير passwords/MFA.
- rotate DB password، Django/JWT/Fernet، Stripe secret/webhook secret، SMTP وCI secrets حسب scope.
- تعطيل payment/Checkout مؤقتاً فقط إذا كانت البصمة تؤثر في استقبال card data؛ لا يغير النظام إلى PAN handling.
- حافظ على evidence encrypted/hashed، ودوّن actions وتوقيتهم وactor IDs.

### Eradication

- ابحث في PostgreSQL، Redis، media, logs, backups وS3/object storage عن PAN/CVV/track data.
- إذا وُجدت بيانات بطاقات حقيقية:
  - احذفها secure وراجع backup copies وrestore points.
  - أوقف سبب التسريب (debug view، log field، export، misconfigured storage، insecure integration).
  - طبّق data masking، encryption at rest، access logging وread-only card fields.
- افحص re-encryption/rotation requirements لـFernet وDB keys ولا تفقد البيانات Encrypted.
- patch التطبيق وإضافة tests تمنع استجابة PAN/CVV أو تسجيلها.

### Recovery

- استبدل images بتجزئة مأمونة، لا آخر build غير موثق.
- استعد DB clean snapshot أو تنفيذ migration/cleanup verified في isolated environment.
- تحقق من الصلاحيات، 2FA، JWT revocation، TLS، alerts، backups وpayment provider contract.
- أبقِ heightened monitoring لـPCI/GDPR indicators لمدة 30 يوماً.

### Notifications والإخطارات

- أبلغ فريق PCI/DPO/الاتحاد الوطني/جهة تنظيمية حسب المتطلبات القانونية والاتفاقيات؛ PCI thresholds تختلف حسب scope وissuer/acquirer.
- GDPR high-risk: إخطار supervisory authority خلال 72 ساعة متى انطبق؛ إخطار البيانات المتأثرة دون تأخير عند احتمال خطر مرتفع.
- PCI: إخطار acquirer/payment brand/Stripe حسب contractual/operational procedures.
- لا تجمع أو تحفظ PAN لحساب الضحايا في ticket أو email، واستخدم آخر 4 فقط.

### Post-Incident

- postmortem root cause، MTTD/MTTR، affected systems، unauthorized access، notification decisions.
- قائمة عمل بالمالك والتاريخ؛ إزالة raw card data، DLP، SIEM alert، backup filtering، log review، penetration re-test.

## 4. إدارة الترقيعات

سياسة كاملة في `../06_monitoring_incidents_maintenance/PATCH_MANAGEMENT_PLAN.md`:

- Critical: احتواء خلال 24 ساعة.
- High: ≤7 أيام.
- Medium: ≤30 يوماً.
- Low: ≤90 يوماً.
- التحديثات تجتاز staging وtests وCI وapproval، ثم rollout production مع rollback/backup.
- Dependency suppressions لا تكون دائمة وتطلب owner وexpiry rationale.

## 5. معايير القبول للمرحلة السادسة

1. لوحة Security Center تعرض alerts ومقاييس failed login وDB/cache وhealth/security events.
2. ELK اختياري في Compose، وSaved Searches قابلة للاستيراد؛ تنبيهات التطبيق الفورية تعمل للأحداث المحددة أعلاه. تنبيهات Kibana المجدولة تحتاج Connector وقواعد تُنشأ في بيئة ELK المستهدفة. لا يوجد PAN/secret ingestion.
3. خطة incident response تتضمن identification/containment/eradication/recovery/lessons learned.
4. سيناريو تسريب 500 بطاقة يحدد احتواء وتوثيق وإشعارات وفحص بيانات وpost-incident.
5. patch management يحتوي SLA للتصنيف واختبار staging وrollback/owner tracking.
6. المشروع النهائي يعرض GitHub README/commit history/presentation/video evidence باحترام البيانات الحساسة.
