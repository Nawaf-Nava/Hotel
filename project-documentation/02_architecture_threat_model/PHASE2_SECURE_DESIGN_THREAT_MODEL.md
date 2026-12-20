# المرحلة الثانية — التصميم الآمن ونمذجة التهديدات

**Secure Design & Threat Modeling — Phase 2**

| البيان | القيمة |
|--------|--------|
| تاريخ التحديث | 2026-12-20 |
| نطاق النموذج | React SPA، Django REST، PostgreSQL، Redis، Celery، Docker، Nginx، الدفع Hosted Checkout، البريد، والأقفال الذكية |
| منهجية التهديدات | STRIDE + Microsoft Threat Modeling methodology |
| سجل التهديدات | `../02_architecture_threat_model/PHASE2_STRIDE_THREAT_REGISTER.csv` |
| نسخ العرض HTML/PDF | `../02_architecture_threat_model/PHASE2_SECURE_DESIGN_THREAT_MODEL.html` / `.pdf` (ليستا تصديراً من Microsoft Threat Modeling Tool) |

## 1. مخطط البنية الكلية — High-Level Architecture

```mermaid
flowchart LR
    Users[نزلاء - موظفون - مديرون - مسؤولون]

    subgraph Presentation[طبقة العرض Presentation]
        Browser[React 19 SPA]
        FrontNginx[Frontend nginx]
    end

    subgraph NetworkEdge[شبكة الحافة DMZ/Edge]
        EdgeNginx[Edge nginx - TLS - Rate Limit]
    end

    subgraph Application[طبقة المنطق Application]
        Gunicorn[Gunicorn - Django REST]
        Auth[Authentication / JWT / 2FA]
        Business[Bookings / Payments / Restaurants / Services / Staff / Locks]
        Celery[Celery Worker / Beat]
    end

    subgraph Data[طبقة الوصول والبيانات]
        DjangoORM[Django ORM]
        PostgreSQL[(PostgreSQL)]
        Redis[(Redis)]
    end

    subgraph External[خدمات خارجية موثوقة جزئياً]
        Stripe[Stripe Hosted Checkout]
        SMTP[مزود البريد]
        LockProvider[مزود الأقفال]
    end

    Users -->|HTTPS 1.2/1.3| EdgeNginx
    EdgeNginx --> FrontNginx
    EdgeNginx -->|/api /auth| Gunicorn
    Browser -->|REST + Bearer JWT| EdgeNginx
    Gunicorn --> Auth
    Gunicorn --> Business
    Gunicorn --> DjangoORM
    DjangoORM --> PostgreSQL
    Gunicorn --> Redis
    Celery --> Redis
    Celery --> DjangoORM
    Business -->|HTTPS / Webhook| Stripe
    Business --> SMTP
    Business --> LockProvider
```

### 1.1 توزيع الطبقات

| الطبقة | المكونات | المسؤولية الأمنية |
|--------|----------|-------------------|
| Presentation | React، Axios، Frontend nginx، صفحات الأدوار | CSP، escaping افتراضي، عدم افتراض نجاح العميل؛ access JWT في الذاكرة وrefresh token في HttpOnly cookie |
| Business Logic | Django views، serializers، services، permissions | التحقق والتفويض والحسابات والآلات المالية والحالات على الخادم |
| Data Access | Django ORM، PostgreSQL، Redis | الاستعلامات المفلترة، transactions، row locks، تشفير الحقول، منع SQL injection |
| Security Services | JWT، 2FA، AuditLog، SecurityAlert، rate limits | المصادقة، غير قابلية الإنكار، الكشف والتنبيه |

### 1.2 Defense in Depth

1. الحافة: TLS، redirect HTTP، HSTS، security headers، nginx rate limiting، حد حجم الطلب.
2. الشبكة: شبكة `edge` و`internal` منفصلة؛ PostgreSQL وRedis ليستا منشورتين خارجياً.
3. التطبيق: JWT، RBAC، عزل الفندق، ملكية الكائن، CSRF/CORS، serializer validation.
4. البيانات: ORM، معاملات ذرية، أقفال الصفوف، حساب الأسعار خادمياً، Fernet للحقول الحساسة.
5. التشغيل والتدقيق: حاويات غير جذرية، read-only filesystem، dropped capabilities، healthchecks وAuditLog.

