# المرحلة الثالثة — التطوير والبرمجة الآمنة

**Secure Implementation — Phase 3**

| البيان | القيمة |
|--------|--------|
| تاريخ التحديث | 2026-12-20 |
| Backend | Python + Django 5.2 + Django REST Framework |
| Frontend | React 19 + Vite + MUI + Axios |
| Data | MySQL 8 locally; PostgreSQL 15 in Docker Compose / CI; Redis 7 / Django ORM |
| Deployment | Docker Compose / nginx / Gunicorn / Celery |
| Security baseline | OWASP ASVS + OWASP Top 10 + PCI DSS SAQ-A scope + CIA |

## 1. بيئة التطوير والتقنيات المختارة

| المكوّن | التقنية المختارة | السبب الأمني |
|---------|-----------------|--------------|
| Backend | Django/DRF | ORM، validation، middleware، CSRF، RBAC وخدمات حماية جاهزة |
| Frontend | React 19 + Vite + Axios | escaping افتراضي، فصل واجهة/خدمة API، عدم افتراض نجاح العميل؛ CSP يرسلها Nginx كـ HTTP response header وليس React |
| قاعدة البيانات | MySQL 8 للتطوير المحلي؛ PostgreSQL 15 في Docker Compose / CI | قيود ومعاملات عبر Django ORM؛ قيود MySQL متوافقة بما فيها معرض الفندق؛ تشفير حقلي انتقائي وليس شاملاً لكل PII أو للقرص؛ فصل أدوار DB يحتاج إعداد نشر إضافياً |
| كاش/جلسات/مهام | Redis 7 | قفل المحاولات، cache، broker Celery، لا منفذ خارجي في Production |
| Containerization | Docker Compose + nginx | غير جذرية، read-only، dropped capabilities، شبكات edge/internal وTLS |
| Kubernetes | اختياري؛ قوالب manifests موجودة تحت `k8s/` | غير منشور أو متحقق على cluster؛ أسماء الصور والأسرار والشهادات placeholders، ويتطلب CNI/Ingress وموارد PostgreSQL/Redis وserver-side dry-run قبل اعتماده |

## 2. تطبيق OWASP Top 10

| الثغرة | الضوابط التطبيقية | دليل المشروع | الحالة |
|--------|-------------------|--------------|--------|
| Broken Access Control / IDOR | RBAC، HasModuleRole، accessible_hotels، can_manage_hotel، ملكية الكائن، حقول read-only | `core/permissions.py`, views/serializers, اختبارات cross-user/cross-hotel | منفذ |
| Cryptographic Failures | TLS 1.2/1.3 عند Edge Nginx، HSTS، AES-256-GCM للكتابات الجديدة مع قراءة Fernet القديمة، Argon2id لكلمات المرور، مفاتيح من البيئة، عدم تخزين PAN/CVV | settings.py, core/encryption.py, core/fields.py, payments, nginx | تشفير الحقول المحددة منفذ؛ القيم القديمة قابلة للترقية بأمر `upgrade_field_encryption`. تشفير أقراص/نسخ قاعدة البيانات وإدارة المفاتيح المركزية مسؤولية نشر منفصلة |
| SQL/Code/Command Injection | Django ORM/Parameterized SQL، DRF validation، لا أوامر OS من مدخلات المستخدم | reviews/tests | منفذ؛ تحقق مستمر مطلوب |
| Insecure Design / Secure by Default | الأسعار خادمياً، machines states، transactions، أقل صلاحية، secure fail | bookings/pricing.py, payments/services.py, serializers/views | منفذ؛ CAPTCHA/WAF وDB triggers إضافية |
| Security Misconfiguration | DEBUG=False افتراضياً، مفاتيح إلزامية، CORS allow-list، CSRF، Django SecurityMiddleware؛ CSP وsecurity headers للواجهة من Nginx | settings.py, compose, `.env.examples`, frontend/nginx.conf | ضوابط الكود موجودة؛ إعداد الأسرار الفعلية ومراجعة الرؤوس بعد النشر مطلوبان |
| Vulnerable and Outdated Components | Bandit، pip-audit، npm audit، Dependency-Check، ZAP | `.github/workflows`, requirements | منفذ في CI؛ SBOM وتحديثات دورية متبقية |
| Authentication Failures | MFA للطاقم، JWT قصير، تدوير refresh وإبطال، قفل 5/15، سياسات كلمة مرور | authentication, two_factor.py | منفذ؛ scoped auth throttle وguest MFA اقتراحات |
| Software/Data Integrity Failures | HMAC Webhook، idempotency، عقود Adapter، migrations قياسية، حماية CI | payments/gateways.py/providers/stripe_gateway.py | منفذ جزئياً؛ code signing/SBOM يتطلب CI |
| Security Logging and Monitoring Failures | AuditLog، LoginAuditLog، LockEvent، SecurityAlert، security JSON logger، health/monitoring | core/audit.py, core/alerts.py | منفذ؛ SIEM خارجي مطلوب |
| SSRF | External URLs لا تأتي من مدخلات المستخدم؛ Stripe API ثابت HTTPS؛ provider registry server-side؛ timeout وgeneric provider errors | payments/gateways.py, stripe_gateway.py | منفذ جزئياً؛ allow-list نطاقات مزيداً مطلوباً تشغيلياً |

