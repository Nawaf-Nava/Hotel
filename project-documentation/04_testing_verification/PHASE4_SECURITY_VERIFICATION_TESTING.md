# المرحلة الرابعة — الاختبار والتحقق الأمني

**Security Verification & Testing — Phase 4**

| البيان | القيمة |
|--------|--------|
| تاريخ التحديث | 2026-12-20 |
| بيئة الاختبار المحلية | Linux / Docker / Python venv / SQLite أو PostgreSQL CI |
| منهجية SAST | SonarQube/SonarCloud + Bandit + Flake8 + OWASP Dependency-Check + pip-audit |
| منهجية DAST | OWASP ZAP Baseline/Full؛ Burp Suite للخطوات اليدوية |
| منهجية الاختراق | سيناريوهات موجهة ضد بيئة تشغيل معزولة؛ لا اختبار ضد أنظمة ثالثة |

## 1. التحليل الثابت — SAST

### 1.1 الأدوات المسجلة في المشروع

| الأداة | موقع الإعداد | النطاق |
|--------|--------------|--------|
| SonarQube/SonarCloud | `.github/workflows/security-scan.yml` | Backend وFrontend، مع project key `secure-hotel-management` |
| OWASP Dependency-Check | `.github/workflows/security-scan.yml` | اعتمادات Backend، CVSS ≥ 7 يفشل المرحلة |
| pip-audit | `.github/workflows/backend-ci.yml` | `backend/requirements.txt`، blocking strict |
| Bandit | `.github/workflows/backend-ci.yml` | Python؛ severity medium/high؛ `-ll -ii` |
| Flake8 | `.github/workflows/backend-ci.yml` | syntax + undefined names |
| npm audit | `.github/workflows/frontend-ci.yml` | الاعتمادات الإنتاجية للواجهة |

SonarQube لا ينتج تقريراً موثوقاً نهائياً إلا عند توفير `SONAR_TOKEN` و`SONAR_HOST_URL` في GitHub Secrets. في بيئة العرض يجب إرفاق رابط أو PDF Sonar الناتج فعلياً من المنصة.

### 1.2 كيفية تنفيذ SonarQube

```bash
# GitHub Actions تلقائياً عند توفر الأسرار
SONAR_TOKEN=<secret> SONAR_HOST_URL=<https://sonarqube-host>
```

ثم يشغّل workflow فحص المصادر:

- Backend: `backend`
- Frontend: `frontend/src`
- الاستثناءات: migrations وnode_modules وdist

### 1.3 كيفية Dependency-Check

```bash
cd backend
dependency-check --enableExperimental --failOnCVSS 7 \
  --suppression ../.dependency-check-suppressions.xml \
  --scan . --format SARIF --out ../reports
```

النتائج تُرفع إلى GitHub Code Scanning بصيغة SARIF عند تشغيل CI.

### 1.4 طريقة تصنيف واستخراج الثغرات

| الأولوية | الإجراء |
|----------|---------|
| Critical | إيقاف التسليم، إصلاح جذري، إعادة فحص، إثبات regression test |
| High | إصلاح قبل النشر؛ تعويض مؤقت موثق إذا تعذر الإصلاح المباشر |
| Medium | جدولة إصلاح حسب SLA وإضافة اختبار/ضابط لمنع التكرار |
| Low | تنظيف وتحسين ومتابعة دورية |

### 1.5 حالات الثغرات الحرجة المقترحة

لا يمكن اعتبار غياب تقرير Sonar أو OWASP Dependency-Check دليل نظافة. التقرير النهائي يجب أن يعرض نتيجة تشغيل حقيقية، يشمل CVSS والملف والخط والـCVE أو SQL query، ويعلّم أي Finding مقبولاً بأنه false positive بمبرر موثق.

### 1.6 نتائج فحص محلي مؤكدة

تم تشغيل الأدوات المحلية التالية بتاريخ 2026-12-20:

| الفحص | النتيجة | دليل الملف |
|-------|---------|------------|
| Django system check | 0 مشاكل | تنفيذ `manage.py check` على SQLite بيئة الاختبار |
| Backend pytest | 267 اختباراً ناجحاً | التنفيذ الكامل دون migrations واختبارات cache |
| Bandit قبل الإصلاح | نتيجة MEDIUM واحدة في Stripe `urlopen` | التقرير الأصلي أظهر B310 بسبب عدم تعليق scheme verification |
| Bandit بعد الإصلاح | 0 findings | `reports/phase4-bandit.json` |
| pip-audit | تعذر الإكمال بسبب timeout على PyPI | يتطلب تشغيل CI أو شبكة مستقرة للـCVE database |

الإجراء التصحيحي لـB310: تقييد Stripe API base إلى HTTPS في `_require_secret_key()` وإضافة تعليمة nosec موثقة للـexternal HTTPS request. لا يُقبل HTTP أو custom scheme.

## 2. التحليل الديناميكي — DAST

### 2.1 OWASP ZAP

