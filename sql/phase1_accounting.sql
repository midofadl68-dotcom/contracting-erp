-- =====================================================================
-- المرحلة 1 — الأساس المحاسبي
--   (١) post_jv        ترحيل قيد يومية يدوي متوازن
--   (٢) post_receipt / post_payment   سندات القبض والصرف
--   (٣) post_local_invoice            فاتورة المورد المحلي (SUP_INV بلا شحنة)
--   (٤) حماية حالة «مرحّل» على مستوى القاعدة (لا وصول بلا دالة ترحيل)
--   (٦) ميزان مراجعة وقائمة دخل وميزانية عمومية (دوال + views)
--   (٨) تسجيل الترقية في schema_version
--
-- الملف idempotent: يُشغّل أكثر من مرة على قاعدة قائمة بلا فقد بيانات.
-- يُشغّل بعد purchasing_users.sql (وبعد backend_setup.sql في النشر).
-- =====================================================================
BEGIN;

-- ===== (٨) سجل إصدارات المخطط =====
CREATE TABLE IF NOT EXISTS schema_version (
  version    text PRIMARY KEY,
  applied_at timestamptz NOT NULL DEFAULT now(),
  note       text
);

-- ===== (١)(٢)(٣) أعمدة المستند وسطوره =====
-- cash_account  : حساب النقدية/البنك في سندي القبض والصرف
-- contra_account: الحساب المقابل (العميل/المورد) — له افتراضي حسب نوع الطرف
-- settle_doc_id : المستند المسدد (مستخلص/فاتورة مورد) إن حُدد
ALTER TABLE document ADD COLUMN IF NOT EXISTS cash_account   text REFERENCES account;
ALTER TABLE document ADD COLUMN IF NOT EXISTS contra_account text REFERENCES account;
ALTER TABLE document ADD COLUMN IF NOT EXISTS settle_doc_id  bigint REFERENCES document;

-- سطور القيد اليدوي: الحساب والمبلغين (تُهمل qty/unit_price في JV)
ALTER TABLE document_line ADD COLUMN IF NOT EXISTS account_code text REFERENCES account;
ALTER TABLE document_line ADD COLUMN IF NOT EXISTS debit  numeric(18,2) NOT NULL DEFAULT 0;
ALTER TABLE document_line ADD COLUMN IF NOT EXISTS credit numeric(18,2) NOT NULL DEFAULT 0;
ALTER TABLE document_line ADD COLUMN IF NOT EXISTS party_id int REFERENCES party;

-- سطر القيد اليدوي لا يحمل سعراً؛ الافتراضي صفر حتى لا يُشترط في الـAPI
ALTER TABLE document_line ALTER COLUMN unit_price SET DEFAULT 0;

ALTER TABLE document_line DROP CONSTRAINT IF EXISTS document_line_debit_credit_check;
ALTER TABLE document_line ADD CONSTRAINT document_line_debit_credit_check
  CHECK (debit >= 0 AND credit >= 0 AND NOT (debit > 0 AND credit > 0));

ALTER TABLE document DROP CONSTRAINT IF EXISTS document_settle_not_self;
ALTER TABLE document ADD CONSTRAINT document_settle_not_self
  CHECK (settle_doc_id IS NULL OR settle_doc_id <> id);

-- ===== ض.ق.م المدخلات (كانت مخرجات فقط) =====
INSERT INTO tax_code(code, valid_from, rate, is_recoverable, account_code)
VALUES ('VAT_IN', '2025-07-18', 0.14, true, '12501')
ON CONFLICT (code, valid_from) DO NOTHING;

-- ===== صلاحيات المستندات الجديدة =====
-- القيد اليدوي يبقى كما هو: إنشاء محاسب، اعتماد وترحيل مدير مالي (فصل مهام).
INSERT INTO role_permission(role, doc_type, action)
SELECT r, d, a
FROM (VALUES
  ('accountant', 'RECEIPT PAYMENT', 'create'),
  ('accountant', 'RECEIPT PAYMENT', 'post'),
  ('finance_mgr', 'RECEIPT PAYMENT', 'approve')
) v(r, docs, a), unnest(string_to_array(docs, ' ')) d
ON CONFLICT DO NOTHING;

