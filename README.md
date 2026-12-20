# Secure Hotel Management System

نظام إدارة فندقي متكامل مع التركيز على الأمن، مبني كبنية **Modular Monolith** باستخدام Django REST Framework وReact.

## التقنية
- **Backend:** Python, Django 5.2, Django REST Framework, SimpleJWT.
- **Frontend:** React 19, Vite 7, Material UI.
- **Data & jobs:** MySQL, Redis, Celery, Celery Beat.
- **Security:** RBAC وعزل الفنادق، Argon2، JWT rotation/blacklist، 2FA، تشفير الحقول الحساسة، Audit Logs، throttling.
- **Deployment:** تشغيل تطويري مباشر على Linux دون Docker، إضافة إلى Docker Compose لبيئة النشر والإنتاج.

## بنية المشروع
- backend/: تطبيق Django والوحدات الوظيفية والاختبارات.
- frontend/: واجهة React.
- [فهرس التوثيق](project-documentation/README.md): متطلبات الأمن، التصميم، STRIDE، الاختبارات، النشر والاستجابة للحوادث.
- .github/workflows/: CI وفحوصات الجودة والأمن.
- ملفات Docker Compose وDockerfiles: بيئة الحاويات.

## التشغيل المحلي المباشر على Linux (دون تشغيل التطبيق داخل Docker)

هذا هو مسار التطوير والعرض المحلي. شغّل MySQL وRedis كخدمتين مثبتتين على النظام، ثم شغّل Django وVite كعمليتين محليتين.

### 1. المتطلبات
- Python 3.12 أو إصدار متوافق مع متطلبات المشروع.
- Node.js 20 وnpm.
- MySQL 8 أو أحدث.
- Redis 7 أو أحدث.

### 2. تشغيل MySQL وRedis
تأكد من أن الخدمتين تعملان محلياً، وأن قاعدة البيانات والمستخدم موجودان. مثال على Ubuntu/Linux Mint بعد تثبيت الحزم:

```bash
sudo systemctl enable --now mysql
sudo systemctl enable --now redis-server
```

أنشئ قاعدة بيانات ومستخدماً مخصصين للمشروع في MySQL، واسمح للمستخدم بالاتصال من `127.0.0.1`.

### 3. إعداد Backend

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

أنشئ backend/.env اعتماداً على .env.examples الموجود في جذر المستودع، ثم اضبط القيم التالية على الأقل:

```env
DEBUG=True
SECRET_KEY=ضع_قيمة_عشوائية_محلية_طويلة
ALLOWED_HOSTS=localhost,127.0.0.1
DB_ENGINE=django.db.backends.mysql
RDS_DB_NAME=hotel_management_system
RDS_USERNAME=hms_user
RDS_PASSWORD=كلمة_مرور_قاعدة_البيانات
RDS_HOST=127.0.0.1
RDS_PORT=3306
REDIS_URL=redis://127.0.0.1:6379/1
CELERY_BROKER_URL=redis://127.0.0.1:6379/0
CELERY_RESULT_BACKEND=redis://127.0.0.1:6379/0
CORS_ALLOWED_ORIGINS=http://localhost:5173
CSRF_TRUSTED_ORIGINS=http://localhost:5173
FRONTEND_URL=http://localhost:5173
FIELD_ENCRYPTION_KEY=ضع_مفتاحاً_عشوائياً_بطول_32_بايت_بصيغة_Base64_URL
```

ولّد القيم السرية محلياً ولا تضعها في Git:

```bash
python -c "import secrets; print(secrets.token_urlsafe(50))"
python -c "import base64,secrets; print(base64.urlsafe_b64encode(secrets.token_bytes(32)).decode())"
```

ثم نفّذ:

```bash
python manage.py migrate
python manage.py check
python manage.py createsuperuser
python manage.py runserver 127.0.0.1:8000
```

يتوفر OAuth 2.0 على `/o/` (Authorization Code مع PKCE وClient Credentials). أنشئ OAuth Application من Django Admin قبل ربط عميل خارجي؛ لا تستخدم redirect URI عام أو wildcard.

توثيق إعداد الإنتاج وCI وKubernetes ومتطلبات السحابة موجود في [PHASE5_SECURE_DEPLOYMENT.md](project-documentation/05_deployment_cloud/PHASE5_SECURE_DEPLOYMENT.md). وجود قوالب النشر لا يعني أن المشروع منشور على AWS أو Azure أو GCP.

اترك نافذة Backend مفتوحة.

### 4. إعداد وتشغيل Frontend
في نافذة طرفية ثانية:

```bash
cd frontend
npm install
```

