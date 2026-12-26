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

-- ============================================================
-- استقطاعات المستخلصات (IPC): أنواع قابلة للتعريف من الشاشة
-- ============================================================
BEGIN;

INSERT INTO account(code, name, parent_code) VALUES
  ('215',  'استقطاعات مستخلصات لدى العملاء', '21'),
  ('21501','خصم وإضافة', '215'),
  ('21502','تأمين محجوز', '215'),
  ('21503','تأمين جدية أعمال', '215'),
  ('21504','تأمينات اجتماعية', '215'),
  ('21505','اتحاد مقاولي التشييد والبناء', '215'),
  ('21506','اشتراكات عمالة', '215'),
  ('21507','دمغات نقابة مهندسين', '215'),
  ('21508','خصومات موقع', '215'),
  ('21509','رسوم', '215'),
  ('61205','فروق تقريب', '612')
ON CONFLICT (code) DO NOTHING;

UPDATE account SET is_postable = false WHERE code = '215';

CREATE TABLE IF NOT EXISTS deduction_type (
  code         text PRIMARY KEY,
  name         text NOT NULL,
  calc         text NOT NULL DEFAULT 'percent' CHECK (calc IN ('percent','fixed')),
  rate         numeric(9,4) NOT NULL DEFAULT 0,
  account_code text REFERENCES account(code),
  sort_order   int NOT NULL DEFAULT 0,
  is_active    boolean NOT NULL DEFAULT true
);

CREATE TABLE IF NOT EXISTS document_deduction (
  id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  document_id  bigint NOT NULL REFERENCES document(id) ON DELETE CASCADE,
  type_code    text NOT NULL REFERENCES deduction_type(code),
  rate         numeric(9,4) NOT NULL DEFAULT 0,
  base_amount  numeric(18,2) NOT NULL DEFAULT 0,
  prev_amount  numeric(18,2) NOT NULL DEFAULT 0,
  cur_amount   numeric(18,2) NOT NULL DEFAULT 0,
  total_amount numeric(18,2) NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS document_deduction_doc_idx ON document_deduction(document_id);

INSERT INTO deduction_type(code, name, calc, rate, account_code, sort_order) VALUES
  ('DP_TAX',    'ضرائب خصم وإضافة',              'percent', 1,    '21501', 1),
  ('RETENTION', 'تأمين محجوز',                    'percent', 10,   '12202', 2),
  ('BID_BOND',  'تأمين جدية أعمال',               'percent', 5,    '21503', 3),
  ('SOCIAL_INS','تأمينات اجتماعية',               'percent', 3.65, '21504', 4),
  ('UNION',     'اتحاد مقاولي التشييد والبناء',   'fixed',   0,    '21505', 5),
  ('LABOR',     'اشتراكات عمالة',                 'percent', 0.45, '21506', 6),
  ('ENG_STAMP', 'دمغات نقابة مهندسين',            'percent', 0.3,  '21507', 7),
  ('SITE_DISC', 'خصومات موقع',                    'fixed',   0,    '21508', 8),
  ('FEES',      'رسوم',                           'fixed',   0,    '21509', 9)
ON CONFLICT (code) DO NOTHING;

-- ترحيل المستخلص: كل استقطاع مدين على حسابه، والصافي على حساب العميل.
-- المستندات بلا استقطاعات تبقى على السلوك القديم (المحتجز من نسبة المشروع).
CREATE OR REPLACE FUNCTION post_ipc(p_doc bigint) RETURNS void LANGUAGE plpgsql AS $$
DECLARE e bigint := open_entry(p_doc, ARRAY['IPC','FINAL_IPC']); d document; p project;
  gross numeric; vat numeric; ret numeric; ded numeric; r numeric; dd record;
BEGIN
  SELECT * INTO d FROM document WHERE id=p_doc;
  SELECT * INTO p FROM project WHERE id=d.project_id;
  IF p.vat_regime IS DISTINCT FROM 'standard_14' THEN RAISE EXCEPTION 'النظام الضريبي غير مدعوم بعد'; END IF;
  SELECT rate INTO r FROM tax_code WHERE code='VAT_OUT' AND valid_from<=d.doc_date
    ORDER BY valid_from DESC LIMIT 1;
  SELECT round(sum(qty*unit_price)*d.fx_rate,2) INTO gross FROM document_line WHERE document_id=p_doc;
  IF r IS NULL OR gross IS NULL THEN RAISE EXCEPTION 'لا توجد بنود أو نسبة ضريبة'; END IF;
  vat := round(gross*r,2);

  IF NOT EXISTS (SELECT 1 FROM document_deduction WHERE document_id=p_doc) THEN
    ret := round(gross*p.retention_pct/100,2);
    PERFORM add_line(e,'12201',gross+vat-ret,0,p.id,NULL,p.client_id);
    PERFORM add_line(e,'12202',ret,0,p.id,NULL,p.client_id);
  ELSE
    SELECT coalesce(sum(cur_amount),0) INTO ded FROM document_deduction WHERE document_id=p_doc;
    PERFORM add_line(e,'12201',gross+vat-ded,0,p.id,NULL,p.client_id);
    FOR dd IN SELECT dt.account_code, dd2.cur_amount
              FROM document_deduction dd2 JOIN deduction_type dt ON dt.code=dd2.type_code
              WHERE dd2.document_id=p_doc AND dd2.cur_amount <> 0 LOOP
      PERFORM add_line(e, dd.account_code, dd.cur_amount, 0, p.id, NULL, p.client_id);
    END LOOP;
  END IF;

  PERFORM add_line(e,'41101',0,gross,p.id);
  PERFORM add_line(e,'21301',0,vat,p.id);
  PERFORM close_entry(e,p_doc);
END $$;

DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'erp_api') THEN
    EXECUTE 'GRANT SELECT, INSERT, UPDATE ON deduction_type, document_deduction TO erp_api';
    EXECUTE 'GRANT USAGE, SELECT ON SEQUENCE document_deduction_id_seq TO erp_api';
  END IF;
END $$;

COMMIT;

-- ============================================================
-- صلاحيات الأدوار المالية على المستندات (كانت admin فقط)
-- المدير المالي: إنشاء واعتماد وترحيل — المحاسب: إنشاء وترحيل (لا يعتمد)
-- ============================================================
BEGIN;
INSERT INTO role_permission(role, doc_type, action)
SELECT 'finance_mgr', d, a
FROM unnest(string_to_array(
       'IPC FINAL_IPC VARIATION PRICE_DIFF TASHWIN TASHWIN_REC SUP_INV JV RECEIPT PAYMENT '
       'PR PO GRN ISSUE MFG_CONVERT MFG_RECEIPT CONTRACT',' ')) AS d,
     unnest(ARRAY['create','approve','post']) AS a
ON CONFLICT DO NOTHING;

INSERT INTO role_permission(role, doc_type, action)
SELECT 'accountant', d, a
FROM unnest(string_to_array(
       'IPC FINAL_IPC VARIATION PRICE_DIFF TASHWIN TASHWIN_REC SUP_INV JV RECEIPT PAYMENT '
       'PR PO GRN ISSUE MFG_CONVERT MFG_RECEIPT CONTRACT',' ')) AS d,
     unnest(ARRAY['create','post']) AS a
ON CONFLICT DO NOTHING;

-- حساب فروق التقريب (الكود 61205 مستخدم باسم آخر)
INSERT INTO account(code, name, parent_code) VALUES ('61206','فروق تقريب','612')
ON CONFLICT (code) DO NOTHING;
COMMIT;

-- ============================================================
-- تصحيح تصنيف حسابات استقطاعات المستخلصات: أصول (مدينة) لا التزامات
-- ============================================================
BEGIN;