-- ===== رقابة سطور المستند: القيد اليدوي فقط يحمل مدين/دائن =====
CREATE OR REPLACE FUNCTION guard_manual_line() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE t text;
BEGIN
  SELECT doc_type INTO t FROM document WHERE id = NEW.document_id;
  IF t = 'JV' THEN
    IF NEW.account_code IS NULL THEN
      RAISE EXCEPTION 'سطر القيد اليدوي يحتاج حساباً (account_code)';
    END IF;
    IF (NEW.debit > 0) = (NEW.credit > 0) THEN
      RAISE EXCEPTION 'كل سطر: مدين أو دائن بمبلغ أكبر من صفر، لا الاثنان ولا صفر';
    END IF;
  ELSIF NEW.debit <> 0 OR NEW.credit <> 0 THEN
    RAISE EXCEPTION 'حقلا المدين والدائن للقيد اليدوي (JV) فقط';
  END IF;
  RETURN NEW;
END $$;
DROP TRIGGER IF EXISTS trg_manual_line ON document_line;
CREATE TRIGGER trg_manual_line BEFORE INSERT OR UPDATE ON document_line
  FOR EACH ROW EXECUTE FUNCTION guard_manual_line();

-- ===== (٤) لا مستند يصل «مرحّل» بلا دالة ترحيل =====
-- آلية الإثبات: close_entry (الخطوة الأخيرة في كل دالة ترحيل) تُسجّل سطر إثبات في
-- posting_attestation، والرقابة على document لا تسمح بالانتقال إلى «مرحّل» إلا إذا
-- وُجد قيد مرحّل مربوط بالمستند + سطر إثبات، ثم تستهلك الإثبات.
-- حساب التطبيق erp_api لا يملك أي صلاحية على جدول الإثبات، فلا يمكنه تزوير الترحيل.
CREATE TABLE IF NOT EXISTS posting_attestation (
  document_id bigint PRIMARY KEY REFERENCES document,
  token       uuid NOT NULL DEFAULT gen_random_uuid(),
  created_at  timestamptz NOT NULL DEFAULT now()
);
REVOKE ALL ON posting_attestation FROM PUBLIC;

CREATE OR REPLACE FUNCTION close_entry(e bigint, p_doc bigint)
RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
BEGIN
  UPDATE journal_entry SET status = 'approved' WHERE id = e;
  UPDATE journal_entry SET status = 'posted'   WHERE id = e;
  INSERT INTO posting_attestation(document_id) VALUES (p_doc)
  ON CONFLICT (document_id) DO UPDATE SET token = gen_random_uuid(), created_at = now();
  UPDATE document SET status = 'posted' WHERE id = p_doc;
END $$;

CREATE OR REPLACE FUNCTION guard_doc_posted() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
BEGIN
  IF NEW.status = 'posted' AND OLD.status IS DISTINCT FROM 'posted' THEN
    IF NOT EXISTS (SELECT 1 FROM journal_entry
                   WHERE document_id = NEW.id AND status = 'posted')
       OR NOT EXISTS (SELECT 1 FROM posting_attestation WHERE document_id = NEW.id) THEN
      RAISE EXCEPTION 'لا يمكن تعليم المستند «مرحّل» إلا من دالة الترحيل (يلزم قيد مرحّل مربوط به)';
    END IF;
    DELETE FROM posting_attestation WHERE document_id = NEW.id;
  END IF;
  RETURN NEW;
END $$;
DROP TRIGGER IF EXISTS trg_doc_posted ON document;
CREATE TRIGGER trg_doc_posted BEFORE UPDATE ON document
  FOR EACH ROW EXECUTE FUNCTION guard_doc_posted();

-- ===== أدوات مساعدة للسندات =====
-- قيمة المستند = مجموع (الكمية × السعر) × سعر الصرف
CREATE OR REPLACE FUNCTION doc_amount(p_doc bigint) RETURNS numeric LANGUAGE sql STABLE AS $$
  SELECT round(coalesce(sum(l.qty * l.unit_price), 0) * coalesce(d.fx_rate, 1), 2)
  FROM document d LEFT JOIN document_line l ON l.document_id = d.id
  WHERE d.id = p_doc
  GROUP BY d.fx_rate