## 3. متطلبات البرمجة الآمنة للفندق

### 3.1 منع التلاعب بالمدفوعات

- الأسعار والإجماليات تُحسب في الخادم من مخرجات قاعدة البيانات، ولا تعتبر حقول السعر والـtotal من العميل مصدر الحقيقة.
- Stripe هو موصل Hosted Checkout اختياري؛ النظام لا يستلم PAN/CVV.
- Webhook يتحقق من التوقيع والـraw body والنافذة الزمنية وGatewayEvent لمنع replay.
- المبلغ والمرجع والعملة والـoutstanding balance تُثبت قبل عملية الدفع أو الاسترداد.
- نطاق PCI DSS يحده موفّر Hosted Checkout؛ اعتماد SAQ-A ومسؤولية الشهادة على المشغل.

الملفات المرجعية:

- `backend/bookings/pricing.py`
- `backend/payments/services.py`
- `backend/payments/gateways.py`
- `backend/payments/providers/stripe_gateway.py`
- `project-documentation/PCI_DSS_COMPLIANCE.md`

### 3.2 منع التملص من دفع الخدمات

يجب أن يكون الخروج مشروطاً بتسوية جميع المبالغ المستحقة المرتبطة بالحجز.

الضوابط المنفذة:

1. كل خدمة إضافية ترتبط بالحجز عبر `BookingServiceCharge.source_type/source_id`.
2. الاسترجاع يلغي الـcharge والـInvoiceItem ويربط سجل التدقيق.
3. endpoint الخروج يعيد تحقق الصلاحية والحالة ويرفض خروج الحجز غير المسوى، بما في ذلك الرسوم الجديدة التي تصل في نفس الطلب.
4. المبالغ المتراكمة تُعرض في `Booking.amount_due` وتُستخدم لتحديث حالة الدفع والفوترة.
5. يسجل تنبيهاً أمنياً عند محاولة الخروج مع رصيد مستحق؛ وتبقى حالة الحجز واعتمادات الباب كما هي حتى التسوية.

الحقول والوظائف المرجعية:

- `backend/bookings/models.py` — `amount_due`, `payment_status`, `check_out`
- `backend/payments/models.py` — `Invoice.balance_due`, `sync_booking_payment_status`
- `backend/payments/services.py` — charge/reversal helpers

### 3.3 حماية أبواب الفندق الإلكترونية