INSERT INTO account(code, name, parent_code) VALUES
  ('127','مستحقات واستقطاعات لدى العملاء','12'),
  ('12701','خصم وإضافة لدى العملاء','127'),
  ('12702','تأمين محجوز لدى العملاء','127'),
  ('12703','تأمين جدية أعمال لدى العملاء','127'),
  ('12704','تأمينات اجتماعية لدى العملاء','127'),
  ('12705','اتحاد مقاولي التشييد والبناء','127'),
  ('12706','اشتراكات عمالة','127'),
  ('12707','دمغات نقابة مهندسين','127'),
  ('41109','خصومات موقع (خصم على الإيراد)','411'),
  ('61207','رسوم ومصاريف إدارية','612')
ON CONFLICT (code) DO NOTHING;

UPDATE account SET is_postable = false WHERE code = '127';

-- إعادة توجيه أنواع الاستقطاعات للحسابات المدينة الصحيحة
UPDATE deduction_type SET account_code = '12701' WHERE code = 'DP_TAX';
UPDATE deduction_type SET account_code = '12202' WHERE code = 'RETENTION';
UPDATE deduction_type SET account_code = '12703' WHERE code = 'BID_BOND';
UPDATE deduction_type SET account_code = '12704' WHERE code = 'SOCIAL_INS';
UPDATE deduction_type SET account_code = '12705' WHERE code = 'UNION';
UPDATE deduction_type SET account_code = '12706' WHERE code = 'LABOR';
UPDATE deduction_type SET account_code = '12707' WHERE code = 'ENG_STAMP';
UPDATE deduction_type SET account_code = '41109' WHERE code = 'SITE_DISC';
UPDATE deduction_type SET account_code = '61207' WHERE code = 'FEES';

-- حذف المجموعة القديمة (بلا أي قيود مرحّلة)
DELETE FROM account WHERE code IN ('21501','21502','21503','21504','21505','21506','21507','21508','21509','215');
DELETE FROM account WHERE code = '61205' AND name = 'فروق تقريب';

-- فرق التقريب وملاحظات المستند
ALTER TABLE document ADD COLUMN IF NOT EXISTS rounding_diff numeric(18,2) NOT NULL DEFAULT 0;
ALTER TABLE document ADD COLUMN IF NOT EXISTS notes text;

CREATE OR REPLACE FUNCTION post_ipc(p_doc bigint) RETURNS void LANGUAGE plpgsql AS $$
DECLARE e bigint := open_entry(p_doc, ARRAY['IPC','FINAL_IPC']); d document; p project;
  gross numeric; vat numeric; ret numeric; ded numeric; r numeric; dd record;
BEGIN
  SELECT * INTO d FROM document WHERE id=p_doc;
  SELECT * INTO p FROM project WHERE id=d.project_id;
  IF p.vat_regime IS DISTINCT FROM 'standard_14' THEN RAISE EXCEPTION 'النظام الضريبي غير مدعوم بعد'; END IF;
  SELECT rate INTO r FROM tax_code WHERE code='VAT_OUT' AND valid_from<=d.doc_date
    ORDER BY valid_from DESC LIMIT 1;
  SELECT round(sum(qty*unit_price)*d.fx_rate,2) INTO gross FROM document_line WHERE document_id=p_doc;
  IF r IS NULL OR gross IS NULL THEN RAISE EXCEPTION 'لا توجد بنود أو نسبة ضريبة'; END IF;
  vat := round(gross*r,2);

  IF NOT EXISTS (SELECT 1 FROM document_deduction WHERE document_id=p_doc) THEN
    ret := round(gross*p.retention_pct/100,2);
    PERFORM add_line(e,'12201',gross+vat-ret,0,p.id,NULL,p.client_id);
    PERFORM add_line(e,'12202',ret,0,p.id,NULL,p.client_id);
  ELSE
    SELECT coalesce(sum(cur_amount),0) INTO ded FROM document_deduction WHERE document_id=p_doc;
    PERFORM add_line(e,'12201',gross+vat-ded,0,p.id,NULL,p.client_id);
    FOR dd IN SELECT dt.account_code, dd2.cur_amount
              FROM document_deduction dd2 JOIN deduction_type dt ON dt.code=dd2.type_code
              WHERE dd2.document_id=p_doc AND dd2.cur_amount <> 0 LOOP
      PERFORM add_line(e, dd.account_code, dd.cur_amount, 0, p.id, NULL, p.client_id);
    END LOOP;
  END IF;

  IF coalesce(d.rounding_diff,0) <> 0 THEN
    PERFORM add_line(e,'12201',d.rounding_diff,0,p.id,NULL,p.client_id);
    PERFORM add_line(e,'61206',0,d.rounding_diff,p.id,NULL,NULL);
  END IF;

  PERFORM add_line(e,'41101',0,gross,p.id);
  PERFORM add_line(e,'21301',0,vat,p.id);
  PERFORM close_entry(e,p_doc);
END $$;

COMMIT;

-- ============================================================
-- خيار الضريبة على مستوى المشروع: مستخلصات شاملة ض.ق.م أو غير شاملة
-- ============================================================
BEGIN;
ALTER TABLE project ADD COLUMN IF NOT EXISTS ipc_vat_inclusive boolean NOT NULL DEFAULT false;

CREATE OR REPLACE FUNCTION post_ipc(p_doc bigint) RETURNS void LANGUAGE plpgsql AS $$
DECLARE e bigint := open_entry(p_doc, ARRAY['IPC','FINAL_IPC']); d document; p project;
  gross numeric; vat numeric; rev numeric; ret numeric; ded numeric; r numeric; dd record;
BEGIN
  SELECT * INTO d FROM document WHERE id=p_doc;
  SELECT * INTO p FROM project WHERE id=d.project_id;
  IF p.vat_regime IS DISTINCT FROM 'standard_14' THEN RAISE EXCEPTION 'النظام الضريبي غير مدعوم بعد'; END IF;
  SELECT rate INTO r FROM tax_code WHERE code='VAT_OUT' AND valid_from<=d.doc_date
    ORDER BY valid_from DESC LIMIT 1;
  SELECT round(sum(qty*unit_price)*d.fx_rate,2) INTO gross FROM document_line WHERE document_id=p_doc;
  IF r IS NULL OR gross IS NULL THEN RAISE EXCEPTION 'لا توجد بنود أو نسبة ضريبة'; END IF;

  -- شاملة الضريبة: تُستخرج من الإجمالي — غير شاملة: تُضاف على الإجمالي
  IF p.ipc_vat_inclusive THEN
    vat := round(gross - gross/(1+r), 2);
    rev := gross - vat;
  ELSE
    vat := round(gross*r,2);
    rev := gross;
  END IF;

  IF NOT EXISTS (SELECT 1 FROM document_deduction WHERE document_id=p_doc) THEN
    ret := round(rev*p.retention_pct/100,2);
    PERFORM add_line(e,'12201',rev+vat-ret,0,p.id,NULL,p.client_id);
    PERFORM add_line(e,'12202',ret,0,p.id,NULL,p.client_id);
  ELSE
    SELECT coalesce(sum(cur_amount),0) INTO ded FROM document_deduction WHERE document_id=p_doc;
    PERFORM add_line(e,'12201',rev+vat-ded,0,p.id,NULL,p.client_id);
    FOR dd IN SELECT dt.account_code, dd2.cur_amount
              FROM document_deduction dd2 JOIN deduction_type dt ON dt.code=dd2.type_code
              WHERE dd2.document_id=p_doc AND dd2.cur_amount <> 0 LOOP
      PERFORM add_line(e, dd.account_code, dd.cur_amount, 0, p.id, NULL, p.client_id);
    END LOOP;
  END IF;

  IF coalesce(d.rounding_diff,0) <> 0 THEN
    PERFORM add_line(e,'12201',d.rounding_diff,0,p.id,NULL,p.client_id);
    PERFORM add_line(e,'61206',0,d.rounding_diff,p.id,NULL,NULL);
  END IF;

  PERFORM add_line(e,'41101',0,rev,p.id);
  PERFORM add_line(e,'21301',0,vat,p.id);
  PERFORM close_entry(e,p_doc);