$$;

-- صافي المدين على حسابات مطابقة للمقدمة داخل قيود مستند مرحّلة
CREATE OR REPLACE FUNCTION doc_outstanding(p_doc bigint, p_prefix text) RETURNS numeric LANGUAGE sql STABLE AS $$
  SELECT coalesce(sum(l.debit - l.credit), 0)
  FROM journal_entry e JOIN journal_line l ON l.entry_id = e.id
  WHERE e.document_id = p_doc AND e.status = 'posted' AND l.account_code LIKE p_prefix
$$;

-- إجمالي المسدد/المحصّل على مستند من سندات مرحّلة من نوع معين
CREATE OR REPLACE FUNCTION doc_settled(p_doc bigint, p_types text[]) RETURNS numeric LANGUAGE sql STABLE AS $$
  SELECT coalesce(sum(doc_amount(s.id)), 0)
  FROM document s
  WHERE s.settle_doc_id = p_doc AND s.doc_type = ANY(p_types) AND s.status = 'posted'
$$;

-- ===== (١) ترحيل قيد يومية يدوي =====
CREATE OR REPLACE FUNCTION post_jv(p_doc bigint) RETURNS void LANGUAGE plpgsql AS $$
DECLARE
  e bigint; d document; l record; dr numeric := 0; cr numeric := 0; n int := 0;
BEGIN
  SELECT * INTO d FROM document WHERE id = p_doc FOR UPDATE;
  IF d.id IS NULL OR d.doc_type <> 'JV' THEN RAISE EXCEPTION 'المستند ليس قيد يومية يدوي'; END IF;
  IF d.status <> 'approved' THEN RAISE EXCEPTION 'القيد غير معتمد'; END IF;
  IF NOT EXISTS (SELECT 1 FROM document_line WHERE document_id = p_doc) THEN
    RAISE EXCEPTION 'القيد بلا سطور';
  END IF;
  e := open_entry(p_doc, ARRAY['JV']);
  FOR l IN SELECT * FROM document_line WHERE document_id = p_doc ORDER BY id LOOP
    IF l.account_code IS NULL THEN RAISE EXCEPTION 'السطر % بلا حساب', l.id; END IF;
    IF (l.debit > 0) = (l.credit > 0) THEN
      RAISE EXCEPTION 'السطر %: مدين أو دائن بمبلغ أكبر من صفر', l.id;
    END IF;
    dr := dr + l.debit; cr := cr + l.credit; n := n + 1;
    PERFORM add_line(e, l.account_code, l.debit, l.credit,
                     l.project_id, l.cost_code, coalesce(l.party_id, d.party_id));
  END LOOP;
  IF n < 2 THEN RAISE EXCEPTION 'القيد اليدوي يحتاج سطرين على الأقل'; END IF;
  IF dr = 0 THEN RAISE EXCEPTION 'قيد بلا مبلغ'; END IF;
  IF dr <> cr THEN RAISE EXCEPTION 'قيد غير متوازن: مدين % / دائن %', dr, cr; END IF;
  PERFORM close_entry(e, p_doc);
END $$;

-- ===== (٢) سند القبض: مدين نقدية/بنك، دائن العميل =====
CREATE OR REPLACE FUNCTION post_receipt(p_doc bigint) RETURNS void LANGUAGE plpgsql AS $$
DECLARE
  e bigint; d document; p party; amt numeric; out_amt numeric; used numeric;
  cash text; contra text; prj int;
