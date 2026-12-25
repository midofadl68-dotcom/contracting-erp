-- يُشغّل بعد manufacturing_posting.sql
-- التشوينات: مبلغ يُصرف عن خامات بالموقع لم تُركّب. ليس إيراداً بل التزام (21202)
-- ويُسترد عند التركيب. الخامات تظل في مخزون الشركة حتى إذن الصرف.
-- ض.ق.م على التشوينات محتسبة هنا مع الفاتورة: راجع توقيت الاستحقاق مع المحاسب الضريبي.
BEGIN;

-- ===== مراجعة العقود =====
CREATE TABLE contract_checklist (
  code  text PRIMARY KEY,
  dept  text NOT NULL CHECK (dept IN ('financial','technical','legal','tax')),
  title text NOT NULL
);
INSERT INTO contract_checklist VALUES
 ('F1','financial','شروط الدفع ومدة صرف المستخلص'),
 ('F2','financial','الدفعة المقدمة ونسبة استردادها'),
 ('F3','financial','نسبة التشوينات وشروط صرفها'),
 ('F4','financial','خطابات الضمان وغطاؤها وتكلفتها'),
 ('F5','financial','فروق الأسعار ومخاطر العملة'),
 ('T1','technical','المقايسة والكميات ونطاق العمل'),
 ('T2','technical','المواصفات والاختبارات (مثل HTM 02-01 أو NFPA 99)'),
 ('T3','technical','البرنامج الزمني والتوريدات المستوردة'),
 ('L1','legal','غرامات التأخير وحدها الأقصى'),
 ('L2','legal','الإنهاء وفض المنازعات'),
 ('L3','legal','الاستلام الابتدائي والنهائي وفترة الضمان'),
 ('X1','tax','النظام الضريبي والخصم والدمغة والتأمينات');

CREATE TABLE contract_review (
  project_id  int REFERENCES project,
  item_code   text REFERENCES contract_checklist,
  result      text NOT NULL CHECK (result IN ('accepted','conditional','rejected')),
  risk        text NOT NULL CHECK (risk IN ('low','medium','high')),
  notes       text,
  reviewed_by text NOT NULL DEFAULT current_user,
  reviewed_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (project_id, item_code)
);

ALTER TABLE project
  ADD contract_status text NOT NULL DEFAULT 'under_review'
      CHECK (contract_status IN ('under_review','approved','rejected')),
  ADD tashwin_pct numeric(5,2) NOT NULL DEFAULT 0 CHECK (tashwin_pct BETWEEN 0 AND 100);

-- لا يعتمد العقد إلا بعد مراجعة كل البنود وعدم وجود رفض
CREATE FUNCTION guard_contract() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.contract_status='approved' AND EXISTS (
     SELECT 1 FROM contract_checklist c LEFT JOIN contract_review r
       ON r.item_code=c.code AND r.project_id=NEW.id
     WHERE r.result IS NULL OR r.result='rejected')
  THEN RAISE EXCEPTION 'مراجعة العقد غير مكتملة أو بها بند مرفوض'; END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER trg_contract BEFORE INSERT OR UPDATE ON project
  FOR EACH ROW EXECUTE FUNCTION guard_contract();

CREATE FUNCTION require_contract() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.doc_type IN ('IPC','FINAL_IPC','VARIATION','PRICE_DIFF','TASHWIN') AND NEW.status<>'draft'
     AND NOT EXISTS (SELECT 1 FROM project WHERE id=NEW.project_id AND contract_status='approved')
  THEN RAISE EXCEPTION 'العقد غير معتمد'; END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER trg_need_contract BEFORE INSERT OR UPDATE ON document
  FOR EACH ROW EXECUTE FUNCTION require_contract();

-- ===== التشوينات =====
ALTER TABLE document DROP CONSTRAINT document_doc_type_check;
ALTER TABLE document ADD CHECK (doc_type IN ('IPC','FINAL_IPC','VARIATION','PRICE_DIFF','PR','PO',
  'GRN','ISSUE','SUP_INV','PAYMENT','RECEIPT','JV','MFG_CONVERT','MFG_RECEIPT',
  'TASHWIN','TASHWIN_REC'));