END $$;
COMMIT;

-- ============================================================
-- مقايسة المشروع (BOQ) + أعمدة بنود المستخلص الحقيقية
-- ============================================================
BEGIN;
CREATE TABLE IF NOT EXISTS boq_line (
  id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  project_id   int NOT NULL REFERENCES project(id) ON DELETE CASCADE,
  line_no      text,
  description  text NOT NULL,
  uom          text,
  contract_qty numeric(18,3) NOT NULL DEFAULT 0,
  unit_price   numeric(18,4) NOT NULL DEFAULT 0,
  sort_order   int NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS boq_line_project_idx ON boq_line(project_id, sort_order);

ALTER TABLE document_line ADD COLUMN IF NOT EXISTS boq_line_id bigint REFERENCES boq_line(id);
ALTER TABLE document_line ADD COLUMN IF NOT EXISTS prev_pct    numeric(7,2);
ALTER TABLE document_line ADD COLUMN IF NOT EXISTS cur_pct     numeric(7,2);
ALTER TABLE document_line ADD COLUMN IF NOT EXISTS prev_qty    numeric(18,3);
ALTER TABLE document_line ADD COLUMN IF NOT EXISTS cur_qty     numeric(18,3);
ALTER TABLE document_line ADD COLUMN IF NOT EXISTS total_qty   numeric(18,3);
ALTER TABLE document_line ADD COLUMN IF NOT EXISTS tashwinat   numeric(18,3);

DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'erp_api') THEN
    EXECUTE 'GRANT SELECT, INSERT, UPDATE, DELETE ON boq_line TO erp_api';
    EXECUTE 'GRANT USAGE, SELECT ON SEQUENCE boq_line_id_seq TO erp_api';
  END IF;
END $$;

-- ============================================================
-- الضرائب والخزينة والموازنة (2026-12-25)
-- ============================================================

-- قواعد استحقاق الإقرارات الضريبية (قابلة للتعديل من الشاشة)
CREATE TABLE IF NOT EXISTS tax_due_rule (
  tax_key      text PRIMARY KEY,
  name         text NOT NULL,
  period_type  text NOT NULL DEFAULT 'monthly' CHECK (period_type IN ('monthly','quarterly','annual')),
  due_day      int  NOT NULL DEFAULT 15 CHECK (due_day BETWEEN 0 AND 31),  -- 0 = آخر يوم في الشهر
  month_offset int  NOT NULL DEFAULT 1 CHECK (month_offset BETWEEN 0 AND 12),
  notes        text
);
INSERT INTO tax_due_rule(tax_key,name,period_type,due_day,month_offset,notes) VALUES
  ('VAT','ضريبة القيمة المضافة — نموذج 10','monthly',0,1,
   'تُقدَّم خلال الشهر التالي لانتهاء الفترة الضريبية ومقرونة بالسداد'),
  ('WITHHOLD','الخصم والتحصيل تحت حساب الضريبة — نموذج 41','quarterly',0,1,
   'آخر أبريل ويوليو وأكتوبر ويناير عن الربع السابق'),
  ('PAYROLL','توريد ضريبة المرتبات','monthly',15,1,
   'خلال أول 15 يوماً من الشهر التالي'),
  ('SOCIAL','التأمينات الاجتماعية','monthly',15,1,
   'أول الشهر التالي، وبلا مبلغ إضافي خلال 15 يوماً'),
  ('STAMP','ضريبة الدمغة','monthly',15,1,
   'قاعدة افتراضية — عدّلها من الشاشة لو مختلفة عندكم'),
  ('INCOME','ضريبة الدخل — الإقرار السنوي','annual',30,4,
   '30 أبريل، أو خلال 4 أشهر من نهاية السنة المالية')
ON CONFLICT (tax_key) DO NOTHING;

-- سجل الشيكات (واردة وصادرة)
CREATE TABLE IF NOT EXISTS cheque (
  id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  direction   text NOT NULL CHECK (direction IN ('in','out')),
  cheque_no   text NOT NULL,
  bank_name   text,
  party_id    int REFERENCES party,
  project_id  int REFERENCES project,
  amount      numeric(18,2) NOT NULL CHECK (amount > 0),
  issue_date  date NOT NULL,
  due_date    date NOT NULL,
  status      text NOT NULL DEFAULT 'under_collection',
  notes       text,
  created_by  text,
  created_at  timestamptz NOT NULL DEFAULT now(),
  updated_at  timestamptz,
  CHECK ((direction = 'in'  AND status IN ('under_collection','collected','bounced','cancelled'))
      OR (direction = 'out' AND status IN ('issued','paid','cancelled')))
);
CREATE INDEX IF NOT EXISTS cheque_status_idx ON cheque(direction, status, due_date);
CREATE INDEX IF NOT EXISTS cheque_party_idx ON cheque(party_id);

-- الموازنة الشهرية التقديرية (لكل مشروع وحساب وشهر)
CREATE TABLE IF NOT EXISTS budget_line (
  id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  project_id   int  NOT NULL REFERENCES project,
  account_code text NOT NULL REFERENCES account,
  period_month date NOT NULL,
  amount       numeric(18,2) NOT NULL DEFAULT 0,
  UNIQUE (project_id, account_code, period_month)
);
CREATE INDEX IF NOT EXISTS budget_line_project_idx ON budget_line(project_id, period_month);

DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'erp_api') THEN
    EXECUTE 'GRANT SELECT, INSERT, UPDATE, DELETE ON cheque, budget_line, tax_due_rule TO erp_api';
    EXECUTE 'GRANT USAGE, SELECT ON SEQUENCE cheque_id_seq, budget_line_id_seq TO erp_api';
    EXECUTE 'GRANT UPDATE ON fiscal_period TO erp_api';
  END IF;
END $$;


-- ============================================================
-- ض.ق.م على المستخلص: مفتاح لكل مشروع (2026-12-25)
-- قرار فاضل: الضريبة يتحملها المقاول العام طبقاً للنظام القديم — فلا ضريبة على مستخلصاتنا.
-- ============================================================
ALTER TABLE project ADD COLUMN IF NOT EXISTS ipc_vat_mode text NOT NULL DEFAULT 'none';
ALTER TABLE project ADD COLUMN IF NOT EXISTS ipc_vat_base text NOT NULL DEFAULT 'gross';
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'project_ipc_vat_base_check') THEN
    ALTER TABLE project ADD CONSTRAINT project_ipc_vat_base_check
      CHECK (ipc_vat_base IN ('gross', 'net'));
  END IF;
END $$;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'project_ipc_vat_mode_check') THEN
    ALTER TABLE project ADD CONSTRAINT project_ipc_vat_mode_check
      CHECK (ipc_vat_mode IN ('none', 'standard_14'));
  END IF;
END $$;

-- إجماليات المستخلص في مكان واحد: الإجمالي، الضريبة، الإيراد، الاستقطاعات، الصافي، المستحق
CREATE OR REPLACE FUNCTION fn_ipc_totals(p_doc bigint,
  OUT gross numeric, OUT vat numeric, OUT rev numeric, OUT ded numeric,
  OUT net_due numeric, OUT total_due numeric, OUT rate numeric, OUT vat_mode text, OUT vat_base text)