Workflow `.github/workflows/security-scan.yml` يشغل ZAP Baseline بعد تشغيل Gunicorn على `/health/`. النطاق الحالي مختبر وليست DAST مصادق عليه بالكامل لأنه لا يجتاز صفحات المصادقة أو الواجهات الحساسة.

تشغيل محلي مرشح:

```bash
cd backend
DEBUG=True DB_ENGINE=django.db.backends.sqlite3 RDS_DB_NAME=/tmp/hms_zap.sqlite3 \
  .venv/bin/python manage.py migrate --noinput

DEBUG=True DB_ENGINE=django.db.backends.sqlite3 RDS_DB_NAME=/tmp/hms_zap.sqlite3 \
  .venv/bin/python -m gunicorn hotel_management.wsgi:application --bind 127.0.0.1:8000

# ZAP Docker
# docker run --rm -t ghcr.io/zaproxy/zaproxy:stable zap-baseline.py \
#   -t http://host.docker.internal:8000/health/ -r zap-phase4-report.html -I
```

مطلوب بعد ذلك تسجيل الدخول بحسابات test segregated وتشغيل ZAP Spider/Ajax spider أو authenticated scan على:

- `/auth/login/` و`/auth/profile/` و`/auth/2fa/`
- `/api/bookings/` و`/api/payments/` و`/api/reports/`
- `/api/restaurants/` و`/api/guest-services/` و`/api/staff/`
- `/api/room-access/` و`/api/audit-logs/` و`/api/security-alerts/`

### 2.2 سيناريو SQL Injection

| السيناريو | طريقة الاختبار الآمنة | النتيجة المتوقعة |
|----------|------------------------|------------------|
| حقن في البحث/filter وحقل تسجيل الدخول | إدخال `'%20OR%20'1'='1` وعبارات UNION/Stacked query بعناوين test، دون كتابة destructive SQL | رفض/validation أو عدم تأثير؛ لا نتائج حساسة؛ لا stack trace |
| الوصول لحساب نزيل آخر | تغيير `/api/bookings/<id>/` وpayment/invoice/service ID بتوكن نزيل آخر | 403/404، ليس كشف أو تعديل |
| حقن عبر JSON | حقن نص في price/notes/phone/search | المعالجة كسلسلة؛ لا SQL، لا تعديل مالياً |

الدليل الموجود: Django ORM parameterization، DRF serializers، tenant querysets واختبارات cross-user/cross-hotel.

### 2.3 سيناريو XSS

| السيناريو | الطريقة | النتيجة المتوقعة |
|----------|---------|-----------------|
| Reflected XSS | نص `<script>alert(document.domain)</script>` في query/search/error | React escaping أو عدم إرجاع النص الخام؛ CSP يرفض Script غير المسموح |
| Stored XSS | payload في notes/description/special requests/profile | التخزين كنص؛ عدم التنفيذ؛ CSP وReact escapes |
| DOM XSS | حقن fragment/query بعد مراجعة `dangerouslySetInnerHTML` وrouter params | لا sink غير آمن؛ React render كقيمة نصية |

### 2.4 سيناريو CSRF

طلب موقع خارجي ينفذ POST/PATCH/DELETE إلى API:

- Django CSRF middleware لنماذج الجلسة؛ JWT Bearer لا يستخدم كرابط cookie.
- لا يجب إعطاء endpoint تعديل حساسة اعتماداً على CORS فقط.
- التحقق أن الأصل غير المسموح مرفوض وأن token CSRF/session موجود لمسارات المتصفح.

### 2.5 Broken Access Control / IDOR

حسابات الاختبار المطلوبة:

1. Guest A
2. Guest B
3. Staff hotel A
4. Manager hotel A
5. Manager hotel B
6. Admin

سيناريوهات إجبارية:

- Staff يدعو booking/payment/refund/report endpoint لمدير/أدمن.
- Guest يستبدل booking ID أو invoice ID بحجز Guest B.
- Manager hotel A يصل hotel_id لفندق B.
- User مستوى منخفض ينفذ POS mark paid أو staff master data.

الضوابط المتاحة: `HasModuleRole`, `accessible_hotels`, `can_manage_hotel`, object-level ownership واختبارات modules.

### 2.6 Authentication Bypass وToken Manipulation

اختبارات:

- الوصول لـendpoints المحمية بلا JWT.
- تعديل signature/payload أو تغيير role داخل JWT.
- استخدام access منتهي أو refresh مستهلك أو مكرر.
- logout ثم refresh المكرر يجب رفضه.
- محاولة 2FA temp_token بعد انتهاءه أو تجاوز عدد المحاولات.

المتوقع: رفض، blacklist، صلاحية قصيرة، generic errors، وتسجيل LoginAuditLog/SecurityAlert عند الإغلاق.

### 2.7 Burp Suite — خطوات manual penetration

1. Proxy HTTP/HTTPS، ثم تعطيل TLS interception في بيئة غير معتمدة.
2. تسجيل Browser login وعمليات booking/payment.
3. إرسال requests إلى Repeater وتغيير role/hotel/booking/payment IDs.
4. فحص responses وheaders وcookies وerror bodies.
5. تسجيل proof-of-concept كصورة وHTTP raw request/response؛ لا تخزين سر حقيقي أو PAN/CVV.

