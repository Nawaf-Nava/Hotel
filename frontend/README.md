# واجهة نظام إدارة الفنادق الآمن

واجهة React 19 مبنية باستخدام Vite 7 وMaterial UI، وتتصل بخادم Django REST API.

## التشغيل المحلي دون Docker

تأكد أولاً من تشغيل Backend محلياً على http://127.0.0.1:8000.

```bash
npm install
```

أنشئ ملف .env في هذا المجلد:

```env
VITE_API_BASE_URL=http://127.0.0.1:8000
```

ثم شغّل خادم التطوير:

```bash
npm run dev -- --host 127.0.0.1
```

افتح http://127.0.0.1:5173.

## التحقق والبناء

```bash
npm run lint
npm run build
npm run preview
```

## ملاحظات
- لا تضع مفاتيح سرية أو بيانات اعتماد Backend في متغيرات VITE_*؛ هذه القيم تصل إلى المتصفح.
- إعدادات Docker وإنتاج nginx موجودة في Dockerfile.frontend وملفات Compose في جذر المستودع.
- عنوان API المحلي يجب أن يطابق إعدادات CORS وCSRF في Backend.
