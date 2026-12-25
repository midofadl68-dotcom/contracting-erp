-- نظام مقاولات (شبكات غازات طبية وتجهيزات) — PostgreSQL 15+
-- المرحلة 1 و2: قاموس البيانات + ERD + شجرة الحسابات
--
-- الافتراضات (تُراجع مع المحاسب القانوني قبل التشغيل):
-- 1) العملة الوظيفية EGP. الإيراد بنسبة الإنجاز (معيار 48 / IFRS 15) بطريقة المدخلات.
-- 2) ض.ق.م على المقاولات: 14% مع خصم المدخلات للعقود من 18/7/2025 (ق 157 لسنة 2025).
--    العقود الأقدم لها أحكام انتقالية، لذلك يُحدد النظام الضريبي على كل مشروع.
-- 3) نسب الخصم تحت حساب الضريبة وباقي النسب تُدخل في tax_codes ولا تُكتب في الكود.
-- 4) المخزون بالمتوسط المرجح لكل (صنف، مخزن). FIFO غير مطبق في هذه المرحلة.
--
-- ERD: project 1─N cost_code | project 1─N document 1─N document_line
--      document 1─0..1 journal_entry 1─N journal_line N─1 account
--      account 1─N account (أب/ابن) | shipment 1─N shipment_cost
--      item 1─N stock_balance N─1 warehouse

BEGIN;

-- ===== البيانات الأساسية =====
CREATE TABLE account (
  code            text PRIMARY KEY,
  name            text NOT NULL,
  parent_code     text REFERENCES account,
  is_postable     boolean NOT NULL DEFAULT true,   -- الرئيسي لا يقبل قيوداً
  require_project boolean NOT NULL DEFAULT false
);
CREATE INDEX ON account(parent_code);

CREATE TABLE fiscal_period (
  id         int GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  start_date date NOT NULL,
  end_date   date NOT NULL CHECK (end_date >= start_date),
  is_open    boolean NOT NULL DEFAULT true,
  EXCLUDE USING gist (daterange(start_date, end_date, '[]') WITH &&)
);

CREATE TABLE party (
  id     int GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  kind   text NOT NULL CHECK (kind IN ('client','supplier','subcontractor','bank','employee')),
  name   text NOT NULL,
  tax_id text
);

CREATE TABLE project (
  id             int GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  code           text UNIQUE NOT NULL,
  name           text NOT NULL,
  client_id      int NOT NULL REFERENCES party,
  contract_value numeric(18,2) NOT NULL CHECK (contract_value >= 0),
  contract_date  date NOT NULL,
  vat_regime     text NOT NULL CHECK (vat_regime IN ('standard_14','transitional','exempt')),
  retention_pct  numeric(5,2) NOT NULL DEFAULT 5
);

CREATE TABLE cost_code (                 -- بنود المقايسة والموازنة
  project_id int REFERENCES project,
  code       text,
  name       text NOT NULL,
  budget     numeric(18,2) NOT NULL DEFAULT 0 CHECK (budget >= 0),
  PRIMARY KEY (project_id, code)
);

CREATE TABLE tax_code (
  code           text,
  valid_from     date,
  rate           numeric(7,4) NOT NULL CHECK (rate >= 0),
  is_recoverable boolean NOT NULL,
  account_code   text NOT NULL,
  PRIMARY KEY (code, valid_from)
);

CREATE TABLE warehouse (
  id int GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  name text NOT NULL,
  project_id int REFERENCES project       -- NULL = المخزن الرئيسي
);
CREATE TABLE item (code text PRIMARY KEY, name text NOT NULL, uom text NOT NULL);

CREATE TABLE stock_balance (
  item_code    text REFERENCES item,
  warehouse_id int REFERENCES warehouse,
  qty          numeric(18,3) NOT NULL DEFAULT 0 CHECK (qty >= 0),   -- منع الصرف بالسالب
  value        numeric(18,2) NOT NULL DEFAULT 0 CHECK (value >= 0),
  PRIMARY KEY (item_code, warehouse_id)
);