BEGIN
  SELECT * INTO d FROM document WHERE id = p_doc FOR UPDATE;
  IF d.id IS NULL OR d.doc_type <> 'RECEIPT' THEN RAISE EXCEPTION 'المستند ليس سند قبض'; END IF;
  IF d.status <> 'approved' THEN RAISE EXCEPTION 'السند غير معتمد'; END IF;
  IF d.party_id IS NULL THEN RAISE EXCEPTION 'حدد العميل على سند القبض'; END IF;
  SELECT * INTO p FROM party WHERE id = d.party_id;
  IF p.kind IS DISTINCT FROM 'client' THEN RAISE EXCEPTION 'طرف سند القبض يجب أن يكون عميلاً'; END IF;
  cash := d.cash_account;
  IF cash IS NULL THEN RAISE EXCEPTION 'حدد حساب النقدية أو البنك (cash_account)'; END IF;
  PERFORM 1 FROM account WHERE code = cash AND is_postable AND code LIKE '121%';
  IF NOT FOUND THEN RAISE EXCEPTION 'حساب النقدية/البنك غير صالح: %', cash; END IF;
  contra := coalesce(d.contra_account, '12201');
  PERFORM 1 FROM account WHERE code = contra AND is_postable AND code LIKE '122%';
  IF NOT FOUND THEN RAISE EXCEPTION 'حساب العميل غير صالح: %', contra; END IF;
  amt := doc_amount(p_doc);
  IF amt <= 0 THEN RAISE EXCEPTION 'قيمة السند صفر: أدخل بنداً بمبلغ'; END IF;
  prj := d.project_id;
  IF d.settle_doc_id IS NOT NULL THEN
    -- عميل المستخلص: party_id على المستند أو عميل المشروع (هكذا يُرحّل المستخلص نفسه)
    PERFORM 1 FROM document s LEFT JOIN project sp ON sp.id = s.project_id
      WHERE s.id = d.settle_doc_id AND s.status = 'posted'
        AND s.doc_type IN ('IPC','FINAL_IPC','TASHWIN')
        AND coalesce(s.party_id, sp.client_id) = d.party_id;
    IF NOT FOUND THEN
      RAISE EXCEPTION 'المستند المسدد يجب أن يكون مستخلصاً مرحّلاً لنفس العميل';
    END IF;
    -- المستحق القابل للتحصيل: حساب العملاء 12201 (المحتجز 12202 لا يُحصّل الآن)
    out_amt := doc_outstanding(d.settle_doc_id, '12201');
    used := doc_settled(d.settle_doc_id, ARRAY['RECEIPT']);
    IF amt > round(out_amt - used, 2) THEN
      RAISE EXCEPTION 'المبلغ % أكبر من المتبقي على المستند % (المتبقي %)',
        amt, d.settle_doc_id, round(out_amt - used, 2);
    END IF;
    SELECT project_id INTO prj FROM document WHERE id = d.settle_doc_id;
    prj := coalesce(prj, d.project_id);
  END IF;
  e := open_entry(p_doc, ARRAY['RECEIPT']);
  PERFORM add_line(e, cash, amt, 0, prj, NULL, NULL);
  PERFORM add_line(e, contra, 0, amt, prj, NULL, d.party_id);
  PERFORM close_entry(e, p_doc);
END $$;

-- ===== (٢) سند الصرف: مدين المورد، دائن نقدية/بنك =====
CREATE OR REPLACE FUNCTION post_payment(p_doc bigint) RETURNS void LANGUAGE plpgsql AS $$
DECLARE
  e bigint; d document; p party; amt numeric; out_amt numeric; used numeric;
  cash text; contra text; prj int;