LANGUAGE plpgsql AS $$
DECLARE d document; p project; r numeric;
BEGIN
  SELECT * INTO d FROM document WHERE id = p_doc;
  SELECT * INTO p FROM project WHERE id = d.project_id;
  SELECT tc.rate INTO r FROM tax_code tc
   WHERE tc.code = 'VAT_OUT' AND tc.valid_from <= d.doc_date
   ORDER BY tc.valid_from DESC LIMIT 1;
  rate := r;
  SELECT round(sum(qty * unit_price) * d.fx_rate, 2) INTO gross
    FROM document_line WHERE document_id = p_doc;
  SELECT coalesce(sum(cur_amount), 0) INTO ded FROM document_deduction WHERE document_id = p_doc;
  IF ded = 0 AND coalesce(p.retention_pct, 0) > 0 THEN
    ded := round(gross * p.retention_pct / 100, 2);       -- محتجزات تلقائية عند غياب استقطاعات مسجلة
  END IF;
  vat_mode := coalesce(p.ipc_vat_mode, 'none');
  vat_base := CASE WHEN p.ipc_vat_inclusive THEN 'inclusive'
                   WHEN p.ipc_vat_base = 'net' THEN 'net' ELSE 'gross' END;
  IF vat_mode = 'none' THEN
    vat := 0; rev := gross; vat_base := 'none';
  ELSIF p.ipc_vat_inclusive THEN
    vat := round(gross - gross / (1 + r), 2); rev := gross - vat;
  ELSIF p.ipc_vat_base = 'net' THEN
    vat := round((gross - ded) * r, 2); rev := gross;
  ELSE
    vat := round(gross * r, 2); rev := gross;
  END IF;
  net_due := rev - ded;
  total_due := net_due + vat + coalesce(d.rounding_diff, 0);
END $$;

CREATE OR REPLACE FUNCTION post_ipc(p_doc bigint) RETURNS void LANGUAGE plpgsql AS $$
DECLARE e bigint := open_entry(p_doc, ARRAY['IPC','FINAL_IPC']); d document; p project;
  t record; dd record;
BEGIN
  SELECT * INTO d FROM document WHERE id = p_doc;
  SELECT * INTO p FROM project WHERE id = d.project_id;
  IF p.vat_regime IS DISTINCT FROM 'standard_14' THEN RAISE EXCEPTION 'النظام الضريبي غير مدعوم بعد'; END IF;
  SELECT * INTO t FROM fn_ipc_totals(p_doc);
  IF t.gross IS NULL THEN RAISE EXCEPTION 'لا توجد بنود في المستخلص'; END IF;
  IF t.vat_mode <> 'none' AND t.rate IS NULL THEN RAISE EXCEPTION 'لا توجد نسبة ض.ق.م في tax_code'; END IF;
  IF t.net_due < 0 THEN RAISE EXCEPTION 'الاستقطاعات أكبر من قيمة الأعمال'; END IF;

  -- المستحق على العميل = الصافي + الضريبة (إن وُجدت) + فرق التقريب
  PERFORM add_line(e, '12201', t.total_due, 0, p.id, NULL, p.client_id);
  IF NOT EXISTS (SELECT 1 FROM document_deduction WHERE document_id = p_doc) THEN
    IF t.ded <> 0 THEN
      PERFORM add_line(e, '12202', t.ded, 0, p.id, NULL, p.client_id);
    END IF;
  ELSE
    FOR dd IN SELECT dt.account_code, dd2.cur_amount
                FROM document_deduction dd2 JOIN deduction_type dt ON dt.code = dd2.type_code
               WHERE dd2.document_id = p_doc AND dd2.cur_amount <> 0 LOOP
      PERFORM add_line(e, dd.account_code, dd.cur_amount, 0, p.id, NULL, p.client_id);
    END LOOP;
  END IF;
  IF coalesce(d.rounding_diff, 0) <> 0 THEN
    PERFORM add_line(e, '61206', 0, d.rounding_diff, p.id, NULL, NULL);
  END IF;
  PERFORM add_line(e, '41101', 0, t.rev, p.id);
  IF t.vat <> 0 THEN
    PERFORM add_line(e, '21301', 0, t.vat, p.id);
  END IF;
  PERFORM close_entry(e, p_doc);
END $$;


-- ============================================================
-- تشوينات الموقع (محضر تشوينات) — 2026-12-25
-- ============================================================
CREATE TABLE IF NOT EXISTS site_store_doc (
  id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  doc_no      text,
  doc_date    date NOT NULL,
  project_id  int  NOT NULL REFERENCES project,
  recipient   text NOT NULL,          -- اسم المستلم (المقاول المستلم)
  entity      text,                   -- الجهة المستلمة (الموقع / المستشفى)
  notes       text,
  created_by  text,
  created_at  timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS site_store_line (
  id               bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  doc_id           bigint NOT NULL REFERENCES site_store_doc ON DELETE CASCADE,
  item_code        text REFERENCES item,
  description      text NOT NULL,
  uom              text,
  qty              numeric(18,3) NOT NULL CHECK (qty > 0),
  unit_price       numeric(18,4) NOT NULL DEFAULT 0,
  grn_document_id  bigint REFERENCES document,
  notes            text,
  sort_order       int NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS site_store_doc_project_idx ON site_store_doc(project_id, doc_date DESC);
CREATE INDEX IF NOT EXISTS site_store_line_doc_idx ON site_store_line(doc_id);
CREATE INDEX IF NOT EXISTS site_store_line_item_code_idx ON site_store_line(item_code);

DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'erp_api') THEN
    EXECUTE 'GRANT SELECT, INSERT, UPDATE, DELETE ON site_store_doc, site_store_line TO erp_api';
    EXECUTE 'GRANT USAGE, SELECT ON SEQUENCE site_store_doc_id_seq, site_store_line_id_seq TO erp_api';
  END IF;
END $$;


-- ============================================================
-- إخفاء بيانات الاختبار: وسم مستندات وأطراف «ملغى/أرشيفي» (2026-12-25)
-- لا يُحذف أي سجل مرحّل — القيود العكسية هي أثر التدقيق.
-- ============================================================
ALTER TABLE document ADD COLUMN IF NOT EXISTS is_void boolean NOT NULL DEFAULT false;
ALTER TABLE document ADD COLUMN IF NOT EXISTS void_reason text;
ALTER TABLE party    ADD COLUMN IF NOT EXISTS is_void boolean NOT NULL DEFAULT false;
CREATE INDEX IF NOT EXISTS document_void_idx ON document(is_void);
CREATE INDEX IF NOT EXISTS party_void_idx ON party(is_void);


-- سجل الإلغاء: المستندات المرحّلة لا تُعدّل (قاعدة الحماية)، فالوسم في جدول مستقل
CREATE TABLE IF NOT EXISTS void_record (
  kind       text NOT NULL CHECK (kind IN ('document', 'party')),
  ref_id     bigint NOT NULL,
  reason     text,
  created_by text,
  created_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (kind, ref_id)
);
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'erp_api') THEN
    EXECUTE 'GRANT SELECT, INSERT, UPDATE, DELETE ON void_record TO erp_api';
  END IF;
END $$;


-- المشروعات التجريبية تُخفى بنفس آلية الإلغاء
ALTER TABLE void_record DROP CONSTRAINT IF EXISTS void_record_kind_check;
ALTER TABLE void_record ADD CONSTRAINT void_record_kind_check
  CHECK (kind IN ('document', 'party', 'project'));

-- ============================================================
-- أوامر التغييرية وفروق الأسعار: ترحيل قيمة إضافية على العميل
--   VARIATION  → إيراد أعمال إضافية 41102
--   PRICE_DIFF → إيراد فروق أسعار  41103
-- لا محتجزات تلقائية: الاستقطاعات تُؤخذ من سطور document_deduction إن وُجدت.
-- ============================================================
CREATE OR REPLACE FUNCTION post_variation(p_doc bigint) RETURNS void LANGUAGE plpgsql AS $$
DECLARE e bigint := open_entry(p_doc, ARRAY['VARIATION','PRICE_DIFF']);
  d document; p project; gross numeric; rev_acct text; vat numeric := 0; ded numeric; r numeric;
  dd record; total numeric;
