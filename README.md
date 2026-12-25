# نظام المقاولات

حزمة نشر جاهزة على Render (خطة مجانية): FastAPI + PostgreSQL، تهيئة تلقائية للقاعدة والمستخدم الأول.

**اقرأ دليل النشر: [README-DEPLOY-AR.md](README-DEPLOY-AR.md)**

ملاحظات سريعة:
- ملفات SQL في `sql/` هي نسخ من ملفاتك الأصلية؛ `sql/backend_setup.sql` معدّل ليعمل أكثر من مرة وللعمل على
  Postgres المستضاف (الفروق موثّقة في أول الملف).
- `migrations/` لملفات الترقية `upgrade_NN.sql` (يُطبّقها `bootstrap` تلقائيًا). `upgrade_01.sql` غير موجود في أي نسخة وصلت.
- `local-tools/` فيه `backup.py` و`upgrade.py` (نسخ معدّلة) + النسخ الأصلية كما وصلت.