### 1.3 حدود الفصل الأمني

| الحد | الجانب غير الموثوق | الجانب الموثوق | الضابط |
|------|--------------------|----------------|--------|
| TB-01 | الإنترنت والمتصفح | Edge Nginx | TLS، firewall، limits، HSTS |
| TB-02 | React والخدمة الخارجية | Django API | JWT، RBAC، validation، object ownership |
| TB-03 | Backend وWorkers | PostgreSQL/Redis | Docker internal network، قواعد وصول منفصلة، أسرار بيئة |
| TB-04 | التطبيق | Stripe/SMTP/Lock provider | HTTPS، مفاتيح سرية، توقيع Webhook، Adapter validation |
| TB-05 | موظفون ومديرو فنادق | لوحات الإدارة الحساسة | أقل صلاحية، 2FA، AuditLog |
| TB-06 | CI/CD | بيئة الإنتاج | أسرار محمية، فحص اعتمادات وصور، مراجعة نشر |

## 2. مخطط تدفق البيانات — DFD

```mermaid
flowchart LR
    Guest[نزيل] -->|بيانات دخول - PII - حجز عبر TLS| Edge[Edge nginx - TLS termination]
    Staff[موظف/مدير/أدمن] -->|اعتماديات - حجز - مالي عبر TLS| Edge
    Edge -->|Proxy داخل edge network؛ TLS داخلي غير مضمون تلقائياً| API[Django REST API]

    API -->|مصادقة و2FA| Auth[Authentication]
    Auth -->|كلمة مرور هاش| DB[(PostgreSQL)]
    Auth -->|محاولات وJWT blacklist| Redis[(Redis)]

    API -->|قراءة/كتابة Booking/Payment/Invoice| DB
    API -->|حالة Ghest/Staff/Room/Service| DB
    API -->|قائمة كاش/قفل| Redis

    API -->|مبلغ مرجعي بدون PAN/CVV| Stripe[Stripe Hosted Checkout]
    Stripe -->|Webhook موقّع| Edge
    Edge --> API

    API -->|IP - API/Token| Lock[مزود الأقفال]
    Lock -->|أحداث وصول/عبث/بطارية| API

    API -->|رسائل تحقق/إعادة تعيين| SMTP[مزود البريد]

    API -->|Audit event| Audit[(AuditLog - PostgreSQL)]
    API -->|JSON security logs| Logger[stdout/SIEM]

    Enc[EncryptedField: تشفير Fernet قبل ORM] -. field write .-> DB
    DB -. field read .-> Dec[EncryptedField: فك Fernet بعد ORM read]
    Password[كلمة المرور: تحقق ثم Argon2id hash فقط] -. one-way .-> DB
```

### 2.1 تدفق البيانات الحساسة ونقاط الحماية

| التدفق | البيانات | التشفير/الحماية | التحقق والمصادقة | موضع المعالجة |
|--------|----------|-----------------|------------------|---------------|
| المتصفح → Edge → Django | بيانات الدخول وPII والحجوزات | TLS ينتهي عند Edge؛ حماية النقل بين Edge وBackend تعتمد على إعداد الشبكة الداخلية ولا يُفترض أنها TLS | access JWT في الذاكرة؛ refresh في HttpOnly cookie؛ صلاحيات API وCSRF حسب endpoint | Edge ثم Django |
| Django ↔ PostgreSQL | PII محددة، كلمات مرور، سر 2FA، بيانات مالية وتدقيق | `EncryptedCharField`/`EncryptedTextField` تستخدم Fernet (AES-128-CBC مع HMAC) لحقول مختارة قبل التخزين وبعد القراءة؛ كلمات المرور Argon2id one-way؛ TLS إلى DB غير مفروض افتراضياً | ORM وقيود قاعدة البيانات وصلاحيات التطبيق | Django ORM وPostgreSQL |
| Django ↔ Redis | محاولات دخول، blacklist، كاش وقفل | عزل شبكة Docker؛ تشفير النقل/ACL يتطلب إعداداً تشغيلياً منفصلاً | إعدادات Redis والنطاقات الداخلية | Cache/Celery |
| Django → Stripe | مرجع الدفع والمبلغ والعملة والـ URLs | HTTPS؛ Secret خارج الكود؛ Hosted Checkout | التوقيع، Idempotency، HMAC Webhook، نافذة 300s | مزوّد خارجي |
| Stripe → Django | حالة دفع ومرجع وevent ID | HTTPS وتحقق التوقيع على raw body | `GatewayEvent` لمنع التكرار؛ التحقق من المبلغ والمرجع | Webhook Django |
| Django → SMTP | البريد والتحقق وإعادة تعيين | TLS SMTP؛ المفاتيح خارج الكود | بريد مؤكد وسجل تدقيق | مزوّد بريد خارجي |
| Django → الأقفال | أمر فتح ورمز وصلاحية | رمز مشفر/زمني؛ HTTPS مع المزود الحقيقي | RBAC؛ نطاق الفندق؛ تأكيد الحالة | Room Access Provider |