- رموز PIN/mobile key/card لها `valid_from` و`valid_until` وتُعزل زمنياً.
- الحقول الحساسة للرمز مشفرة بـ`EncryptedCharField`.
- جميع أحداث `issue/revoke/rotate/unlock/denied/tamper/battery_low` تسجل في `LockEvent` و`AuditLog` عند توفر السياق.
- revoke لجميع اعتمادات الحجز عند check-out/cancel/no-show.
- يتضمن التصميم إضافة QR أو NFC كـcredential type؛ التنفيذ يحتاج مزوّد فعلي وتوقيع QR قصير العمر.

الملفات المرجعية:

- `backend/room_access/models.py`
- `backend/room_access/services.py`
- `backend/room_access/providers.py`
- `backend/room_access/tests.py`

## 4. إدارة الأسرار والبيانات الخارجية

- لا مفاتيح إنتاج داخل Python أو Docker أو Git.
- `SECRET_KEY` و`FIELD_ENCRYPTION_KEY` إلزاميان عند DEBUG=False.
- Stripe وSMTP وJWT مفاتيحها في متغيرات البيئة أو Secret Manager.
- `.env` غير صالح للتسليم/الCommit ويجب توفيره عبر CI أو Vault/Secret Manager.
- `.env.examples` يحتوي placeholders فقط.
- Vault أو AWS Secrets Manager مطلوبان لبيئة الإنتاج؛ لا يتم حقن الأسرار في Docker image layers أو السجل.
- مفاتيح الإنتاج منفصلة حسب البيئة ويتم تدويرها عند الاشتباه أو دورياً.

## 5. API Security

### المصادقة والتفويض

المشروع يدعم JWT Bearer للواجهة الحالية وOAuth 2.0 عبر Django OAuth Toolkit. OAuth يعلن Authorization Code مع PKCE وتجديد refresh token، وصلاحيات OAuth تتطلب read للقراءة وwrite للتعديل. يلزم إنشاء عميل OAuth من لوحة الإدارة وتحديد redirect URI موثوق قبل ربط أي تطبيق خارجي.

- Access lifetime افتراضي 15 دقيقة.
- Refresh lifetime افتراضي 7 أيام مع rotation وblacklist.
- كل endpoint حساس يتحقق من JWT ثم من permission class وhotel/object scope.
- لا اختيار مزود أو URL خارجي من مدخلات العميل.

> **حالة OAuth2:** نقاط الخادم ومصادقة OAuth ومخططات read/write مضافة؛ اعتماد OAuth client وربطه بتطبيق خارجي خطوة تشغيلية لم تتم.

### Rate Limiting وValidation

- `THROTTLE_ANON` افتراضي 60/min.
- `THROTTLE_USER` افتراضي 300/min.
- `THROTTLE_AUTH` افتراضي 10/min.
- `THROTTLE_SENSITIVE` افتراضي 30/min.
- نقاط login/register/reset/2FA تحقق من scope auth.
- جميع المخرجات والحقول تمر عبر DRF serializers أو validation صريح.
- HTTPS إجباري في Production، Nginx يعيد HTTP إلى HTTPS ويضيف HSTS/security headers.

### SSRF Controls

لا يسمح المستخدم بتزويد عنوان مورد خارجي يتم على أساسه طلب HTTP. Stripe API URL يمر عبر إعداد server-side ويفرض HTTPS. يجب تطبيق domain allow-list تشغيلياً للنطاقات الإنتاجية، مثل:

- `api.stripe.com`
- نطاق مزوّد SMTP المعتمد
- نطاق مزوّد الأقفال المعتمد

رفض localhost، private/link-local IP، IP literals وURL redirects غير مسموح بها؛ مراجعة DNS rebinding وتنفيذ HTTP client محدود مطلوب قبل تكامل مزوّد خارجي مباشر.

## 6. Secure Design قواعد DB

