# المرحلة الخامسة: النشر الآمن والحوسبة السحابية

تاريخ المراجعة: 2026-12-20

## الحالة الحالية

المستودع يحتوي صور Docker متعددة المراحل لخلفية Django وواجهة React، Compose لخدمات PostgreSQL وRedis والتطبيق وCelery وNginx، وملفات Kubernetes اختيارية مع namespace مقيد، تشغيل non-root، root filesystem للقراءة فقط، موارد، readiness/liveness probes وسياسات شبكة. لا يوجد نشر سحابي فعلي موثق أو لقطات نجاح من مزود سحابي؛ لذلك لا تعد هذه الملفات دليلاً على وجود بيئة إنتاج.

## مخطط الإنتاج المقترح

```mermaid
flowchart LR
    Internet[Internet] --> WAF[Cloud WAF / DDoS protection]
    WAF --> LB[Load balancer / Ingress TLS 1.2+]
    LB --> FE[React Nginx pods]
    FE --> API[Django Gunicorn pods]
    API --> DB[(Managed MySQL or PostgreSQL over TLS)]
    API --> Redis[(Private Redis with TLS and AUTH)]
    API --> Secrets[Cloud Secret Manager / KMS]
    FE --> Logs[Central logs / monitoring]
    API --> Logs
    DB --> Backup[Encrypted backups in private storage]
```

## ما أُعد في المستودع

- `Dockerfile.backend` و`frontend/Dockerfile.frontend`: بناء متعدد المراحل، صور رسمية، مستخدم غير root في طبقة التشغيل؛ WhiteNoise يجهز ملفات Django الثابتة وقت البناء.
- `docker-compose.yml` و`docker-compose.prod.yml`: شبكة داخلية لخدمات البيانات، منافذ قواعد البيانات غير منشورة في الإنتاج، Nginx أمامي مع TLS، وحاويات مقيدة.
- `.gitlab-ci.yml`: validate، SAST، tests، dependency audit، بناء ودفع صور SHA، فحص Trivy، DAST اختياري بعنوان staging مضبوط، ونشر Kubernetes يدوي محمي إلى `main`.
- `.github/workflows/docker-ci.yml`: بناء صور وفحص المستخدم ثم فحص الثغرات العالية والحرجة.
- `k8s/`: namespace بسياسة Pod Security restricted، deployments، Services، Ingress، NetworkPolicies، ConfigMap، وعينة Secret لا تُطبق من CI.

## إعداد GitLab CI قبل التشغيل

أنشئ متغيرات CI/CD التالية كـprotected وmasked حيث ينطبق:

| المتغير | الاستخدام |
|---|---|
| `KUBE_CONFIG_B64` | kubeconfig مشفر بصيغة Base64 ومحدود بصلاحية namespace `hms` |
| `DAST_TARGET_URL` | عنوان staging HTTPS مصرح لفحص ZAP؛ عند غيابه تتخطى مرحلة DAST |
| متغيرات Registry القياسية | تسجيل الدخول ودفع الصور؛ يفضل GitLab Registry المدمج |

قبل النشر، جهّز `hms-secrets` من Secret Manager/CSI أو إجراء cluster موثوق، وشهادة `hms-tls`، وقواعد بيانات وRedis خاصة مع TLS ومصادقة. لا تطبق `k8s/secret.example.yaml`؛ هو مثال placeholder فقط. راجع host في `k8s/ingress.example.yaml` وselectors في `k8s/network-policies.yaml` ومضيف البيانات في `k8s/configmap.yaml` لبيئتك.

## ضوابط السحابة المطلوبة من مالك الحساب

- IAM: دور نشر مؤقت لمشروع/namespace واحد فقط، بلا صلاحية حساب عامة؛ اعتماد OIDC federation من CI بدلاً من مفاتيح ثابتة إن أمكن.
- الحافة: WAF وقواعد DDoS لدى المزود، موازن حمل عام على 443 فقط، منع الوصول العام إلى DB/Redis، وقيود معدل/حجم الطلب.
- التشفير: TLS للاتصالات الخارجية واتصال التطبيق بقاعدة البيانات وRedis؛ تشفير التخزين والنسخ عبر KMS، مع تدوير ومراجعة الوصول للمفاتيح.
- المراقبة: تجميع سجلات ingress وDjango وDB وWAF مركزياً، تنبيهات على فشل الدخول ورفض الدفع وارتفاع الأخطاء والحمل، واحتفاظ متوافق مع سياسة الخصوصية.
- الاستمرارية: نسخ احتياطية مشفرة خارج نطاق العطل، اختبار استعادة، وقياس RPO/RTO قبل الإنتاج.

هذه النقاط لا يمكن تفعيلها أو إثباتها من ملفات المصدر وحدها؛ تتطلب حساب AWS/Azure/GCP أو منصة Kubernetes وإعدادات IAM/WAF/KMS/Monitoring. لقطات Pipeline يجب التقاطها بعد تشغيل CI في GitLab باستخدام أسرار وبيئة فعلية.