## 3. مخطط الشبكة الأمني — Security Network Architecture

```mermaid
flowchart TB
    Internet((الإنترنت)) --> Firewall[Firewall / Cloud Load Balancer]
    Firewall -->|TCP 80/443 فقط| Nginx[Edge Nginx / DMZ]

    subgraph EdgeNetwork[edge network]
        Nginx --> Frontend[Frontend nginx]
        Nginx --> Backend[Backend Gunicorn]
    end

    subgraph InternalNetwork[internal network - internal true]
        Backend --> DB[(PostgreSQL 15)]
        Backend --> Redis[(Redis 7)]
        Backend --> Celery[Celery Worker]
        Celery --> Redis
        Celery --> DB
    end

    Backend -->|HTTPS outbound| Stripe
    Backend -->|TLS SMTP| SMTP
    Backend -->|HTTPS/API| Locks

    Internet -->|منع الاتصال المباشر| DB
    Internet -->|منع الاتصال المباشر| Redis
```

> Firewall/Cloud Load Balancer في الرسم حد معماري مقترح لدى مستضيف الإنتاج؛ Docker Compose لا ينشئ جداراً نارياً خارجياً أو WAF. Compose يعزل PostgreSQL وRedis في شبكة داخلية، ويعرض Nginx على 80/443 في إعداد الإنتاج.

### 3.1 قواعد Firewall المقترحة

| المعرّف | المصدر | الوجهة | المنفذ | الإجراء | الغرض |
|---------|--------|--------|--------|--------|-------|
| FW-01 | الإنترنت | Edge Nginx | TCP 80 | قبول مؤقت/Redirect | إعادة توجيه HTTPS فقط |
| FW-02 | الإنترنت | Edge Nginx | TCP 443 | قبول | وصول التطبيق عبر TLS |
| FW-03 | Edge network | Backend | TCP 8000 | قبول محدود | Proxy فقط؛ حجب الواجهة الخارجية |
| FW-04 | Backend/Celery | PostgreSQL | TCP 5432 | قبول | خدمات Docker المصرح بها |
| FW-05 | Backend/Celery | Redis | TCP 6379 | قبول | كاش/رسائل/قفل داخلي |
| FW-06 | أي مصدر غير مصرح | DB/Redis | جميع المنافذ | رفض | منع الشبكة الخارجية |
| FW-07 | Backend | Stripe/SMTP/Locks | TCP 443/587 مع TLS | قبول مخرج | تكاملات خارجية |
| FW-08 | الإنترنت | Admin/DB/Redis | جميع المنافذ | رفض صريح | منع Management exposure |

### 3.2 عزل الشبكات

- قاعدة `db` و`redis` و`celery` على شبكة Docker `internal: true` لا توفر وصولاً خارجياً افتراضياً.
- `backend` يوجد على شبكتين: `internal` للوصول للبيانات و`edge` لخدمات الواجهة.
- `frontend` و`nginx` على `edge`، مع إيقاف المنافذ المباشرة في بيئة الإنتاج.
- تنفيذ firewall خارجي وWAF في بيئة الاستضافة يرفع التحكم خارج حدود Docker ويغطي IP filtering وGeo/rate rules.