BEGIN
  SELECT * INTO d FROM document WHERE id = p_doc FOR UPDATE;
  IF d.id IS NULL OR d.doc_type <> 'PAYMENT' THEN RAISE EXCEPTION 'المستند ليس سند صرف'; END IF;
  IF d.status <> 'approved' THEN RAISE EXCEPTION 'السند غير معتمد'; END IF;
  IF d.party_id IS NULL THEN RAISE EXCEPTION 'حدد المورد على سند الصرف'; END IF;
  SELECT * INTO p FROM party WHERE id = d.party_id;
  IF p.kind NOT IN ('supplier','subcontractor') THEN
    RAISE EXCEPTION 'طرف سند الصرف يجب أن يكون مورداً أو مقاول باطن';
  END IF;
  cash := d.cash_account;
  IF cash IS NULL THEN RAISE EXCEPTION 'حدد حساب النقدية أو البنك (cash_account)'; END IF;
  PERFORM 1 FROM account WHERE code = cash AND is_postable AND code LIKE '121%';
  IF NOT FOUND THEN RAISE EXCEPTION 'حساب النقدية/البنك غير صالح: %', cash; END IF;
  contra := coalesce(d.contra_account,
    CASE WHEN p.kind = 'subcontractor' THEN '21103'
         WHEN d.currency <> 'EGP' THEN '21102' ELSE '21101' END);
  PERFORM 1 FROM account WHERE code = contra AND is_postable AND code LIKE '211%';
  IF NOT FOUND THEN RAISE EXCEPTION 'حساب المورد غير صالح: %', contra; END IF;
  amt := doc_amount(p_doc);
  IF amt <= 0 THEN RAISE EXCEPTION 'قيمة السند صفر: أدخل بنداً بمبلغ'; END IF;
  prj := d.project_id;
  IF d.settle_doc_id IS NOT NULL THEN
    PERFORM 1 FROM document s LEFT JOIN project sp ON sp.id = s.project_id
      WHERE s.id = d.settle_doc_id AND s.status = 'posted'
        AND s.doc_type IN ('SUP_INV','IPC','FINAL_IPC')
        AND coalesce(s.party_id, sp.client_id) = d.party_id;
    IF NOT FOUND THEN
      RAISE EXCEPTION 'المستند المسدد يجب أن يكون فاتورة مورد أو مستخلص مقاول مرحّلاً لنفس الطرف';
    END IF;
    out_amt := -doc_outstanding(d.settle_doc_id, '211%');
    used := doc_settled(d.settle_doc_id, ARRAY['PAYMENT']);
    IF amt > round(out_amt - used, 2) THEN
      RAISE EXCEPTION 'المبلغ % أكبر من المتبقي على المستند % (المتبقي %)',
        amt, d.settle_doc_id, round(out_amt - used, 2);
    END IF;
    SELECT project_id INTO prj FROM document WHERE id = d.settle_doc_id;
    prj := coalesce(prj, d.project_id);
  END IF;
  e := open_entry(p_doc, ARRAY['PAYMENT']);
  PERFORM add_line(e, contra, amt, 0, prj, NULL, d.party_id);
  PERFORM add_line(e, cash, 0, amt, prj, NULL, NULL);
  PERFORM close_entry(e, p_doc);
END $$;

-- ===== (٣) فاتورة المورد المحلي: مدين مخزون/تكلفة + ض.ق.م مدخلات، دائن المورد =====
-- الافتراضات (تحتاج رأي المحاسب):
--   * الفاتورة المحلية بلا شحنة هي مستند الاستلام، فتُحدّث stock_balance للسطور
--     الموجّهة للمخزون. لو الاستلام مسجّل بـ GRN منفصل، لا تُدخل نفس الكمية هنا.
--   * نسبة الضريبة من tax_code (VAT_IN) وليست في الكود؛ فاتورة بمعدلات مختلطة غير مدعومة بعد.
CREATE OR REPLACE FUNCTION post_local_invoice(p_doc bigint) RETURNS void LANGUAGE plpgsql AS $$
DECLARE
  e bigint; d document; l record; tc tax_code;
  net numeric := 0; vat numeric; total numeric; sup text; line_amt numeric;