BEGIN
  SELECT * INTO d FROM document WHERE id = p_doc;
  SELECT * INTO p FROM project WHERE id = d.project_id;
  SELECT round(sum(qty * unit_price) * d.fx_rate, 2) INTO gross
    FROM document_line WHERE document_id = p_doc;
  IF gross IS NULL OR gross = 0 THEN RAISE EXCEPTION 'لا توجد بنود بقيمة'; END IF;
  rev_acct := CASE WHEN d.doc_type = 'PRICE_DIFF' THEN '41103' ELSE '41102' END;
  SELECT coalesce(sum(cur_amount), 0) INTO ded FROM document_deduction WHERE document_id = p_doc;
  IF coalesce(p.ipc_vat_mode, 'none') <> 'none' THEN
    SELECT tc.rate INTO r FROM tax_code tc WHERE tc.code='VAT_OUT' AND tc.valid_from <= d.doc_date
      ORDER BY tc.valid_from DESC LIMIT 1;
    IF r IS NULL THEN RAISE EXCEPTION 'لا توجد نسبة ض.ق.م في tax_code'; END IF;
    vat := round(gross * r, 2);
  END IF;
  total := gross + vat - ded + coalesce(d.rounding_diff, 0);
  PERFORM add_line(e, '12201', total, 0, p.id, NULL, p.client_id);
  FOR dd IN SELECT dt.account_code, dd2.cur_amount FROM document_deduction dd2
              JOIN deduction_type dt ON dt.code = dd2.type_code
             WHERE dd2.document_id = p_doc AND dd2.cur_amount <> 0 LOOP
    PERFORM add_line(e, dd.account_code, dd.cur_amount, 0, p.id, NULL, p.client_id);
  END LOOP;
  IF coalesce(d.rounding_diff, 0) <> 0 THEN
    PERFORM add_line(e, '61206', 0, d.rounding_diff, p.id, NULL, NULL);
  END IF;
  PERFORM add_line(e, rev_acct, 0, gross, p.id);
  IF vat <> 0 THEN PERFORM add_line(e, '21301', 0, vat, p.id); END IF;
  PERFORM close_entry(e, p_doc);
END $$;

-- ============================================================
-- خطابات الضمان: حالة ورقم وتاريخ إصدار (الجدول كان بلا حالة)
-- ============================================================
ALTER TABLE guarantee ADD COLUMN IF NOT EXISTS letter_no text;
ALTER TABLE guarantee ADD COLUMN IF NOT EXISTS issue_date date;
ALTER TABLE guarantee ADD COLUMN IF NOT EXISTS status text NOT NULL DEFAULT 'active';
ALTER TABLE guarantee ADD COLUMN IF NOT EXISTS notes text;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'guarantee_status_check') THEN
    ALTER TABLE guarantee ADD CONSTRAINT guarantee_status_check
      CHECK (status IN ('active', 'released', 'claimed', 'expired'));
  END IF;
END $$;
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'erp_api') THEN
    EXECUTE 'GRANT SELECT, INSERT, UPDATE, DELETE ON guarantee TO erp_api';
    EXECUTE 'GRANT USAGE, SELECT ON SEQUENCE guarantee_id_seq TO erp_api';
  END IF;
END $$;


-- ============================================================
-- حسابات الاستيراد وتكلفة الوصول (Landed cost) — 2026-12-25
-- ============================================================
INSERT INTO account(code, name, parent_code)
VALUES ('12403', 'تكاليف استيراد تحت التوزيع', '124')
ON CONFLICT (code) DO NOTHING;

CREATE TABLE IF NOT EXISTS import_shipment (
  id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  shipment_no   text NOT NULL UNIQUE,
  supplier_id   int  NOT NULL REFERENCES party,
  currency      char(3) NOT NULL DEFAULT 'USD',
  fx_rate       numeric(12,6) NOT NULL DEFAULT 1 CHECK (fx_rate > 0),
  ship_date     date,
  arrival_date  date,
  warehouse_id  int REFERENCES warehouse,
  alloc_basis   text NOT NULL DEFAULT 'value' CHECK (alloc_basis IN ('value','qty','weight')),
  status        text NOT NULL DEFAULT 'draft' CHECK (status IN ('draft','approved','posted','void')),
  notes         text,
  journal_entry_id bigint REFERENCES journal_entry,
  created_by    text,
  created_at    timestamptz NOT NULL DEFAULT now(),
  posted_at     timestamptz,
  voided_at     timestamptz
);
CREATE TABLE IF NOT EXISTS import_shipment_line (
  id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  shipment_id  bigint NOT NULL REFERENCES import_shipment ON DELETE CASCADE,
  item_code    text REFERENCES item,
  description  text NOT NULL,
  uom          text,
  qty          numeric(18,3) NOT NULL CHECK (qty > 0),
  unit_price_fx numeric(18,4) NOT NULL DEFAULT 0 CHECK (unit_price_fx >= 0),
  weight       numeric(18,3) NOT NULL DEFAULT 0 CHECK (weight >= 0),
  sell_price   numeric(18,2),
  sort_order   int NOT NULL DEFAULT 0
);
-- أنواع بنود التكلفة: قائمة افتراضية قابلة للتوسّع من الشاشة
CREATE TABLE IF NOT EXISTS import_cost_type (
  code       text PRIMARY KEY,
  name       text NOT NULL,
  alloc_basis text NOT NULL DEFAULT 'value' CHECK (alloc_basis IN ('value','qty','weight')),
  sort_order int NOT NULL DEFAULT 0,
  is_active  boolean NOT NULL DEFAULT true
);
INSERT INTO import_cost_type(code, name, alloc_basis, sort_order) VALUES
  ('sea_freight', 'شحن بحري',      'value', 1),
  ('air_freight', 'شحن جوي',       'weight', 2),
  ('insurance',   'تأمين',         'value', 3),
  ('customs',     'جمارك',         'value', 4),
  ('clearance',   'تخليص',         'value', 5),
  ('inland',      'نقل داخلي',     'weight', 6),
  ('bank',        'مصاريف بنكية',  'value', 7),
  ('other',       'رسوم متنوعة',   'value', 8)
ON CONFLICT (code) DO NOTHING;

