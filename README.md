# نظام إدارة الفنادق الآمن

مشروع لإدارة الفنادق والحجوزات والخدمات والفواتير، مع تركيز على الأمن والتحقق من الصلاحيات. يتكون من خلفية Django REST Framework وواجهة React، وتتوفر له مسارات تشغيل محلية على Linux وتشغيل بالحاويات.

**التقنيات:** Python وDjango، React وVite، MySQL محليًا، Redis، Docker Compose، واختبارات وفحوص أمنية ضمن CI.

## القسم الأول: فهرس الوثائق

| المرحلة | الوثائق |
|---|---|
| إدارة المشروع | [حالة المشروع](project-documentation/00_project_management/PROJECT_STATUS.md)، [سجل التغييرات](project-documentation/00_project_management/CHANGELOG.md) |
| 1 — المتطلبات الأمنية | [متطلبات المرحلة الأولى](project-documentation/01_requirements/PHASE1_SECURITY_REQUIREMENTS.md)، [OWASP](project-documentation/01_requirements/OWASP_COMPLIANCE.md)، [PCI DSS](project-documentation/01_requirements/PCI_DSS_COMPLIANCE.md) |
| 2 — التصميم ونموذج التهديد | [التصميم الآمن](project-documentation/02_architecture_threat_model/PHASE2_SECURE_DESIGN_THREAT_MODEL.md)، [سجل STRIDE](project-documentation/02_architecture_threat_model/PHASE2_STRIDE_THREAT_REGISTER.csv)، [المعمارية](project-documentation/02_architecture_threat_model/SECURITY_ARCHITECTURE.md) |
| 3 — التنفيذ الآمن | [توثيق التنفيذ](project-documentation/03_implementation/PHASE3_SECURE_IMPLEMENTATION.md) |
| 4 — الاختبار والتحقق | [خطة التحقق الأمني](project-documentation/04_testing_verification/PHASE4_SECURITY_VERIFICATION_TESTING.md)، [دليل الاختبارات](project-documentation/04_testing_verification/SECURITY_TESTING.md) |
| 5 — النشر والسحابة | [النشر الآمن](project-documentation/05_deployment_cloud/PHASE5_SECURE_DEPLOYMENT.md)، [خطة السحابة](project-documentation/05_deployment_cloud/PHASE5_CLOUD_DEPLOYMENT.md) |
| 6 — المراقبة والاستجابة | [المراقبة](project-documentation/06_monitoring_incidents_maintenance/PHASE6_MONITORING_INCIDENTS.md)، [الاستجابة للحوادث](project-documentation/06_monitoring_incidents_maintenance/INCIDENT_RESPONSE.md)، [إدارة الترقيعات](project-documentation/06_monitoring_incidents_maintenance/PATCH_MANAGEMENT_PLAN.md) |

للتفاصيل الكاملة عن مجلدات الوثائق، افتح [فهرس التوثيق](project-documentation/README.md).

## القسم الثاني: تسليمات الدكتور الأربعة