BEGIN
  SELECT * INTO d FROM document WHERE id = p_doc FOR UPDATE;
  IF d.id IS NULL OR d.doc_type <> 'SUP_INV' THEN RAISE EXCEPTION 'المستند ليس فاتورة مورد'; END IF;
  IF d.shipment_id IS NOT NULL OR EXISTS (SELECT 1 FROM shipment_cost WHERE document_id = p_doc) THEN
    RAISE EXCEPTION 'فاتورة شحنة استيراد: تُرحّل بـ post_ship_cost';
  END IF;
  IF d.status <> 'approved' THEN RAISE EXCEPTION 'الفاتورة غير معتمدة'; END IF;
  IF d.party_id IS NULL THEN RAISE EXCEPTION 'حدد المورد على الفاتورة'; END IF;
  PERFORM 1 FROM party WHERE id = d.party_id AND kind = 'supplier';
  IF NOT FOUND THEN RAISE EXCEPTION 'طرف الفاتورة يجب أن يكون مورداً'; END IF;
  SELECT * INTO tc FROM tax_code
    WHERE code = 'VAT_IN' AND valid_from <= d.doc_date
    ORDER BY valid_from DESC LIMIT 1;
  IF tc.rate IS NULL THEN RAISE EXCEPTION 'لا توجد نسبة ض.ق.م مدخلات في tax_code'; END IF;
  IF NOT EXISTS (SELECT 1 FROM document_line WHERE document_id = p_doc) THEN
    RAISE EXCEPTION 'الفاتورة بلا بنود';
  END IF;
  FOR l IN SELECT * FROM document_line WHERE document_id = p_doc LOOP
    net := net + round(l.qty * l.unit_price * d.fx_rate, 2);
  END LOOP;
  vat := round(net * tc.rate, 2);
  total := net + vat;
  IF total <= 0 THEN RAISE EXCEPTION 'قيمة الفاتورة صفر'; END IF;
  sup := CASE WHEN d.currency = 'EGP' THEN '21101' ELSE '21102' END;
  e := open_entry(p_doc, ARRAY['SUP_INV']);
  FOR l IN SELECT dl.*, coalesce(i.stock_account,
               CASE WHEN w.project_id IS NULL THEN '12301' ELSE '12302' END) AS inv_account
           FROM document_line dl
           LEFT JOIN item i ON i.code = dl.item_code
           LEFT JOIN warehouse w ON w.id = dl.warehouse_id
           WHERE dl.document_id = p_doc ORDER BY dl.id LOOP
    line_amt := round(l.qty * l.unit_price * d.fx_rate, 2);
    IF l.destination = 'stock' THEN
      IF l.item_code IS NULL OR l.warehouse_id IS NULL THEN
        RAISE EXCEPTION 'سطر المخزون % يحتاج صنفاً ومخزناً', l.id;
      END IF;
      IF l.inv_account IS NULL THEN RAISE EXCEPTION 'صنف غير معروف: %', l.item_code; END IF;
      INSERT INTO stock_balance(item_code, warehouse_id, qty, value)
      VALUES (l.item_code, l.warehouse_id, l.qty, line_amt)
      ON CONFLICT (item_code, warehouse_id) DO UPDATE
        SET qty = stock_balance.qty + excluded.qty,
            value = stock_balance.value + excluded.value;
      PERFORM add_line(e, l.inv_account, line_amt, 0, l.project_id, l.cost_code, NULL);
    ELSIF l.destination = 'site_direct' THEN
      IF l.project_id IS NULL OR l.cost_code IS NULL THEN
        RAISE EXCEPTION 'التكلفة المباشرة (سطر %) تحتاج مشروعاً وبند تكلفة', l.id;
      END IF;
      PERFORM add_line(e, '51103', line_amt, 0, l.project_id, l.cost_code, NULL);
    ELSE
      RAISE EXCEPTION 'حدد وجهة السطر % (stock أو site_direct)', l.id;
    END IF;
  END LOOP;
  PERFORM add_line(e, tc.account_code, vat, 0);
  PERFORM add_line(e, sup, 0, total, NULL, NULL, d.party_id);
  PERFORM close_entry(e, p_doc);
END $$;

-- موزّع فواتير المورد: شحنة ← post_ship_cost (المنطق القديم كما هو)، محلية ← post_local_invoice
CREATE OR REPLACE FUNCTION post_supplier_invoice(p_doc bigint) RETURNS void LANGUAGE plpgsql AS $$
DECLARE d document;
BEGIN
  SELECT * INTO d FROM document WHERE id = p_doc;
  IF d.id IS NULL OR d.doc_type <> 'SUP_INV' THEN RAISE EXCEPTION 'المستند ليس فاتورة مورد'; END IF;
  IF d.shipment_id IS NOT NULL OR EXISTS (SELECT 1 FROM shipment_cost WHERE document_id = p_doc) THEN
    PERFORM post_ship_cost(p_doc);
  ELSE
    PERFORM post_local_invoice(p_doc);
  END IF;