-- ===== المستندات =====
CREATE TABLE shipment (                  -- ملف الاستيراد
  id         int GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  acid       text UNIQUE NOT NULL,
  form4_no   text,
  supplier_id int NOT NULL REFERENCES party,
  currency   char(3) NOT NULL,
  is_closed  boolean NOT NULL DEFAULT false
);

CREATE TABLE document (
  id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  doc_type    text NOT NULL CHECK (doc_type IN
              ('IPC','FINAL_IPC','VARIATION','PRICE_DIFF','PR','PO','GRN',
               'ISSUE','SUP_INV','PAYMENT','RECEIPT','JV')),
  doc_no      text NOT NULL,
  doc_date    date NOT NULL,
  project_id  int REFERENCES project,
  party_id    int REFERENCES party,
  shipment_id int REFERENCES shipment,
  currency    char(3) NOT NULL DEFAULT 'EGP',
  fx_rate     numeric(12,6) NOT NULL DEFAULT 1 CHECK (fx_rate > 0),
  progress_pct numeric(5,2) CHECK (progress_pct BETWEEN 0 AND 100),
  status      text NOT NULL DEFAULT 'draft' CHECK (status IN ('draft','approved','posted')),
  UNIQUE NULLS NOT DISTINCT (doc_type, doc_no, party_id)   -- منع تكرار فاتورة المورد
);
CREATE INDEX ON document(project_id, doc_type, status);

CREATE TABLE document_line (
  id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  document_id  bigint NOT NULL REFERENCES document,
  source_line  bigint REFERENCES document_line,   -- PR→PO→GRN→فاتورة
  item_code    text REFERENCES item,
  warehouse_id int REFERENCES warehouse,
  project_id   int,
  cost_code    text,
  destination  text CHECK (destination IN ('stock','site_direct')), -- مسار واحد للتكلفة
  qty          numeric(18,3) NOT NULL DEFAULT 1 CHECK (qty > 0),
  unit_price   numeric(18,4) NOT NULL CHECK (unit_price >= 0),
  FOREIGN KEY (project_id, cost_code) REFERENCES cost_code
);

CREATE TABLE shipment_cost (
  id          int GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  shipment_id int NOT NULL REFERENCES shipment,
  document_id bigint NOT NULL UNIQUE REFERENCES document,  -- لا يُحمّل المستند مرتين
  cost_type   text NOT NULL CHECK (cost_type IN
              ('goods','freight','insurance','customs','clearance','bank','other')),
  amount_egp  numeric(18,2) NOT NULL CHECK (amount_egp > 0),
  alloc_basis text NOT NULL CHECK (alloc_basis IN ('value','qty','weight'))
);

CREATE TABLE guarantee (                 -- خطابات الضمان
  id int GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  project_id int NOT NULL REFERENCES project,
  bank_id int NOT NULL REFERENCES party,
  kind text NOT NULL CHECK (kind IN ('bid','advance','performance','final')),
  amount numeric(18,2) NOT NULL, cash_margin numeric(18,2) NOT NULL DEFAULT 0,
  expiry_date date NOT NULL
);

-- ===== دفتر اليومية =====
CREATE TABLE journal_entry (
  id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  entry_date  date NOT NULL,
  period_id   int NOT NULL REFERENCES fiscal_period,
  document_id bigint NOT NULL REFERENCES document,
  reversal_of bigint UNIQUE REFERENCES journal_entry,
  status      text NOT NULL DEFAULT 'draft' CHECK (status IN ('draft','approved','posted')),
  created_by  text NOT NULL DEFAULT current_user,
  created_at  timestamptz NOT NULL DEFAULT now(),
  posted_by   text,
  posted_at   timestamptz
);
CREATE UNIQUE INDEX one_entry_per_doc ON journal_entry(document_id) WHERE reversal_of IS NULL;

