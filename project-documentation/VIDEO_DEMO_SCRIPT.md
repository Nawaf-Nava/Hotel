# نص/سيناريو فيديو العرض — 10 إلى 15 دقيقة

## 0:00–1:00 مقدمة
- عرض اسم المشروع ودوراته ووحدة البنيوية.
- عرض README والخريطة المكانية للمجلدات.

## 1:00–2:30 تشغيل النظام
- تشغيل Docker Compose أو بيئة development.
- فتح الصفحة الرئيسية والنموذج، والتأكيد أن التطبيق يعمل عبر HTTPS في Production أو HTTP local مع توضيح البيئة.

## 2:30–4:00 المصادقة والـRBAC
- تسجيل دخول guest وحساب staff وadmin في نطاق test accounts.
- عرض اختلاف المينيو والصلاحيات.
- تجربة guest يحاول endpoint staff أو staff يحاول إدارة مدير/أدمن وتوثيق 403/404.

## 4:00–6:00 المراقبة والتدقيق
- فتح Security Center.
- عرض تنبيهات النجاح والفشل، failed login، open/critical alerts وacknowledge.
- فتح Admin monitoring ومقاييس DB/cache/users/bookings/payments/lock events.
- عرض AuditLog ويُوضح actor/IP/action/time/target.

## 6:00–7:30 اختبار الدفع والاحتياطي
- إنشاء booking وpayment في environment sandbox/test فقط.
- محاولة تغيير amount/status/total من request أو UI؛ عرض رفض أو recompute الخادم.
- عرض عدم وجود PAN/CVV في واجهة أو request/response وقراءة saved card masked.

## 7:30–9:00 تجربة قفل الغرفة
- Check-in لbooking test.
- إصدار credential PIN/time-limited.
- Check-out وإلغاء credential وفتح LockEvent/audit trail.

## 9:00–11:00 سيناريو هجوم مبدئي
اختر واحداً أو اثنين ولا تؤثر في production:
- 5 failed logins ثم account lockout وSecurityAlert.
- guest يحاول booking ID لشخص آخر ويرجى 403/404.
- staff يحاول refund/admin/report endpoint ويرجى 403/404.
- عرض Payload من Burp/ZAP على بيئة test مع عدم كشف أسرار.

## 11:00–12:30 CI/SAST/DAST
- عرض GitHub Actions: Bandit/pip-audit/npm audit/Dependency-Check/ZAP/Docker.
- عرض Bandit report و267 tests وملفات الأدلة.
- توضيح أن Sonar/ZAP PDF وبنتج خارجي يحتاج secrets وبيئة مصدقة.

## 12:30–13:30 النشر والمراقبة السحابية
- عرض docker-compose prod وk8s manifests وnetwork policies و.gitlab-ci.yml.
- عرض مخطط AWS/Azure/GCP والحوكمة IAM وKMS/WAF/SIEM.

## 13:30–15:00 الخلاصة والدرس المستفاد
- التحديات والحلول والفجوات والتوصيات.
- عرض ملفات التقرير والعرض والوثائق.
- شرح أن بيانات البطاقة الحقيقية/المفاتيح غير مستخدمة في demo وأن السيناريوهات تملك بيانات اختبار فقط.

## ملاحظات تسجيل آمنة

- لا تعرض passwords أو secrets حقيقية أو JWT tokens.
- استخدم test accounts وبيئة SQLite/postgres معزولة.
- لا تستخدم بيانات بطاقة حقيقية؛ استخدم sandbox/test token فقط.
- لا تتجول في `/admin/` بعرض مفتاح أو user token.
- قطع التسجيل عن .env وprovider dashboards الحساسة.