END $$;

-- ===== (٦) أساس التقارير: القيود المرحّلة فقط مع بيانات المستند =====
DROP VIEW IF EXISTS vw_gl_posted;
CREATE VIEW vw_gl_posted AS
SELECT e.id AS entry_id, e.entry_date, e.period_id, e.document_id,
       d.doc_type, d.doc_no,
       l.account_code, a.name AS account_name, a.parent_code, a.is_postable,
       left(l.account_code, 1) AS class_code,
       l.project_id, p.code AS project_code, l.cost_code, l.party_id,
       l.debit, l.credit
FROM journal_line l
JOIN journal_entry e ON e.id = l.entry_id AND e.status = 'posted'
JOIN account a ON a.code = l.account_code
JOIN document d ON d.id = e.document_id
LEFT JOIN project p ON p.id = l.project_id;

-- ميزان المراجعة: رصيد افتتاحي + حركة الفترة + رصيد ختامي مقسّم مدين/دائن
CREATE OR REPLACE FUNCTION fn_trial_balance(p_from date, p_to date)
RETURNS TABLE(account_code text, account_name text, is_postable boolean,
              opening_debit numeric, opening_credit numeric,
              period_debit numeric, period_credit numeric,
              closing_debit numeric, closing_credit numeric, net_balance numeric)
LANGUAGE sql STABLE AS $$
WITH mv AS (
  SELECT g.account_code,
         coalesce(sum(g.debit - g.credit) FILTER (WHERE g.entry_date < p_from), 0) AS op,
         coalesce(sum(g.debit)  FILTER (WHERE g.entry_date BETWEEN p_from AND p_to), 0) AS pd,
         coalesce(sum(g.credit) FILTER (WHERE g.entry_date BETWEEN p_from AND p_to), 0) AS pc
  FROM vw_gl_posted g
  WHERE g.entry_date <= p_to
  GROUP BY g.account_code
)
SELECT m.account_code, a.name, a.is_postable,
       greatest(m.op, 0), greatest(-m.op, 0),
       m.pd, m.pc,
       greatest(m.op + m.pd - m.pc, 0), greatest(-(m.op + m.pd - m.pc), 0),
       m.op + m.pd - m.pc
FROM mv m JOIN account a ON a.code = m.account_code
WHERE m.op <> 0 OR m.pd <> 0 OR m.pc <> 0
ORDER BY m.account_code
$$;

-- قائمة الدخل المبسطة: إيراد، تكلفة، مجمل، مصروفات عمومية، صافي
CREATE OR REPLACE FUNCTION fn_income_statement(p_from date, p_to date)
RETURNS TABLE(line_no int, section text, label text, amount numeric)
LANGUAGE sql STABLE AS $$
WITH s AS (
  SELECT coalesce(sum(credit - debit) FILTER (WHERE class_code = '4'), 0) AS rev,
         coalesce(sum(debit - credit) FILTER (WHERE class_code = '5'), 0) AS cost,
         coalesce(sum(debit - credit) FILTER (WHERE class_code = '6'), 0) AS ga
  FROM vw_gl_posted WHERE entry_date BETWEEN p_from AND p_to
)
SELECT 1, 'revenue', 'إيرادات النشاط', s.rev FROM s
UNION ALL SELECT 2, 'cost', 'تكاليف المشروعات', s.cost FROM s
UNION ALL SELECT 3, 'gross', 'مجمل الربح', s.rev - s.cost FROM s
UNION ALL SELECT 4, 'admin', 'مصروفات عمومية وإدارية', s.ga FROM s
UNION ALL SELECT 5, 'net', 'صافي الربح', s.rev - s.cost - s.ga FROM s
ORDER BY 1
$$;