CREATE TABLE journal_line (
  id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  entry_id     bigint NOT NULL REFERENCES journal_entry,
  account_code text NOT NULL REFERENCES account,
  debit        numeric(18,2) NOT NULL DEFAULT 0 CHECK (debit >= 0),
  credit       numeric(18,2) NOT NULL DEFAULT 0 CHECK (credit >= 0),
  project_id   int REFERENCES project,
  cost_code    text,
  party_id     int REFERENCES party,
  CHECK ((debit = 0) <> (credit = 0)),
  FOREIGN KEY (project_id, cost_code) REFERENCES cost_code
);
CREATE INDEX ON journal_line(entry_id);
CREATE INDEX ON journal_line(account_code);
CREATE INDEX ON journal_line(project_id, cost_code);

-- ===== الرقابة =====
CREATE FUNCTION guard_entry() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE d numeric; c numeric;
BEGIN
  IF TG_OP = 'INSERT' THEN
    IF NEW.status <> 'draft' THEN RAISE EXCEPTION 'القيد يبدأ مسودة'; END IF;
    RETURN NEW;
  END IF;
  IF OLD.status = 'posted' THEN
    RAISE EXCEPTION 'القيد المرحل لا يعدل ولا يحذف، استخدم قيداً عكسياً';
  END IF;
  IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
  IF NEW.status = 'posted' THEN
    IF OLD.status <> 'approved' THEN RAISE EXCEPTION 'الترحيل بعد الاعتماد فقط'; END IF;
    PERFORM 1 FROM fiscal_period WHERE id = NEW.period_id AND is_open
      AND NEW.entry_date BETWEEN start_date AND end_date FOR SHARE;
    IF NOT FOUND THEN RAISE EXCEPTION 'الفترة مغلقة أو لا تطابق التاريخ'; END IF;
    SELECT sum(debit), sum(credit) INTO d, c FROM journal_line WHERE entry_id = NEW.id;
    IF d IS NULL OR d <> c THEN RAISE EXCEPTION 'قيد غير متوازن: % / %', d, c; END IF;
    NEW.posted_by := current_user; NEW.posted_at := now();
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER trg_entry BEFORE INSERT OR UPDATE OR DELETE ON journal_entry
  FOR EACH ROW EXECUTE FUNCTION guard_entry();

CREATE FUNCTION guard_line() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF TG_OP <> 'INSERT' THEN
    PERFORM 1 FROM journal_entry WHERE id = OLD.entry_id AND status <> 'draft' FOR UPDATE;
    IF FOUND THEN RAISE EXCEPTION 'لا تعديل على سطور قيد معتمد أو مرحل'; END IF;
    IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
  END IF;
  PERFORM 1 FROM journal_entry WHERE id = NEW.entry_id AND status <> 'draft' FOR UPDATE;
  IF FOUND THEN RAISE EXCEPTION 'لا إضافة على قيد معتمد أو مرحل'; END IF;
  PERFORM 1 FROM account WHERE code = NEW.account_code AND is_postable
    AND (NOT require_project OR (NEW.project_id IS NOT NULL AND NEW.cost_code IS NOT NULL));
  IF NOT FOUND THEN RAISE EXCEPTION 'حساب رئيسي أو ينقصه المشروع وبند التكلفة: %', NEW.account_code; END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER trg_line BEFORE INSERT OR UPDATE OR DELETE ON journal_line
  FOR EACH ROW EXECUTE FUNCTION guard_line();

-- ===== شجرة الحسابات: رقم الأب يُشتق من رقم الحساب =====
INSERT INTO account(code, name, parent_code)
SELECT c, n, CASE length(c) WHEN 1 THEN NULL WHEN 2 THEN left(c,1)
             WHEN 3 THEN left(c,2) ELSE left(c,3) END