## 4. نمذجة STRIDE لكل نظام فرعي

المخاطر التالية هي قابلة للتتبع ومطلوبة مع حقول: النوع، الوصف، التأثير، استراتيجية التخفيف، المكونات والأدلة.

| النظام الفرعي | S — الانتحال | T — التلاعب | R — الإنكار | I — إفشاء المعلومات | D — حجب الخدمة | E — رفع الصلاحيات |
|---------------|--------------|-------------|-------------|---------------------|----------------|-------------------|
| المصادقة والدخول | سرقة حساب أو تقديم اعتماد مزور | تعديل حقل الدور/الكلمة | إنكار تسجيل دخول أو قفل حساب | تسريب JWT/PII/سر 2FA | credential stuffing وحشو طلبات | موظف أو ضيف يتجاوز الدور |
| الحجوزات والفواتير | استخدام حساب نزيل آخر | تغيير سعر/حالة/تاريخ الحجز | إنكار إنشاء أو إلغاء حجز | كشف حجز نزيل آخر | هجوم على مخزون الغرف والسعة | موظف تنفيذي يصل لنطاق فندق آخر |
| المدفوعات/Gateway | تزوير Webhook أو مزوّد | تعديل المبلغ/العملة/المرجع | إنكار استرداد أو دفع | تسريب بيانات بطاقة/توكن/سر | إعادة إرسال أحداث أو طلبات متكررة | استرداد من موظف غير مصرح |
| المطاعم والخدمات | انتحال ضيف أو إنشاء كيان آخر | تغيير السعر/الكمية/حالة الطلب | إنكار طلب أو إلغاء أو تسوية | كشف قوائم أو طلبات نزلاء | إغراق الطلبات أو المخزون | موظف يصل لعمليات مدير |
| الأقفال والغرف | انتحال رمز أو مزوّد قفل | العبث بحالة قفل أو صلاحية رمز | إنكار فتح غرفة أو إلغاء وصول | كشف PIN/رمز mobile key | إغراق مزامنة الأقفال | موظف يصدر رمزاً لفندق/غرفة غير مصرح بها |
| التدقيق والمراقبة | انتحال فاعل داخل السجل | تعديل/حذف سجل أو تنبيه | فقدان دليل الحادث | كشف السجلات والأسرار في stdout | إغراق السجلات أو تعطيلها | ضيف/موظف يصل لـواجهة التدقيق |
| البنية والـ CI/CD | انتحال بيئة نشر أو صوري | تغيير إعدادات/اعتماديات/صور | إنكار نشر أو تغيير إعداد | تسريب أسرار `.env` أو مفاتيح | تعطيل الحاويات أو خط النشر | اختراق CI لرفع صلاحيات الإنتاج |

### 4.1 سجل STRIDE التفصيلي

| النوع | الوصف | التأثير | استراتيجية التخفيف | التحقق المخطط/الدليل |
|-------|-------|---------|---------------------|----------------------|
| Spoofing | انتحال هوية نزيل أو موظف للوصول للحسابات | بيانات شخصية، عمليات مالية، وصول غرفة | MFA للأدوار المميزة، JWT قصير، تدوير refresh وإبطال logout، قفل حساب، Argon2id، تحقق بريد؛ لا توجد مصادقة بيومترية | 2FA وlogin lockout tests |
| Tampering | تعديل أسعار الخدمات أو الفواتير أو الدفع | خسائر مالية، بيانات خاطئة، نزاع قانوني | server-side pricing، read-only fields، serializers، ORM، معاملات ذرية، توقيع Webhook؛ التوقيع لا يغطي كل السجلات ولا توجد checksums شاملة | payment/restaurant/promo code tests |
| Repudiation | إنكار موظف تنفيذ استرداد أو إلغاء أو تغيير وردية | فقدان ثقة وأدلة وتعرض قانوني | AuditLog actor/IP/hotel/target، LoginAuditLog، JSON logs، منع تعديل واجهة التدقيق، SIEM/time sync | audit/alert tests وAPI read-only |
| Information Disclosure | تسريب بيانات بطاقات أو PII أو أسرار أو رمز غرفة | مخالفة PCI/GDPR، غرامات، ضرر سمعة | عدم تخزين PAN/CVV، TLS عند الحافة، Fernet لحقول مختارة (AES-128-CBC مع HMAC)، masking، أقل صلاحية، CSP، أخطاء عامة، مفاتيح خارج المستودع؛ لا يوجد تشفير شامل AES-256 مثبت | stripe/card/IDOR/serializer tests |
| Denial of Service | إغراق الحجز أو المصادقة أو Webhook أو PostgreSQL | توقف الخدمة وخسائر وحجوزات وهمية | Nginx وDRF throttling، lockout، حدود الطلب/الرفع وhealthchecks؛ CAPTCHA وWAF وload balancing ليست مفعّلة ضمن الإعداد الحالي | abuse tests، load test follow-up |
| Elevation of Privilege | موظف استقبال يصل صلاحية مدير/أدمن أو فندق آخر | اختراق شامل وعمليات مالية إدارية | RBAC، least privilege، HasModuleRole، can_manage_hotel، serializer write restrictions، فصل مهام، اختبار cross-hotel | cross-hotel/role tests |