-- ميزانية عمومية مجمعة (مستويان) + صافي ربح غير مقفل + فرق تحقق = صفر
CREATE OR REPLACE FUNCTION fn_balance_sheet(p_as_of date)
RETURNS TABLE(sort_order int, section text, code text, name text, level int, amount numeric)
LANGUAGE sql STABLE AS $$
WITH acc AS (
  SELECT left(g.account_code, 1) AS cls, left(g.account_code, 2) AS grp,
         sum(g.debit - g.credit) AS nd
  FROM vw_gl_posted g WHERE g.entry_date <= p_as_of
  GROUP BY 1, 2
), lvl2 AS (
  SELECT cls, grp, sum(nd) AS nd FROM acc GROUP BY 1, 2
), lvl1 AS (
  SELECT cls, sum(nd) AS nd FROM lvl2 GROUP BY 1
), netres AS (
  SELECT coalesce(sum(nd), 0) AS nd FROM lvl1 WHERE cls IN ('4','5','6')
), assets AS (SELECT coalesce(sum(nd), 0) AS a FROM lvl1 WHERE cls = '1'),
   liab AS (SELECT coalesce(-sum(nd), 0) AS l FROM lvl1 WHERE cls = '2'),
   eq AS (SELECT coalesce(-sum(nd), 0) AS e FROM lvl1 WHERE cls = '3')
SELECT 10, 'assets', l.cls, a.name, 1, l.nd
  FROM lvl1 l JOIN account a ON a.code = l.cls WHERE l.cls = '1'
UNION ALL SELECT 11, 'assets', g.grp, a.name, 2, g.nd
  FROM lvl2 g JOIN account a ON a.code = g.grp WHERE g.cls = '1'
UNION ALL SELECT 20, 'liabilities', l.cls, a.name, 1, -l.nd
  FROM lvl1 l JOIN account a ON a.code = l.cls WHERE l.cls = '2'
UNION ALL SELECT 21, 'liabilities', g.grp, a.name, 2, -g.nd
  FROM lvl2 g JOIN account a ON a.code = g.grp WHERE g.cls = '2'
UNION ALL SELECT 30, 'equity', l.cls, a.name, 1, -l.nd
  FROM lvl1 l JOIN account a ON a.code = l.cls WHERE l.cls = '3'
UNION ALL SELECT 31, 'equity', g.grp, a.name, 2, -g.nd
  FROM lvl2 g JOIN account a ON a.code = g.grp WHERE g.cls = '3'
UNION ALL SELECT 40, 'result', 'NET', 'صافي ربح الفترة (غير مقفل)', 1, -n.nd
  FROM netres n
UNION ALL SELECT 99, 'check', 'DIFF', 'الفرق: الأصول - (الالتزامات + الملكية + النتيجة)', 1,
       (SELECT a FROM assets) - ((SELECT l FROM liab) + (SELECT e FROM eq) - (SELECT nd FROM netres))
ORDER BY 1, 3
$$;

-- نسخ لكل فترة مالية (للاستخدام المباشر ولـ Power BI)
DROP VIEW IF EXISTS vw_trial_balance;
CREATE VIEW vw_trial_balance AS
SELECT p.id AS period_id, p.start_date, p.end_date, t.*
FROM fiscal_period p CROSS JOIN LATERAL fn_trial_balance(p.start_date, p.end_date) t;

DROP VIEW IF EXISTS vw_income_statement;
CREATE VIEW vw_income_statement AS
SELECT p.id AS period_id, p.start_date, p.end_date, i.*
FROM fiscal_period p CROSS JOIN LATERAL fn_income_statement(p.start_date, p.end_date) i;

DROP VIEW IF EXISTS vw_balance_sheet;
CREATE VIEW vw_balance_sheet AS
SELECT p.id AS period_id, p.end_date AS as_of, b.*
FROM fiscal_period p CROSS JOIN LATERAL fn_balance_sheet(p.end_date) b;

-- ===== صلاحيات حساب التطبيق على الجديد =====
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'erp_api') THEN
    EXECUTE 'GRANT SELECT ON vw_gl_posted, vw_trial_balance, vw_income_statement, vw_balance_sheet TO erp_api';
  END IF;
END $$;

INSERT INTO schema_version(version, note)
VALUES ('2026.12.25-phase1',
        'قيود يدوية وسندات قبض/صرف، فاتورة مورد محلية، حماية حالة الترحيل، تقارير الميزان والقوائم')
ON CONFLICT (version) DO NOTHING;

COMMIT;
