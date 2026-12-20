# فهرس وثائق مشروع نظام إدارة الفنادق الآمن

رتبت الوثائق بحسب نوعها ومرحلة المشروع. ابدأ بالتقرير الفني النهائي، ثم افتح مجلد المرحلة التي تريد مراجعتها. لم تُحذف أي وثيقة؛ نُقلت الملفات إلى مجلدات واضحة فقط.

## مسار المراجعة المقترح

1. [التقرير الفني النهائي](07_final_submission/FINAL_TECHNICAL_REPORT.md) — ملخص المشروع وربط المتطلبات بالتصميم والتنفيذ والاختبار والنشر والمراقبة.
2. [متطلبات الأمن](01_requirements/PHASE1_SECURITY_REQUIREMENTS.md) — الأصول وCIA وأصحاب المصلحة والمتطلبات.
3. [التصميم ونموذج التهديد](02_architecture_threat_model/PHASE2_SECURE_DESIGN_THREAT_MODEL.md) — المعمارية وDFD والشبكة وSTRIDE.
4. [التنفيذ الآمن](03_implementation/PHASE3_SECURE_IMPLEMENTATION.md).
5. [الاختبار والتحقق](04_testing_verification/PHASE4_SECURITY_VERIFICATION_TESTING.md).
6. [النشر والسحابة](05_deployment_cloud/PHASE5_SECURE_DEPLOYMENT.md).
7. [المراقبة والاستجابة والترقيعات](06_monitoring_incidents_maintenance/PHASE6_MONITORING_INCIDENTS.md).
8. [العرض التقديمي PowerPoint القابل للتحرير](07_final_submission/FINAL_PROJECT_PRESENTATION.pptx)، و[نسخة PDF للعرض](07_final_submission/FINAL_PRESENTATION.pdf)، و[نص الفيديو](07_final_submission/VIDEO_DEMO_SCRIPT.md).

## محتويات المجلدات

| المجلد | المحتوى |
|---|---|
| `00_project_management` | حالة المشروع، خطة التنفيذ، سجل التغييرات وتقارير العمل |
| `01_requirements` | متطلبات الأمن، CIA، الامتثال وOWASP وPCI DSS |
| `02_architecture_threat_model` | تصميم المرحلة الثانية، STRIDE، سجل التهديدات والمعمارية |
| `03_implementation` | توثيق البرمجة والتنفيذ الآمن |
| `04_testing_verification` | خطة ونتائج التحقق والاختبارات الأمنية |
| `05_deployment_cloud` | Docker وKubernetes والنشر السحابي وضوابط الإنتاج |
| `06_monitoring_incidents_maintenance` | المراقبة، الاستجابة للحوادث وخطة الترقيعات |
| `07_final_submission` | التقرير النهائي، العرض ومواد العرض التوضيحي |

## تنبيه حول الأدلة

وجود وثيقة أو إعداد أداة لا يثبت تشغيلها. راجع حالة التنفيذ والقيود في `00_project_management/PROJECT_STATUS.md`، وتحقق من تواريخ ونتائج الفحوصات قبل التسليم. تصدير Microsoft Threat Modeling Tool، ونتائج SonarQube/ZAP الفعلية، ولقطات تشغيل ELK/CI، والفيديو النهائي يجب إرفاقها بعد تنفيذها في البيئة المعتمدة.