CREATE TABLE IF NOT EXISTS import_cost (
  id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  shipment_id  bigint NOT NULL REFERENCES import_shipment ON DELETE CASCADE,
  cost_type    text NOT NULL,
  description  text,
  amount       numeric(18,2) NOT NULL CHECK (amount > 0),
  currency     char(3) NOT NULL DEFAULT 'EGP',
  fx_rate      numeric(12,6) NOT NULL DEFAULT 1 CHECK (fx_rate > 0),
  amount_egp   numeric(18,2) NOT NULL CHECK (amount_egp > 0),
  alloc_basis  text CHECK (alloc_basis IN ('value','qty','weight')),
  sort_order   int NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS import_shipment_line_idx ON import_shipment_line(shipment_id);
CREATE INDEX IF NOT EXISTS import_cost_idx ON import_cost(shipment_id);

-- أساس التعاقد في الشحن (Incoterms): يحدد ما هو داخل سعر المورد وما يقع علينا
ALTER TABLE import_shipment ADD COLUMN IF NOT EXISTS incoterm text NOT NULL DEFAULT 'CIF';
ALTER TABLE import_shipment ADD COLUMN IF NOT EXISTS forwarder_ref text;
ALTER TABLE import_cost ADD COLUMN IF NOT EXISTS is_ours boolean;

CREATE TABLE IF NOT EXISTS incoterm_rule (
  term           text PRIMARY KEY,
  name_ar        text NOT NULL,
  included_types text[] NOT NULL DEFAULT '{}'
);
INSERT INTO incoterm_rule(term, name_ar, included_types) VALUES
  ('EXW', 'التسليم في المصنع (EXW)',            '{}'),
  ('FCA', 'التسليم للناقل (FCA)',                '{}'),
  ('FAS', 'التسليم بجانب السفينة (FAS)',         '{}'),
  ('FOB', 'التسليم على ظهر السفينة (FOB)',       '{}'),
  ('CFR', 'التكلفة والشحن (CFR)',                '{sea_freight}'),
  ('CIF', 'التكلفة والتأمين والشحن (CIF)',       '{sea_freight,insurance}'),
  ('CPT', 'النقل مدفوع إلى (CPT)',               '{sea_freight,air_freight}'),
  ('CIP', 'النقل والتأمين مدفوعان (CIP)',        '{sea_freight,air_freight,insurance}'),
  ('DAP', 'التسليم في المكان (DAP)',             '{sea_freight,air_freight,insurance,inland}'),
  ('DPU', 'التسليم في المكان بعد التفريغ (DPU)', '{sea_freight,air_freight,insurance,inland}'),
  ('DDP', 'التسليم شامل الرسوم (DDP)',           '{sea_freight,air_freight,insurance,customs,clearance,inland}')
ON CONFLICT (term) DO NOTHING;

-- دفتر اليومية يقبل قيداً بلا مستند عندما يكون مستند الإثبات هو الشحنة نفسها
ALTER TABLE journal_entry ALTER COLUMN document_id DROP NOT NULL;

-- توزيع التكاليف وتكلفة الوحدة النهائية لكل بند
CREATE OR REPLACE FUNCTION fn_import_alloc(p_id bigint)
RETURNS TABLE(line_id bigint, description text, uom text, qty numeric, goods_egp numeric,
              cost_egp numeric, landed_egp numeric, unit_landed numeric, unit_purchase numeric,
              sell_price numeric, basis text)
LANGUAGE sql STABLE AS $$
WITH s AS (SELECT * FROM import_shipment WHERE id = p_id),
     inc AS (SELECT coalesce((SELECT r.included_types FROM incoterm_rule r WHERE r.term = s.incoterm), '{}') AS types FROM s),
     ln AS (SELECT il.*, round(il.qty * il.unit_price_fx * s.fx_rate, 2) AS goods
              FROM import_shipment_line il CROSS JOIN s WHERE il.shipment_id = p_id),
     tot AS (SELECT coalesce(sum(goods), 0) AS g, coalesce(sum(qty), 0) AS q,
                    coalesce(sum(weight), 0) AS w FROM ln),
     cst AS (SELECT ic.*, coalesce(ic.alloc_basis, s.alloc_basis) AS b
               FROM import_cost ic CROSS JOIN s CROSS JOIN inc
              WHERE ic.shipment_id = p_id
                AND coalesce(ic.is_ours, NOT (ic.cost_type = ANY(inc.types))))
SELECT ln.id, ln.description, ln.uom, ln.qty, ln.goods,
       cost.v,
       round(ln.goods + cost.v, 2),
       round((ln.goods + cost.v) / nullif(ln.qty, 0), 4),
       round(ln.unit_price_fx * (SELECT fx_rate FROM s), 4),
       ln.sell_price,
       (SELECT alloc_basis FROM s)
FROM ln CROSS JOIN tot
CROSS JOIN LATERAL (
  SELECT round(coalesce(sum(CASE cst.b
             WHEN 'qty' THEN cst.amount_egp * ln.qty / nullif(tot.q, 0)
             WHEN 'weight' THEN cst.amount_egp * ln.weight / nullif(tot.w, 0)
             ELSE cst.amount_egp * ln.goods / nullif(tot.g, 0) END), 0), 2) AS v
  FROM cst) cost
ORDER BY ln.sort_order, ln.id
$$;

-- ترحيل الشحنة: مخزون بالتكلفة النهائية + قيد (مخزون / مورد خارجي + تكاليف استيراد)
CREATE OR REPLACE FUNCTION post_import_shipment(p_id bigint) RETURNS bigint LANGUAGE plpgsql AS $$
DECLARE s import_shipment; e bigint; per int; d date; a record;
  inv_acct text; goods_total numeric := 0; cost_total numeric := 0;
BEGIN
  SELECT * INTO s FROM import_shipment WHERE id = p_id FOR UPDATE;
  IF s.id IS NULL THEN RAISE EXCEPTION 'الشحنة غير موجودة'; END IF;
  IF s.status = 'posted' THEN RAISE EXCEPTION 'الشحنة مرحّلة بالفعل'; END IF;
  IF s.status = 'void' THEN RAISE EXCEPTION 'الشحنة ملغاة'; END IF;
  IF s.warehouse_id IS NULL THEN RAISE EXCEPTION 'حدد المخزن الذي تدخله الشحنة'; END IF;
  IF NOT EXISTS (SELECT 1 FROM import_shipment_line WHERE shipment_id = p_id) THEN
    RAISE EXCEPTION 'الشحنة بلا أصناف'; END IF;
  d := coalesce(s.arrival_date, s.ship_date, current_date);
  SELECT id INTO per FROM fiscal_period WHERE is_open AND d BETWEEN start_date AND end_date LIMIT 1;
  IF per IS NULL THEN RAISE EXCEPTION 'لا توجد فترة مالية مفتوحة لتاريخ الشحنة'; END IF;
  SELECT CASE WHEN w.project_id IS NULL THEN '12301' ELSE '12302' END INTO inv_acct
    FROM warehouse w WHERE w.id = s.warehouse_id;

  INSERT INTO journal_entry(entry_date, period_id, document_id, status, created_by)
  VALUES (d, per, NULL, 'draft', 'system:import') RETURNING id INTO e;

  FOR a IN SELECT * FROM fn_import_alloc(p_id) LOOP
    goods_total := goods_total + a.goods_egp;
    cost_total := cost_total + a.cost_egp;
    INSERT INTO stock_balance(item_code, warehouse_id, qty, value)
    SELECT l.item_code, s.warehouse_id, a.qty, a.landed_egp
      FROM import_shipment_line l WHERE l.id = a.line_id AND l.item_code IS NOT NULL
    ON CONFLICT (item_code, warehouse_id) DO UPDATE
      SET qty = stock_balance.qty + excluded.qty,
          value = stock_balance.value + excluded.value;
  END LOOP;

  INSERT INTO journal_line(entry_id, account_code, debit, credit)
  VALUES (e, inv_acct, goods_total + cost_total, 0);
  INSERT INTO journal_line(entry_id, account_code, debit, credit)
  VALUES (e, '21102', 0, goods_total);
  IF cost_total <> 0 THEN
    INSERT INTO journal_line(entry_id, account_code, debit, credit)
    VALUES (e, '12403', 0, cost_total);
  END IF;

  UPDATE journal_entry SET status = 'approved' WHERE id = e;
  UPDATE journal_entry SET status = 'posted' WHERE id = e;
  UPDATE import_shipment SET status = 'posted', posted_at = now(), journal_entry_id = e WHERE id = p_id;
  RETURN e;
END $$;

-- إلغاء شحنة مرحّلة: قيد عكسي + إخراج الكميات من المخزن
CREATE OR REPLACE FUNCTION void_import_shipment(p_id bigint) RETURNS bigint LANGUAGE plpgsql AS $$
DECLARE s import_shipment; e bigint; per int; a record; inv_acct text;
  goods_total numeric := 0; cost_total numeric := 0; d date;
BEGIN
  SELECT * INTO s FROM import_shipment WHERE id = p_id FOR UPDATE;
  IF s.id IS NULL THEN RAISE EXCEPTION 'الشحنة غير موجودة'; END IF;
  IF s.status <> 'posted' THEN RAISE EXCEPTION 'الإلغاء للمرحّل فقط'; END IF;
  d := current_date;
  SELECT id INTO per FROM fiscal_period WHERE is_open AND d BETWEEN start_date AND end_date LIMIT 1;
  IF per IS NULL THEN RAISE EXCEPTION 'لا توجد فترة مفتوحة'; END IF;
  SELECT CASE WHEN w.project_id IS NULL THEN '12301' ELSE '12302' END INTO inv_acct
    FROM warehouse w WHERE w.id = s.warehouse_id;

  FOR a IN SELECT * FROM fn_import_alloc(p_id) LOOP
    goods_total := goods_total + a.goods_egp;
    cost_total := cost_total + a.cost_egp;
    UPDATE stock_balance b SET qty = b.qty - a.qty, value = b.value - a.landed_egp
      FROM import_shipment_line l
     WHERE l.id = a.line_id AND l.item_code IS NOT NULL
       AND b.item_code = l.item_code AND b.warehouse_id = s.warehouse_id;
  END LOOP;

  INSERT INTO journal_entry(entry_date, period_id, document_id, status, created_by)
  VALUES (d, per, NULL, 'draft', 'system:import-void') RETURNING id INTO e;
  INSERT INTO journal_line(entry_id, account_code, debit, credit)
  VALUES (e, inv_acct, 0, goods_total + cost_total);
  INSERT INTO journal_line(entry_id, account_code, debit, credit)
  VALUES (e, '21102', goods_total, 0);
  IF cost_total <> 0 THEN
    INSERT INTO journal_line(entry_id, account_code, debit, credit)
    VALUES (e, '12403', cost_total, 0);
  END IF;
  UPDATE journal_entry SET status = 'approved' WHERE id = e;
  UPDATE journal_entry SET status = 'posted' WHERE id = e;
  UPDATE import_shipment SET status = 'void', voided_at = now() WHERE id = p_id;
  RETURN e;
END $$;

DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'erp_api') THEN
    EXECUTE 'GRANT SELECT, INSERT, UPDATE, DELETE ON import_shipment, import_shipment_line, import_cost, import_cost_type TO erp_api';
    EXECUTE 'GRANT USAGE, SELECT ON SEQUENCE import_shipment_id_seq, import_shipment_line_id_seq, import_cost_id_seq TO erp_api';
    EXECUTE 'GRANT EXECUTE ON FUNCTION post_import_shipment(bigint), void_import_shipment(bigint) TO erp_api';
  END IF;
