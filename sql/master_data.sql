-- ترقية idempotent للبيانات الأساسية (تُنفَّذ في كل تشغيل من bootstrap.py).
-- آمنة التكرار: ADD COLUMN IF NOT EXISTS + GRANT قابل للتكرار.
-- ملاحظة: لم تُوضع في migrations/ لأن ترقيم upgrade_NN محجوز لسلسلة upgrade_01 المفقودة،
-- والمطلوب هنا أن تصل لكل قاعدة (جديدة أو قائمة) بغض النظر عن جدول schema_version.
BEGIN;

-- عملاء وموردون: بيانات الاتصال
ALTER TABLE party
  ADD COLUMN IF NOT EXISTS phone   text,
  ADD COLUMN IF NOT EXISTS email   text,
  ADD COLUMN IF NOT EXISTS address text;

-- مشروعات: موقع العمل
ALTER TABLE project ADD COLUMN IF NOT EXISTS site_location text;

-- أصناف: المجموعة
ALTER TABLE item ADD COLUMN IF NOT EXISTS category text;

CREATE INDEX IF NOT EXISTS party_kind_name_idx ON party(kind, name);
CREATE INDEX IF NOT EXISTS item_category_idx ON item(category);

-- التطبيق يضيف ويعدل البيانات الأساسية (الصلاحيات محفوظة بمشغلات القاعدة نفسها:
-- اعتماد العقد ونسبة التشوينات لا تتغير من هنا)
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'erp_api') THEN
    EXECUTE 'GRANT INSERT, UPDATE ON party, project, item, warehouse TO erp_api';
  END IF;
END $$;


-- صلاحيات المدير على المستندات: كانت role_permission لا تحتوي أي صفوف لدور admin،
-- فكان المدير يرى شاشة مستندات فارغة ولا يستطيع إنشاء أي مستند.
-- الاعتماد يبقى مقيّدًا بمشغّل guard_perm (لا يعتمد المنشئ مستنده).
INSERT INTO role_permission(role, doc_type, action)
SELECT 'admin', d, a
FROM unnest(string_to_array(
       'IPC FINAL_IPC VARIATION PRICE_DIFF TASHWIN TASHWIN_REC SUP_INV JV RECEIPT PAYMENT '
       'PR PO GRN ISSUE MFG_CONVERT MFG_RECEIPT CONTRACT',' ')) AS d,
     unnest(ARRAY['create','approve','post']) AS a
ON CONFLICT DO NOTHING;

COMMIT;