أنشئ frontend/.env:

```env
VITE_API_BASE_URL=http://127.0.0.1:8000
```

ثم:

```bash
npm run dev -- --host 127.0.0.1
```

افتح الواجهة على http://127.0.0.1:5173.

### 5. تشغيل مهام Celery عند الحاجة
في نافذتين إضافيتين، وبعد التأكد من إعداد Redis:

```bash
cd backend
source .venv/bin/activate
celery -A hotel_management worker -l info
```

```bash
cd backend
source .venv/bin/activate
celery -A hotel_management beat -l info
```

### 6. الاختبارات

```bash
cd backend
source .venv/bin/activate
python manage.py check
pytest
```

للواجهة:

```bash
cd frontend
npm run lint
npm run build
```

> SQLite وذاكرة LocMem متاحان لبعض تجارب التطوير فقط عند ضبط إعداداتهما صراحةً. يستخدم التشغيل المحلي MySQL وRedis المثبتين على الجهاز.

## Docker Compose وبيئة الإنتاج

Docker لم يُحذف؛ متطلبات المشروع تطلب تجهيز بيئة إنتاج باستخدام Docker. احتفظ بملفات الحاويات وشغّلها للتحقق من إعداد النشر بعد ضبط ملف الجذر .env اعتماداً على .env.examples.

```bash
docker compose config
docker compose up --build -d
docker compose ps
docker compose logs -f
```

للإعدادات الإنتاجية راجع:
- project-documentation/05_deployment_cloud/DEPLOYMENT_SECURITY.md
- project-documentation/05_deployment_cloud/PHASE5_CLOUD_DEPLOYMENT.md

لا تستخدم إعدادات التطوير أو كلمات مرور تجريبية في الإنتاج، ولا ترفع ملفات .env أو المفاتيح السرية إلى المستودع.

## التوثيق

### القسم الأول: فهرس الوثائق

افتح [فهرس وثائق المشروع ومراحله](project-documentation/README.md) لمراجعة وثائق المتطلبات والتصميم والتنفيذ والاختبار والنشر والمراقبة. وتجد [فهرس مجلد التسليم النهائي](project-documentation/07_final_submission/README.md) ضمن وثائق المشروع.

ابدأ من project-documentation/07_final_submission/FINAL_TECHNICAL_REPORT.md، ثم راجع مستندات المراحل الست ومتطلبات الأمن والاختبار والنشر والاستجابة للحوادث. لا تُعدّ أي أداة أمنية ناجحة لمجرد وجود Workflow لها؛ اعتمد على سجل تشغيل فعلي وتقرير ناتج.

حالة الاختبارات والقيود الحالية موثقة في project-documentation/00_project_management/PROJECT_STATUS.md وproject-documentation/04_testing_verification/PHASE4_SECURITY_VERIFICATION_TESTING.md. يجب تحديث الأرقام والنتائج بعد كل تشغيل فعلي وعدم نقل نتائج قديمة على أنها نتائج حديثة.

### القسم الثاني: تسليمات الدكتور الأربعة

يمكن فتح الملفات من المستودع وتنزيلها من GitHub:

1. **التقرير الفني الشامل:** [PDF للتسليم](project-documentation/07_final_submission/FINAL_TECHNICAL_REPORT.pdf) | [نسخة قابلة للتحرير](project-documentation/07_final_submission/FINAL_TECHNICAL_REPORT.md).
2. **العرض التقديمي:** [PowerPoint قابل للتحرير — 26 شريحة](project-documentation/07_final_submission/FINAL_PROJECT_PRESENTATION_PHASE4_UPDATED.pptx).
3. **الكود المصدري وREADME:** [فتح المستودع على GitHub](https://github.com/Nawaf-Nava/Hotel) | [تنزيل نسخة ZIP من فرع development](https://github.com/Nawaf-Nava/Hotel/archive/refs/heads/development.zip). يتضمن المستودع README وملف `.gitignore` وملفات CI.
4. **الفيديو التوضيحي:** [نص وسيناريو التسجيل](project-documentation/07_final_submission/VIDEO_DEMO_SCRIPT.md). ملف الفيديو المسجل غير موجود بعد.

الوثائق والأدلة المساندة، بما فيها حالة تقارير SAST وZAP والاختراق وتصدير Threat Modeling Tool، موضحة في [صفحة تسليمات الدكتور](project-documentation/07_final_submission/README.md).

> تظهر الملفات المنقولة على GitHub بعد رفع التغييرات إلى المستودع؛ روابط الكود وملف ZIP تعمل على نسخة فرع `development` المنشورة حاليًا.