END $$;


-- ============================================================
-- المتانة: نسخ احتياطية ومرفقات داخل قاعدة البيانات (Render بلا قرص دائم)
-- ============================================================
CREATE TABLE IF NOT EXISTS backup (
  id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  kind        text NOT NULL DEFAULT 'manual' CHECK (kind IN ('manual', 'nightly', 'predeploy')),
  created_at  timestamptz NOT NULL DEFAULT now(),
  created_by  text,
  size_bytes  bigint NOT NULL DEFAULT 0,
  table_count int NOT NULL DEFAULT 0,
  row_count   bigint NOT NULL DEFAULT 0,
  note        text,
  content     bytea NOT NULL
);
CREATE INDEX IF NOT EXISTS backup_created_idx ON backup(created_at DESC);

CREATE TABLE IF NOT EXISTS file_blob (
  id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  filename    text NOT NULL,
  mime_type   text,
  size_bytes  bigint NOT NULL,
  uploaded_at timestamptz NOT NULL DEFAULT now(),
  uploaded_by text,
  content     bytea NOT NULL
);

DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'erp_api') THEN
    EXECUTE 'GRANT SELECT, INSERT, UPDATE, DELETE ON backup, file_blob TO erp_api';
    EXECUTE 'GRANT USAGE, SELECT ON SEQUENCE backup_id_seq, file_blob_id_seq TO erp_api';
    EXECUTE 'GRANT DELETE ON stock_balance TO erp_api';
  END IF;
END $$;


-- ============================================================
-- المساعد: سجل المحادثات + سجل استخدام الأدوات (قراءة فقط)
-- ============================================================
CREATE TABLE IF NOT EXISTS assistant_thread (
  id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  title      text,
  created_by text,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS assistant_message (
  id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  thread_id  bigint NOT NULL REFERENCES assistant_thread ON DELETE CASCADE,
  role       text NOT NULL CHECK (role IN ('user', 'assistant', 'tool', 'system')),
  body       text NOT NULL,
  tool_name  text,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS assistant_message_thread_idx ON assistant_message(thread_id, created_at);
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'erp_api') THEN
    EXECUTE 'GRANT SELECT, INSERT, UPDATE, DELETE ON assistant_thread, assistant_message TO erp_api';
    EXECUTE 'GRANT USAGE, SELECT ON SEQUENCE assistant_thread_id_seq, assistant_message_id_seq TO erp_api';
  END IF;
END $$;

COMMIT;

-- ============================================================
-- التصنيع: استلام الإنتاج التام من أمر التشغيل + صلاحيات جدولي التصنيع
-- ============================================================
BEGIN;

-- كمية التالف غير الطبيعي في مستند استلام الإنتاج (تُحمَّل على 61205)
ALTER TABLE document ADD COLUMN IF NOT EXISTS abnormal_qty numeric(18,3) NOT NULL DEFAULT 0;

-- غلاف حول post_production يقرأ أمر التشغيل والمخزن والتالف من المستند نفسه
CREATE OR REPLACE FUNCTION post_mfg_receipt(p_doc bigint) RETURNS void LANGUAGE plpgsql AS $$
DECLARE d document; l document_line;
BEGIN
  SELECT * INTO d FROM document WHERE id = p_doc;
  IF d.id IS NULL THEN RAISE EXCEPTION 'المستند غير موجود'; END IF;
  SELECT * INTO l FROM document_line WHERE document_id = p_doc ORDER BY id LIMIT 1;
  IF l.id IS NULL OR l.work_order_id IS NULL OR l.warehouse_id IS NULL
    THEN RAISE EXCEPTION 'بند الاستلام يجب أن يحمل أمر تشغيل ومخزنًا'; END IF;
  PERFORM post_production(p_doc, l.work_order_id, l.warehouse_id, l.qty, coalesce(d.abnormal_qty, 0));
END $$;

DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'erp_api') THEN
    EXECUTE 'GRANT SELECT, INSERT, UPDATE, DELETE ON bom, work_order TO erp_api';
    EXECUTE 'GRANT USAGE, SELECT ON SEQUENCE work_order_id_seq TO erp_api';
  END IF;
END $$;

COMMIT;

-- ============================================================
-- المرفقات: ربط ملفات file_blob بأي مستند أو كيان (قيد، مستخلص، عقد، ضمان، شحنة، تشوينات)
-- ============================================================
BEGIN;
ALTER TABLE file_blob ADD COLUMN IF NOT EXISTS entity_type text;
ALTER TABLE file_blob ADD COLUMN IF NOT EXISTS entity_id   bigint;
CREATE INDEX IF NOT EXISTS file_blob_entity_idx ON file_blob(entity_type, entity_id);
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'erp_api') THEN
    EXECUTE 'GRANT SELECT, INSERT, UPDATE, DELETE ON file_blob TO erp_api';
    EXECUTE 'GRANT USAGE, SELECT ON SEQUENCE file_blob_id_seq TO erp_api';
  END IF;
END $$;
COMMIT;