## 3. اختبارات الاختراق

### 3.1 Brute Force على تسجيل الدخول

التحقق من:

- قفل الحساب بعد خمسة محاولات غير ناجحة.
- قفل لمدة 15 دقيقة.
- generic response للـuser الموجود وغير الموجود قدر الإمكان.
- عدم تجاوز Lock بواسطة username أو IP أو case variation.
- ثغرة CAPTCHA غير مطبقة؛ يوصى بـCaptcha/WAF عند الإنتاج.

دليل الكود: `LoginAttemptTracker`, LoginAPIView, account lockout tests.

### 3.2 Privilege Escalation

حساب staff عادي يحاول:

- إنشاء مستخدم مدير أو تغيير role.
- تنفيذ `/api/payments/.../refund/`.
- الوصول `/api/audit-logs/` أو `/api/monitoring/overview/`.
- إدارة staff master data أو Hotel B.

المتوقع: 403 أو 404 حسب طبقة الحماية؛ لا response تكشف وجود المورد.

### 3.3 Session Hijacking

- سرقة/نسخ access refresh اختباري من storage لا يمثل مستخدم آخر.
- محاولة reuse refresh بعد logout.
- تعديل refresh token أو access signature.
- انتهاء access بعد 15 دقيقة.

المتوقع: access قصير وrefresh rotation/blacklist؛ لا elevated role ضمن JWT المعدل.

### 3.4 Payment Manipulation

- إرسال `amount`, `total`, `status`, `payment_status` من العميل بقيم مزيفة.
- حذف InvoiceItem أو إجراء خصم أو refund خارج سياسات الواجهة.
- استخدام payment reference أو checkout session لمبالغ مختلفة.

المتوقع: ignored read-only أو server recomputation، رفض المبلغ الزائد، منع تعديل المدفوعات إلا للأدمن، وحظر checkout للخدمات المستحقة.

## 4. قائمة التنفيذ التسليمية

| التسليم | الحالة الحالية | المطلوب للإغلاق |
|---------|----------------|-----------------|
| تقرير SonarQube كامل | غير مولد حالياً في البيئة المحلية | تشغيل Sonar secrets، تصدير PDF/dashboard report |
| OWASP Dependency-Check تقرير | workflow موجود | تشغيل CI وتوفير SARIF/HTML/PDF |
| ZAP PDF | workflow baseline موجود | تشغيل authenticated DAST وتصدير تقرير PDF |
| Burp manual test video | لم ينفذ | تصوير 3 ثغرات محتملة أو 3 سيناريوهات تحقق يدوياً |
| وثيقة حماية الثغرات | متوفرة في هذه الوثيقة والوثائق السابقة | ربط كل Finding بإجراء تصحيحي ودليل إعادة اختبار |
| Penetration report | جزئي عبر اختبارات تلقائية | تشغيل سيناريوهات brute force/escalation/session/payment وتوثيق طلبات/ردود |

## 5. إثبات إصلاح Critical Findings

لكل Finding حرج:

1. سجل ID وCVE/CWE وأثره ومستوى الثقة.
2. وثق الملف والحالة قبل الإصلاح.
3. نفذ patch بأقل أثر ممكن.
4. أضف regression test أو قيّد CI.
5. أعد Fuzz/DAST/SAST وقيّد النتيجة.
6. ضع قبل/بعد وصورة أو رابط تقرير محدث.

## 6. سجل نتائج المرحلة الرابعة

يجب عدم وصف المشروع بأنه امن بالكامل حتى يتم تنفيذ اختبارات تشغيل حقيقية. السجل الحالي يثبت:

- اختبارات backend موجودة ومحمية للـRBAC وIDOR وfinancial integrity وlock lifecycle وauth lockout.
- CI يحتوي Bandit، pip-audit، Dependency-Check، ZAP baseline وSonar optional.
- ZAP baseline لا يفحص صفحات مصادقة أو API متعمقة حالياً.
- لا توجد شهادة اختبار خارجي/Burp video/Sonar PDF في المستودع حتى تشغيل الأدوات المطلوبة في بيئة مؤهلة.

## 7. معايير القبول

تُعتمد المرحلة الرابعة عند توفر:

1. تقرير SAST حقيقي يتضمن Sonar أو بديل معتمد وقائمة findings ودليل critical closures.
2. OWASP ZAP PDF يشمل target ونطاق scan ونتائج وتجارب مصادقة أو إثبات القيد.
3. فيديو واحد على الأقل لاختبارات Burp أو واجهة manual يثبت 3 سيناريوهات حماية أو اختبارها.
4. تقرير اختراق مفصل لـbrute force وprivilege escalation وsession hijacking وpayment manipulation.
5. حالة each finding: fixed، false positive بمبرر، accepted risk بموافقة صاحب المنتج، أو open مع تاريخ SLA.
6. إعادة اختبار جميع الثغرات الحرجة وإظهار أن exploit لم يعد قابلاً.