التفاصيل الكاملة لكل سيناريو موجودة في `../02_architecture_threat_model/PHASE2_STRIDE_THREAT_REGISTER.csv`.

## 5. Microsoft Threat Modeling Tool

يتم إنشاء نموذج Microsoft Threat Modeling Tool في بيئة Windows لأن المتنـزه Linux لا يدعم الأداة رسمياً.

### عناصر النموذج الرقمي

- **Processes:** React SPA، Edge Nginx، Django API، Celery، Adapter providers.
- **Datastores:** PostgreSQL، Redis، stdout/SIEM، AuditLog.
- **External Interactors:** Guest، Staff، Manager، Admin، Stripe، SMTP، Lock Provider.
- **Flows:** Browser/API، API/DB، API/Redis، API/Stripe، API/SMTP، API/Lock، API/AuditLogs.
- **Boundaries:** Internet trust، edge network، internal Docker network، third-party boundary، CI/CD boundary.

### إنشاء/تصدير التقرير

1. افتح Microsoft Threat Modeling Tool وحدد template الأمن القياسي.
2. أضف العناصر والاتصالات أعلاه وفق مخططات Mermaid في هذا الملف.
3. احصر التهديدات الـ 6 STRIDE لكل تدفق ونظام فرعي.
4. اربط كل تهديد بخطوة التخفيف وحالة التنفيذ الموجودة في سجل CSV.
5. استخدم **Reports → Export to PDF** واحفظه باسم `PHASE2_MICROSOFT_THREAT_MODEL_REPORT.pdf` في مجلد الوثائق.
6. أرفق التقرير الرقمي المصدر إن توفرت اللاحقة `.tm7` أو `.tb7` مع التقرير المصدّر.

> ملف Microsoft Threat Modeling Tool بصيغة `.tm7`/`.tb7` وتقرير PDF المُصدّر من الأداة غير موجودين في المستودع. ملف CSV والرسوم هنا مدخلات مرجعية لإعادة بناء النموذج، وليسا بديلاً عن ملف الأداة أو تقريرها. إنشاؤهما يتطلب تشغيل الأداة في Windows.

## 6. أنماط التصميم الآمن

| Pattern | الموقع في المشروع | التطبيق الأمني | دليل الاختبار |
|---------|------------------|-----------------|---------------|
| Proxy | `nginx/nginx.conf` وfrontend nginx | proxy وصول موحد، TLS termination، security headers، rate limiting، حماية المنافذ | Compose/nginx config review |
| Factory | `backend/restaurants/services.py` — `OrderFactory` | إنشاء كائنات طلبات مختلفة بقيم status وhotel وguest آمنة موحدة قبل الحفظ | `restaurants/tests.py` |
| Singleton | غير مطبق كـ GoF Singleton | لا يُفرض نمط Singleton على اتصالات قاعدة البيانات؛ Django يدير اتصالات ORM وفق lifecycle وإعداداته. Singleton مخصص قد يشارك اتصالاً أو حالة مستخدم بشكل غير آمن | Django database connection lifecycle |
| Adapter | `backend/payments/gateways.py` و`backend/payments/providers/stripe_gateway.py` | عقد موحد لمزود الدفع؛ HMAC، HTTPS، idempotency، منع PAN/CVV؛ منع تحميل فئة مزود من مدخلات العميل | `payments/test_stripe_gateway.py` و`payments/tests.py` |
| Adapter | `backend/room_access/providers.py` | فصل مزود القفل الفيزيائي عن المنطق التجاري؛ مزوّد افتراضي محلي وآلية تحقق موحدة | `room_access/tests.py` |