1. **التقرير الفني الشامل:** [PDF للتسليم](project-documentation/07_final_submission/FINAL_TECHNICAL_REPORT.pdf) | [نسخة Markdown قابلة للتحرير](project-documentation/07_final_submission/FINAL_TECHNICAL_REPORT.md).
2. **العرض التقديمي:** [PowerPoint قابل للتحرير — 26 شريحة](project-documentation/07_final_submission/FINAL_PROJECT_PRESENTATION_PHASE4_UPDATED.pptx).
3. **الكود المصدري وREADME:** [المستودع على GitHub](https://github.com/Nawaf-Nava/Hotel) | [تنزيل ZIP لفرع development](https://github.com/Nawaf-Nava/Hotel/archive/refs/heads/development.zip). يحتوي المستودع على README وملف `.gitignore` وملفات CI.
4. **الفيديو التوضيحي:** [نص وسيناريو التسجيل](project-documentation/07_final_submission/VIDEO_DEMO_SCRIPT.md). ملف الفيديو المسجل غير موجود بعد، ويحتاج إلى تسجيل وإرفاق.

توضح [صفحة التسليمات](project-documentation/07_final_submission/README.md) حالة الأدلة المطلوبة للمراحل. وجود إعداد أداة أو Workflow لا يثبت نجاح الفحص؛ تقارير SonarQube وDependency-Check وZAP والاختراق وتصدير Microsoft Threat Modeling Tool تحتاج نتائج فعلية مرفقة.

## القسم الثالث: التشغيل

### التشغيل المحلي على Linux

هذا المسار يشغل MySQL وRedis على الجهاز، وDjango وReact محليًا. لا يحتاج إلى تشغيل التطبيق داخل Docker.

#### المتطلبات

- Python 3.12، مع الالتزام بإصدارات الحزم في `backend/requirements.txt`.
- Node.js 20 وnpm.
- MySQL 8 وRedis 7.

#### 1. تشغيل MySQL وRedis

```bash
sudo systemctl enable --now mysql
sudo systemctl enable --now redis-server
```

أنشئ قاعدة البيانات والمستخدم من جلسة MySQL (`sudo mysql`). استبدل `CHANGE_THIS_PASSWORD` بكلمة مرور قوية:

```sql
CREATE DATABASE IF NOT EXISTS hotel_management_system
  CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER IF NOT EXISTS 'hms_user'@'127.0.0.1'
  IDENTIFIED BY 'CHANGE_THIS_PASSWORD';
GRANT ALL PRIVILEGES ON hotel_management_system.*
  TO 'hms_user'@'127.0.0.1';
FLUSH PRIVILEGES;
EXIT;
```

#### 2. إعداد Django

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
cp ../.env.examples .env
```

حرر `backend/.env`، وغيّر على الأقل `SECRET_KEY` و`JWT_SECRET_KEY` و`RDS_PASSWORD` و`FIELD_ENCRYPTION_KEY`. تأكد من أن إعداد قاعدة البيانات يشير إلى MySQL المحلي:

```env
DEBUG=True
DB_ENGINE=django.db.backends.mysql
RDS_DB_NAME=hotel_management_system
RDS_USERNAME=hms_user
RDS_PASSWORD=كلمة_المرور_التي_وضعتها_في_MySQL
RDS_HOST=127.0.0.1
RDS_PORT=3306
REDIS_URL=redis://127.0.0.1:6379/1
CELERY_BROKER_URL=redis://127.0.0.1:6379/0
CELERY_RESULT_BACKEND=redis://127.0.0.1:6379/0
FRONTEND_URL=http://127.0.0.1:5173
VITE_API_BASE_URL=http://127.0.0.1:8000
```

ولّد أسرارًا مستقلة محليًا ولا تضعها في Git:

```bash
python -c "import secrets; print(secrets.token_urlsafe(50))"
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

أكمل إعداد `.env` مع إبقاء `CORS_ALLOWED_ORIGINS` و`CSRF_TRUSTED_ORIGINS` متضمنين `http://127.0.0.1:5173`. ثم شغّل قاعدة البيانات والفحوص وأنشئ حساب المدير:

```bash
python manage.py migrate
python manage.py check
python manage.py createsuperuser
python manage.py runserver 127.0.0.1:8000
```

اترك نافذة Django مفتوحة. واجهة Django Admin على `http://127.0.0.1:8000/admin/`.

#### 3. تشغيل React

في نافذة طرفية ثانية من جذر المشروع:

```bash
cd frontend
npm install
npm run dev -- --host 127.0.0.1
```

افتح `http://127.0.0.1:5173/`. إذا احتاج إعداد الواجهة إلى ملف محلي، أنشئ `frontend/.env` وضع فيه:

```env
VITE_API_BASE_URL=http://127.0.0.1:8000
```

#### خدمات واختبارات اختيارية

عند الحاجة، شغّل Celery Worker وBeat في نافذتين منفصلتين بعد تفعيل بيئة Python في كل نافذة:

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

لتشغيل الفحوص يدويًا:

```bash
cd backend
source .venv/bin/activate
python manage.py check
pytest
```

```bash
cd frontend
npm run lint
npm run build
```

### تشغيل Docker Compose

ملف `.env.examples` مخصص للتشغيل المحلي المباشر. إذا اخترت Compose، انسخه إلى `.env` في جذر المستودع، واضبط قيمًا منفصلة للنشر، خصوصًا `DB_ENGINE=django.db.backends.postgresql` وكلمات مرور ومفاتيح جديدة. لا تستخدم أسرار التطوير ولا ترفع `.env` إلى Git.

```bash
docker compose config
docker compose up --build -d
docker compose ps
```

واجهة Compose على `http://127.0.0.1:5173/`. لمتابعة السجلات أو إيقاف الخدمات:

```bash
docker compose logs -f
docker compose down
```

ملفات Docker/Kubernetes تصف إعدادات النشر، لكنها لا تعني أن المشروع منشور فعليًا على AWS أو Azure أو GCP. راجع [توثيق النشر الآمن](project-documentation/05_deployment_cloud/PHASE5_SECURE_DEPLOYMENT.md) و[خطة السحابة](project-documentation/05_deployment_cloud/PHASE5_CLOUD_DEPLOYMENT.md).