قاعدة المبدأ: لا يكتفى بالتحقق في الواجهة أو الـserializer؛ القيم المالية والحالات تحمى أيضاً بالـmodel constraints ومعاملات قاعدة البيانات.

الموجود حالياً:

- CheckConstraints على أسعار/مخزون/مغسلة/بطارية القفل حسب النطاق.
- UniqueConstraints لبعض المدفوعات والسجلات المرتبطة.
- `select_for_update` وعمل المعاملات الذرية للدفع والمخزون والحجز.
- حماية API read-only للسجلات.

التحسينات المطلوبة:

- Database trigger يمنع UPDATE/DELETE لبيانات AuditLog من عدا وظيفة النظام المصرح بها.
- CheckConstraints لاختصار القيم المالية غير السالبة في الحجوزات والفواتير.
- constraint لقبول انتقالات الحالة في stored procedure أو خدمة؛ Django لا يمنع كل تغيير حالة من DB admin افتراضياً.
- قاعدة فصل صلاحيات DB للـapplication role والـadmin role.

## 7. مصفوفة التحقق والاختبارات

| المتطلب | الاختبار/الفحص | الحالة |
|---------|----------------|--------|
| RBAC وIDOR | cross-user/cross-hotel وrole tests | منفذ |
| كلمة مرور و2FA/JWT | authentication tests | منفذ |
| منع rate limit brute force | account lockout/Scoped throttle tests | lockout منفذ؛ scoped test مطلوب |
| SQL injection | ORM وserializer validation؛ fuzzing اختياري | منفذ بالتصميم |
| منع tampering المالي | payment/restaurant/promo/booking tests | منفذ |
| منع forced checkout | رسوم الطلب + رصيد الفاتورة والمدفوعات المحصلة | منفذ؛ لم أشغّل الاختبارات هنا |
| إلغاء الأقفال عند الخروج | room_access and checkout tests | منفذ |
| عدم تخزين PAN/CVV | payment/card tests | منفذ |
| SSRF/domain allow-list | payment provider tests/config review | جزئي |
| Security logging | audit/alert/monitoring tests | منفذ |
| CI Security | Bandit/pip-audit/npm audit/ZAP/Dependency-Check | منفذ حسب CI secrets |

## 8. معايير قبول المرحلة الثالثة

تعتبر المرحلة مكتملة عندما:

1. بيئة التطوير والتقنيات موثقة ومطابقة للمشروع.
2. OWASP Top 10 مرتبط بضوابط تنفيذ واختبارات ودليل موضع.
3. خطر التلاعب بالدفع والخدمات والأبواب موثق ومطبق قدر الإمكان.
4. الأسرار خارج الكود والـgit والصور وتُدار عبر Environment/Secret Manager.
5. جميع نقاط المصادقة الحساسة بها scoped rate limiting أو قفل مناسب.
6. بوابة الدفع تمنع PAN/CVV وتتحقق من signatures والمبالغ والمرجع.
7. لا يمكن الخروج مع فاتورة مستحقة؛ لا تبقى صلاحيات قفل عند الخروج.
8. كل عمليات حساسة عليها AuditLog وتنبيه ومتابعة.

## 9. الفجوات التشغيلية المتبقية

- إنشاء وتدوير OAuth clients وتحديد redirect URIs ومراجعة صلاحيات scopes مسؤولية تشغيلية قبل منح وصول لأي طرف ثالث.
- Guest MFA اختياري مقترح، كما أن MFA موظف موجود ولا يُفرض لكل نظام external في الإنتاج.
- قاعدة audit immutability trigger غير منفذة.
- SIEM/Prometheus/Grafana/log shipping غير مهيأ في Compose.
- QR/NFC يتطلب تكامل مزوّد hardware فعلي وتوقيع رموز قصير العمر.
- تشفير الحقول الجديدة AES-256-GCM؛ Fernet مستخدم فقط لفك القيم القديمة أثناء التوافق والترحيل.