FROM (VALUES
 ('1','الأصول'),
  ('11','الأصول غير المتداولة'),
   ('111','الأصول الثابتة'),('11101','عدد ومعدات'),('11102','سيارات'),('11103','أثاث وأجهزة'),('11109','مجمع الإهلاك'),
  ('12','الأصول المتداولة'),
   ('121','النقدية والبنوك'),('12101','الخزينة'),('12102','بنوك بالجنيه'),('12103','بنوك بالعملة الأجنبية'),('12104','عهد المواقع'),('12105','غطاء خطابات الضمان'),
   ('122','العملاء وأصول العقود'),('12201','عملاء - مستخلصات'),('12202','محتجزات ضمان لدى العملاء'),('12203','أصول عقود - أعمال غير مفوترة'),('12204','مخصص خسائر ائتمانية'),
   ('123','المخزون'),('12301','مخزون رئيسي'),('12302','مخزون المواقع'),('12303','مخصص هبوط وتلف المخزون'),
   ('124','الاستيراد'),('12401','اعتمادات وبضاعة بالطريق'),('12402','تكاليف شحنات تحت التوزيع'),
   ('125','ضرائب مدينة'),('12501','ض.ق.م مدخلات قابلة للخصم'),('12502','خصم تحت حساب الضريبة لنا'),('12503','دفعات مقدمة للضرائب'),
   ('126','أرصدة مدينة أخرى'),('12601','دفعات مقدمة للموردين'),('12602','دفعات مقدمة لمقاولي الباطن'),
 ('2','الالتزامات'),
  ('21','الالتزامات المتداولة'),
   ('211','الموردون ومقاولو الباطن'),('21101','موردون محليون'),('21102','موردون خارجيون'),('21103','مقاولو الباطن'),('21104','محتجزات مقاولي الباطن'),('21105','بضاعة مستلمة لم تفوتر'),
   ('212','التزامات العقود'),('21201','دفعات مقدمة من العملاء'),('21202','فوترة تزيد عن الإنجاز'),
   ('213','ضرائب ومستحقات'),('21301','ض.ق.م مخرجات'),('21302','خصم وتحصيل تحت حساب الضريبة للمصلحة'),('21303','ضريبة المرتبات'),('21304','ضريبة الدمغة'),('21305','ضريبة الدخل المستحقة'),('21306','التأمينات الاجتماعية'),
   ('214','مخصصات وتمويل'),('21401','تسهيلات وقروض'),('21402','مخصص عقود خاسرة'),('21403','مخصص ضمان الأعمال'),
 ('3','حقوق الملكية'),
  ('31','رأس المال والأرباح'),('311','رأس المال والاحتياطيات'),('31101','رأس المال'),('31102','الاحتياطي القانوني'),('31103','أرباح مرحلة'),
 ('4','الإيرادات'),
  ('41','إيرادات النشاط'),('411','إيرادات العقود'),('41101','إيراد أعمال أصلية'),('41102','إيراد أعمال إضافية'),('41103','إيراد فروق أسعار'),('41104','إيراد توريدات'),
  ('42','إيرادات أخرى'),('421','متنوعة'),('42101','أرباح فروق عملة'),
 ('5','تكاليف المشروعات'),
  ('51','تكاليف مباشرة'),
   ('511','خامات'),('51101','مواسير نحاس ولحامات'),('51102','أجهزة ومخارج غازات'),('51103','خامات أخرى'),
   ('512','تنفيذ'),('51201','أجور الموقع'),('51202','مقاولو الباطن'),('51203','معدات ونقل'),('51204','اختبارات واعتمادات'),
  ('52','تكاليف غير مباشرة على المشروع'),
   ('521','تمويل وضرائب'),('52101','عمولات خطابات الضمان'),('52102','فوائد تمويل المشروع'),('52103','ضرائب غير قابلة للخصم'),('52104','هبوط وتلف مخزون'),
 ('6','المصروفات العمومية'),
  ('61','إدارية وتمويلية'),
   ('611','إدارية'),('61101','مرتبات الإدارة'),('61102','إيجار ومرافق'),('61103','إهلاك'),
   ('612','أخرى'),('61201','خسائر فروق عملة'),('61202','مصروفات بنكية'),('61203','غرامات غير قابلة للخصم'),('61204','ضريبة الدخل')
) v(c,n)
ORDER BY length(c), c;

UPDATE account a SET is_postable = false
WHERE EXISTS (SELECT 1 FROM account x WHERE x.parent_code = a.code);
UPDATE account SET require_project = true WHERE code LIKE '5%' AND is_postable;

ALTER TABLE tax_code ADD FOREIGN KEY (account_code) REFERENCES account;

COMMIT;