### 6.1 سياسات أمن الأنماط

- Proxy لا يثق في headers العميل؛ TLS وForwarded headers تقيّدها إعدادات المشغل.
- Factory لا يقبل `order_type` غير معرف ولا يسمح للعميل بتغذية أسعار أو مالك كائن؛ القيم المالية تعاد من DB.
- Singleton ليس نمطاً مناسباً لإدارة اتصال قاعدة البيانات هنا؛ يترك عمر الاتصال وإدارته لـ Django لتفادي مشاركة اتصال أو حالة بين الطلبات.
- Adapter يتحقق من مزود مسجل server-side، ولا يسمح باختيار مزود/فئة Python عبر API، ويرفض الأخطاء الحساسة ويرجع خطأ عامة.

## 7. حالة التنفيذ مقابل المتبقي

| العنصر | الحالة | الملاحظة |
|--------|--------|----------|
| المخططات المعمارية والDFD والشبكة | منفذ توثيقياً | الرسوم Mermaid قابلة للتصدير كصور أو PDF |
| STRIDE على الأنظمة الفرعية | منفذ توثيقياً | سجل CSV وجدول تفصيلي متاحان |
| Microsoft Threat Modeling Tool | غير مكتمل | توجد إرشادات وسجل CSV ورسوم Mermaid؛ لا يوجد ملف `.tm7`/`.tb7` أو PDF مثبت أنه صادر من الأداة. يتطلب Windows |
| Firewall/DMZ | جزئي تشغيلياً | قواعد Nginx/Docker موجودة؛ firewall خارجي وWAF حسب بيئة الاستضافة |
| مبدأ Proxy | منفذ في nginx | لا يوجد dedicated API gateway/WAF خارج Docker |
| Factory | منفذ | `OrderFactory` |
| Singleton | جزئي؛ معتمد على Django registry/settings | لا حاجة لفئة Singleton مخصصة |
| Adapter | منفذ | الدفع والأقفال مزودان عبر Adapter |

## 8. معايير قبول المرحلة الثانية

1. مخطط البنية الكلي يوضح Presentation وBusiness Logic وData Access ومبدأ Defense in Depth وحدود الثقة.
2. DFD تتبع PII والمال وJWT والأسرار وبيانات الدفع والأقفال، ويحدد التشفير والتحقق والمصادقة.
3. مخطط الشبكة يبين Nginx، الحواف، شبكات edge/internal، قاعدة البيانات وRedis، وقواعد Firewall الوظيفية.
4. STRIDE يغطي المصادقة، الحجوزات، المدفوعات، المطاعم، الأقفال، التدقيق وCI/CD لكل تصنيف تهديد.
5. ملف نموذج Microsoft Threat Modeling Tool وتقرير PDF صادر عنه؛ هذا المتطلب غير متحقق حالياً، وملف CSV/Markdown لا يعوض عنهما.
6. الأنماط Proxy وFactory وSingleton وAdapter موثقة في الكود أو في البنية والمخاطر المتبقية واضحة.

## 9. المراجع المرتبطة

- `../02_architecture_threat_model/SECURITY_ARCHITECTURE.md`
- `../01_requirements/SECURITY_REQUIREMENTS_AR.md`
- `../02_architecture_threat_model/THREAT_MODEL_STRIDE.md`
- `../01_requirements/PHASE1_SECURITY_REQUIREMENTS.md`
- `../02_architecture_threat_model/PHASE2_STRIDE_THREAT_REGISTER.csv`