-- سطر الصرف: الصنف والكمية وسعر العقد. سطر الاسترداد: source_line = سطر الصرف
CREATE FUNCTION post_tashwin(p_doc bigint) RETURNS void LANGUAGE plpgsql AS $$
DECLARE e bigint := open_entry(p_doc, ARRAY['TASHWIN','TASHWIN_REC']);
  d document; p project; l record; src record; v numeric; total numeric := 0; vat numeric; r numeric;
BEGIN
  SELECT * INTO d FROM document WHERE id=p_doc;
  SELECT * INTO p FROM project WHERE id=d.project_id;
  IF p.vat_regime IS DISTINCT FROM 'standard_14' THEN RAISE EXCEPTION 'النظام الضريبي غير مدعوم بعد'; END IF;
  FOR l IN SELECT * FROM document_line WHERE document_id=p_doc ORDER BY id LOOP
    IF d.doc_type='TASHWIN' THEN
      v := round(l.qty * l.unit_price * p.tashwin_pct/100, 2);
    ELSE
      SELECT s.*, sd.project_id AS prj INTO src FROM document_line s
        JOIN document sd ON sd.id=s.document_id AND sd.doc_type='TASHWIN' AND sd.status='posted'
        WHERE s.id=l.source_line FOR UPDATE OF s;
      IF src.id IS NULL OR src.prj<>p.id THEN RAISE EXCEPTION 'سطر تشوين غير صحيح'; END IF;
      IF l.qty + coalesce((SELECT sum(x.qty) FROM document_line x JOIN document xd ON xd.id=x.document_id
           WHERE x.source_line=src.id AND xd.doc_type='TASHWIN_REC'
             AND (xd.status='posted' OR xd.id=p_doc) AND x.id<>l.id),0) > src.qty
        THEN RAISE EXCEPTION 'الاسترداد أكبر من التشوين'; END IF;
      v := round(l.qty * src.unit_price * p.tashwin_pct/100, 2);  -- بنفس نسبة وسعر الصرف
    END IF;
    total := total + v;
  END LOOP;
  IF total <= 0 THEN RAISE EXCEPTION 'لا توجد قيمة: راجع نسبة التشوينات'; END IF;
  SELECT rate INTO r FROM tax_code WHERE code='VAT_OUT' AND valid_from<=d.doc_date
    ORDER BY valid_from DESC LIMIT 1;
  IF r IS NULL THEN RAISE EXCEPTION 'لا توجد نسبة ضريبة'; END IF;
  vat := round(total*r, 2);
  IF d.doc_type='TASHWIN' THEN
    PERFORM add_line(e,'12201',total+vat,0,p.id,NULL,p.client_id);
    PERFORM add_line(e,'21202',0,total,p.id);
    PERFORM add_line(e,'21301',0,vat,p.id);
  ELSE
    PERFORM add_line(e,'21202',total,0,p.id);
    PERFORM add_line(e,'21301',vat,0,p.id);
    PERFORM add_line(e,'12201',0,total+vat,p.id,NULL,p.client_id);
  END IF;
  PERFORM close_entry(e,p_doc);
END $$;

-- نسبة المشروع لا تتغير بعد أول صرف تشوينات حتى يطابق الاسترداد الصرف
CREATE FUNCTION lock_tashwin_pct() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.tashwin_pct<>OLD.tashwin_pct AND EXISTS (SELECT 1 FROM document
     WHERE project_id=OLD.id AND doc_type='TASHWIN' AND status='posted')
  THEN RAISE EXCEPTION 'لا تعدل نسبة التشوينات بعد الصرف'; END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER trg_tashwin_pct BEFORE UPDATE ON project
  FOR EACH ROW EXECUTE FUNCTION lock_tashwin_pct();

-- رصيد التشوينات غير المسترد (لـ Power BI)
CREATE VIEW vw_tashwin_balance AS
SELECT project_code, sum(credit-debit) AS outstanding
FROM vw_ledger WHERE account_code='21202' AND project_code IS NOT NULL GROUP BY project_code;

COMMIT;