-- ============================================================
-- المكتب الفني: سجلات اللوحات والاعتمادات والاستفسارات وحصر الكميات والمراسلات وطلبات المواد والفحص
-- ============================================================
BEGIN;
CREATE TABLE IF NOT EXISTS tech_drawing (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  project_id int NOT NULL REFERENCES project,
  drawing_no text NOT NULL,
  title text,
  discipline text CHECK (discipline IN ('mechanical','electrical','plumbing','architectural')),
  revision text,
  status text NOT NULL DEFAULT 'prep'
    CHECK (status IN ('prep','submitted','approved','approved_notes','rejected','reference')),
  drawing_date date,
  transmittal_no text, transmittal_date date, approval_date date, approval_notes text,
  created_by text, created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS tech_submittal (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  project_id int REFERENCES project,
  title text NOT NULL,
  spec_ref text,
  submitted_on date, approved_on date,
  status text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','approved','rejected')),
  notes text, created_by text, created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS tech_rfi (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  rfi_no text, project_id int REFERENCES project, subject text NOT NULL, to_party text,
  sent_on date, reply_due date, reply_on date,
  status text NOT NULL DEFAULT 'open' CHECK (status IN ('open','answered','closed')),
  notes text, created_by text, created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS tech_takeoff (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  project_id int REFERENCES project, description text NOT NULL,
  qty numeric(18,3), uom text, boq_line_id bigint REFERENCES boq_line(id), notes text,
  created_by text, created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS tech_correspondence (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  project_id int REFERENCES project,
  direction text NOT NULL CHECK (direction IN ('out','in')),
  ref_no text, letter_date date, party text, subject text NOT NULL, notes text,
  created_by text, created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS tech_material_request (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  mr_no text, project_id int REFERENCES project, requested_on date,
  status text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','approved','issued','rejected')),
  notes text, pr_doc_id bigint REFERENCES document(id), issue_doc_id bigint REFERENCES document(id),
  created_by text, created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS tech_mr_line (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  mr_id bigint NOT NULL REFERENCES tech_material_request ON DELETE CASCADE,
  item_code text REFERENCES item, qty numeric(18,3) NOT NULL CHECK (qty > 0), notes text
);
CREATE TABLE IF NOT EXISTS tech_inspection (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  ir_no text, project_id int REFERENCES project, activity text NOT NULL,
  inspection_date date, party text,
  result text NOT NULL DEFAULT 'approved' CHECK (result IN ('approved','notes','rejected')),
  notes text, created_by text, created_at timestamptz NOT NULL DEFAULT now()
);
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'erp_api') THEN
    EXECUTE 'GRANT SELECT, INSERT, UPDATE, DELETE ON tech_drawing, tech_submittal, tech_rfi, tech_takeoff, '
         || 'tech_correspondence, tech_material_request, tech_mr_line, tech_inspection TO erp_api';
    EXECUTE 'GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO erp_api';
  END IF;
END $$;
COMMIT;

-- ============================================================
-- التخطيط: أنشطة المشروع والخط الأساسي (Baseline) ونسبة الإنجاز
-- ============================================================
BEGIN;
CREATE TABLE IF NOT EXISTS plan_activity (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  project_id int NOT NULL REFERENCES project,
  code text, name text NOT NULL,
  duration_days int NOT NULL DEFAULT 1 CHECK (duration_days > 0),
  start_date date, end_date date,
  predecessor_id bigint REFERENCES plan_activity(id),
  progress numeric(5,2) NOT NULL DEFAULT 0 CHECK (progress BETWEEN 0 AND 100),
  owner text,
  boq_line_id bigint REFERENCES boq_line(id),
  baseline_start date, baseline_end date, baseline_days int,
  sort_order int, created_by text, created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS plan_activity_project_idx ON plan_activity(project_id, sort_order, id);
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'erp_api') THEN
    EXECUTE 'GRANT SELECT, INSERT, UPDATE, DELETE ON plan_activity TO erp_api';
    EXECUTE 'GRANT USAGE, SELECT ON SEQUENCE plan_activity_id_seq TO erp_api';
  END IF;
END $$;
COMMIT;

-- ============================================================
-- الضرائب: قواعد قابلة للتعديل من الواجهة + متابعة التقديم والسداد لكل فترة
-- ============================================================
BEGIN;
ALTER TABLE tax_due_rule ADD COLUMN IF NOT EXISTS rate numeric(6,4);
ALTER TABLE tax_due_rule ADD COLUMN IF NOT EXISTS due_days_after int;
ALTER TABLE tax_due_rule ADD COLUMN IF NOT EXISTS payable_accounts text[];
ALTER TABLE tax_due_rule ADD COLUMN IF NOT EXISTS offset_accounts  text[];
ALTER TABLE tax_due_rule ADD COLUMN IF NOT EXISTS settle_account    text;

-- قيم ابتدائية من الأنواع المعروفة (لا تُغيّر ما عدّله المستخدم)
UPDATE tax_due_rule SET payable_accounts = ARRAY['21301'], offset_accounts = ARRAY['12501'] WHERE tax_key='VAT' AND payable_accounts IS NULL;
UPDATE tax_due_rule SET payable_accounts = ARRAY['21302'], offset_accounts = ARRAY['12502'] WHERE tax_key='WITHHOLD' AND payable_accounts IS NULL;
UPDATE tax_due_rule SET payable_accounts = ARRAY['21303'], offset_accounts = ARRAY[]::text[] WHERE tax_key='PAYROLL' AND payable_accounts IS NULL;
UPDATE tax_due_rule SET payable_accounts = ARRAY['21306'], offset_accounts = ARRAY[]::text[] WHERE tax_key='SOCIAL' AND payable_accounts IS NULL;
UPDATE tax_due_rule SET payable_accounts = ARRAY['21304'], offset_accounts = ARRAY[]::text[] WHERE tax_key='STAMP' AND payable_accounts IS NULL;
UPDATE tax_due_rule SET payable_accounts = ARRAY['21305'], offset_accounts = ARRAY[]::text[] WHERE tax_key='INCOME' AND payable_accounts IS NULL;
UPDATE tax_due_rule SET rate = 0.14 WHERE tax_key='VAT' AND rate IS NULL;

CREATE TABLE IF NOT EXISTS tax_filing (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  tax_key      text NOT NULL REFERENCES tax_due_rule(tax_key),
  period_start date NOT NULL,
  period_end   date NOT NULL,
  filed_on     date,
  receipt_no   text,
  paid_on      date,
  amount_paid  numeric(18,2),
  notes        text,
  created_by   text,
  created_at   timestamptz NOT NULL DEFAULT now(),
  UNIQUE (tax_key, period_start, period_end)
);
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'erp_api') THEN
    EXECUTE 'GRANT SELECT, INSERT, UPDATE, DELETE ON tax_filing TO erp_api';
    EXECUTE 'GRANT USAGE, SELECT ON SEQUENCE tax_filing_id_seq TO erp_api';
  END IF;
END $$;
COMMIT;

-- ============================================================
-- تحليل الأسعار: معاملات لكل مشروع (قابلة للتعديل والإضافة) + سعر شراء الخامة لكل بند مقايسة
-- ============================================================
BEGIN;
CREATE TABLE IF NOT EXISTS price_factor (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  project_id int NOT NULL REFERENCES project,
  name text NOT NULL,
  pct numeric(7,4) NOT NULL DEFAULT 0,
  base text NOT NULL DEFAULT 'material'
    CHECK (base IN ('material','materials_total','direct','total')),
  sort_order int NOT NULL DEFAULT 100,
  is_builtin boolean NOT NULL DEFAULT false,
  UNIQUE (project_id, name)
);
CREATE TABLE IF NOT EXISTS price_line (
  project_id int NOT NULL REFERENCES project,
  boq_line_id bigint NOT NULL REFERENCES boq_line(id) ON DELETE CASCADE,
  material_cost numeric(18,4),
  PRIMARY KEY (project_id, boq_line_id)
);
CREATE TABLE IF NOT EXISTS price_setting (
  project_id int PRIMARY KEY REFERENCES project,
  margin_pct numeric(7,4) NOT NULL DEFAULT 35
);
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'erp_api') THEN
    EXECUTE 'GRANT SELECT, INSERT, UPDATE, DELETE ON price_factor, price_line, price_setting TO erp_api';
    EXECUTE 'GRANT USAGE, SELECT ON SEQUENCE price_factor_id_seq TO erp_api';
  END IF;
END $$;
COMMIT;
