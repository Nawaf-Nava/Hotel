# خطة إدارة الترقيعات والإصلاحات الأمنية

**Patch & Vulnerability Management Plan**

## 1. اكتشاف الترقيعات

- `pip-audit`, OWASP Dependency-Check وDependabot/Scheduled CI للفحص الأسبوعي.
- `npm audit` وبناء Frontend في كل pull request وتحديثات أسبوعية.
- Docker base-image scan وrebuild شهرياً على الأقل.
- SAST وZAP في CI، والمراجعة الفورية للاعتماديات المضافة أو تعديلات الـDocker.

## 2. التصنيف والأولوية

| المستوى | SLA | أمثلة |
|---------|-----|-------|
| Critical / Exploitable | تطبيق الوقاية خلال 24 ساعة أو إجراء containment بنفس اليوم | RCE، admin/auth bypass، PAN/CVV exposure، payment tampering |
| High | ≤7 أيام | مخرج حماية ضعيف، privilege escalation قابل للاستغلال، SQL injection حماية غير مؤكدة |
| Medium | ≤30 يوماً | security header، dependency vulnerability بلا exploit واضح، misconfiguration محدود |
| Low | ≤90 يوماً | تحسينات defensive، code quality، exposures غير قابلة للاستغلال |

## 3. دورة الإصلاح

1. فتح ticket بعثاق CVE/CWE وحزمة ومسار كود وتأثير وظيفي.
2. تحديد affected assets وحدود الثقة وأخذ نسخة أو snapshot للمراجعة.
3. ترقية الاعتمادية أو patch بأقل تغيير backward-compatible.
4. تشغيل unit/integration/security tests وBandit/pip-audit/npm audit/ZAP حيث مناسب.
5. نشر في staging أولاً، smoke test، تقييم المراقبة والتراجع.
6. اعتماد موافق صاحب الخدمة وSecurity Lead ثم deployment production تدريجي/rollout.
7. إغلاق ticket فقط بعد تحقق إعادة الفحص ورصد الـalert وrollback readiness.

## 4. اختبار الترقيعات

- Unit tests كاملة؛ تطبيقات database migrations في بيئة staging مماثلة.
- Dependency lock/requirements build no-bypass؛ لا نسخ اعتماديات بدون digest أو اختبار.
- اختبارات critical: login lockout/2FA، RBAC/IDOR، payment refunds، checkout balances، room credential revocation، audit logging.
- فحص Docker: non-root، no-new-privileges، dropped capabilities، healthcheck وimage digest.

## 5. قاعدة Rollback

- الاحتفاظ بالصورة السابقة، migration forward fix/backward-compatible plan، backup مشفر.
- لا حذف سجل تدقيق أو migration تفقد البيانات.
- إذا تسببت الترقية بتعطل، إرجاع image digest السابق وتشغيل health/smoke monitoring؛ لا rollback قاعدة بيانات دون خطة بيانات.

## 6. حوكمة Suppressions

- أي suppression لـDependency-Check يجب أن يذكر CVE وسبب false positive، المالك وتاريخ الانتهاء.
- لا suppression دائمة؛ مراجعة كاملة كل 30 يوماً أو عند صدور exploit جديد.

## 7. ملكية المسؤولية

| الدور | المسؤولية |
|-------|-----------|
| Development Lead | Patch root cause وتصحيح اختبار regression |
| DevOps | Build/release/image digest وdeployment rollback |
| Security | تصنيف CVE، إثبات exploitability، موافقة حوادث |
| DB Owner | migration وbackup/restore وdata integrity |
| Product/Management | قبول قبول/تأجيل risk وcommunication |
