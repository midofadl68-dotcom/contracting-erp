-- يُشغّل بعد contracting_erp_core.sql
-- التصنيع: أمر تشغيل -> صرف خامات -> تحميل أجور وغير مباشرة -> استلام إنتاج تام
-- افتراض: التالف الطبيعي يُحمّل على الإنتاج السليم، وغير الطبيعي مصروف. الأمر يُستلم مرة واحدة.
BEGIN;

INSERT INTO account(code,name,parent_code,is_postable) VALUES
 ('12304','إنتاج تحت التشغيل','123',true), ('12305','إنتاج تام','123',true),
 ('53','تكاليف التصنيع','5',false), ('531','مراكز التصنيع','53',false),
 ('53101','أجور تصنيع فعلية','531',true), ('53102','تكاليف تصنيع غير مباشرة فعلية','531',true),
 ('53103','تكاليف تصنيع محملة على الأوامر','531',true),
 ('61205','تلف تصنيع غير طبيعي','612',true);

ALTER TABLE item ADD stock_account text REFERENCES account;  -- 12305 للمنتج المصنع

CREATE TABLE bom (                       -- قائمة مكونات المنتج
  product_code   text REFERENCES item,
  component_code text REFERENCES item,
  qty_per_unit   numeric(18,4) NOT NULL CHECK (qty_per_unit > 0),
  PRIMARY KEY (product_code, component_code),
  CHECK (product_code <> component_code)
);
CREATE TABLE work_order (
  id           int GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  wo_no        text UNIQUE NOT NULL,
  product_code text NOT NULL REFERENCES item,
  project_id   int REFERENCES project,
  planned_qty  numeric(18,3) NOT NULL CHECK (planned_qty > 0),
  wip_cost     numeric(18,2) NOT NULL DEFAULT 0,
  is_closed    boolean NOT NULL DEFAULT false
);
ALTER TABLE document_line ADD work_order_id int REFERENCES work_order;
ALTER TABLE document DROP CONSTRAINT document_doc_type_check;
ALTER TABLE document ADD CHECK (doc_type IN ('IPC','FINAL_IPC','VARIATION','PRICE_DIFF','PR','PO',
  'GRN','ISSUE','SUP_INV','PAYMENT','RECEIPT','JV','MFG_CONVERT','MFG_RECEIPT'));

CREATE FUNCTION guard_doc() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF OLD.status = 'posted' THEN RAISE EXCEPTION 'المستند مرحل'; END IF;
  RETURN CASE WHEN TG_OP = 'DELETE' THEN OLD ELSE NEW END;
END $$;
CREATE TRIGGER trg_doc BEFORE UPDATE OR DELETE ON document FOR EACH ROW EXECUTE FUNCTION guard_doc();

-- ===== أدوات الترحيل =====
CREATE FUNCTION open_entry(p_doc bigint, p_type text[]) RETURNS bigint LANGUAGE plpgsql AS $$
DECLARE d document; per int; e bigint;
BEGIN
  SELECT * INTO d FROM document WHERE id = p_doc FOR UPDATE;
  IF d.status IS DISTINCT FROM 'approved' OR NOT d.doc_type = ANY(p_type)
    THEN RAISE EXCEPTION 'المستند غير معتمد أو نوعه خطأ'; END IF;
  SELECT id INTO per FROM fiscal_period WHERE is_open AND d.doc_date BETWEEN start_date AND end_date;
  IF per IS NULL THEN RAISE EXCEPTION 'لا توجد فترة مفتوحة'; END IF;
  INSERT INTO journal_entry(entry_date, period_id, document_id) VALUES (d.doc_date, per, p_doc) RETURNING id INTO e;
  RETURN e;
END $$;

CREATE FUNCTION add_line(e bigint, acc text, dr numeric, cr numeric,
  prj int DEFAULT NULL, cc text DEFAULT NULL, pty int DEFAULT NULL) RETURNS void LANGUAGE sql AS $$
  INSERT INTO journal_line(entry_id,account_code,debit,credit,project_id,cost_code,party_id)
  SELECT e,acc,dr,cr,prj,cc,pty WHERE dr <> 0 OR cr <> 0;
$$;

CREATE FUNCTION close_entry(e bigint, p_doc bigint) RETURNS void LANGUAGE plpgsql AS $$
BEGIN
  UPDATE journal_entry SET status='approved' WHERE id=e;
  UPDATE journal_entry SET status='posted' WHERE id=e;
  UPDATE document SET status='posted' WHERE id=p_doc;
END $$;

-- ===== إذن الصرف (للموقع أو لأمر التشغيل) بالمتوسط المرجح =====
CREATE FUNCTION post_issue(p_doc bigint) RETURNS void LANGUAGE plpgsql AS $$
DECLARE e bigint := open_entry(p_doc, ARRAY['ISSUE']); l record; s stock_balance; v numeric;
BEGIN
  FOR l IN SELECT dl.*, coalesce(i.stock_account,
             CASE WHEN w.project_id IS NULL THEN '12301' ELSE '12302' END) AS inv
           FROM document_line dl JOIN item i ON i.code=dl.item_code
           JOIN warehouse w ON w.id=dl.warehouse_id WHERE dl.document_id=p_doc ORDER BY dl.id
  LOOP
    SELECT * INTO s FROM stock_balance
      WHERE item_code=l.item_code AND warehouse_id=l.warehouse_id FOR UPDATE;
    IF s.qty IS NULL OR s.qty < l.qty THEN RAISE EXCEPTION 'رصيد غير كاف: %', l.item_code; END IF;
    v := CASE WHEN s.qty = l.qty THEN s.value ELSE round(s.value * l.qty / s.qty, 2) END;
    UPDATE stock_balance SET qty=qty-l.qty, value=value-v
      WHERE item_code=l.item_code AND warehouse_id=l.warehouse_id;
    IF l.work_order_id IS NOT NULL THEN
      UPDATE work_order SET wip_cost=wip_cost+v WHERE id=l.work_order_id AND NOT is_closed;
      IF NOT FOUND THEN RAISE EXCEPTION 'أمر التشغيل مغلق'; END IF;
      PERFORM add_line(e,'12304',v,0);
    ELSE
      PERFORM add_line(e,'51103',v,0,l.project_id,l.cost_code);
    END IF;
    PERFORM add_line(e,l.inv,0,v);
  END LOOP;
  PERFORM close_entry(e,p_doc);
END $$;

-- ===== تحميل الأجور وغير المباشرة (سطر: الأمر، الساعات، معدل التحميل) =====
CREATE FUNCTION post_conversion(p_doc bigint) RETURNS void LANGUAGE plpgsql AS $$
DECLARE e bigint := open_entry(p_doc, ARRAY['MFG_CONVERT']); l record; v numeric;
BEGIN
  FOR l IN SELECT * FROM document_line WHERE document_id=p_doc LOOP
    v := round(l.qty*l.unit_price,2);
    UPDATE work_order SET wip_cost=wip_cost+v WHERE id=l.work_order_id AND NOT is_closed;
    IF NOT FOUND THEN RAISE EXCEPTION 'أمر تشغيل غير موجود أو مغلق'; END IF;
    PERFORM add_line(e,'12304',v,0);
    PERFORM add_line(e,'53103',0,v);
  END LOOP;
  PERFORM close_entry(e,p_doc);
END $$;

-- ===== استلام الإنتاج التام =====
CREATE FUNCTION post_production(p_doc bigint, p_wo int, p_wh int, p_good numeric,
  p_abnormal numeric DEFAULT 0) RETURNS void LANGUAGE plpgsql AS $$
DECLARE e bigint := open_entry(p_doc, ARRAY['MFG_RECEIPT']); w work_order; bad numeric;
BEGIN
  SELECT * INTO w FROM work_order WHERE id=p_wo FOR UPDATE;
  IF w.id IS NULL OR w.is_closed OR p_good <= 0 OR p_abnormal < 0
    THEN RAISE EXCEPTION 'بيانات استلام غير صحيحة'; END IF;
  PERFORM 1 FROM item WHERE code=w.product_code AND stock_account='12305';
  IF NOT FOUND THEN RAISE EXCEPTION 'المنتج غير معرف كإنتاج تام'; END IF;
  bad := round(w.wip_cost * p_abnormal / (p_good+p_abnormal), 2);
  INSERT INTO stock_balance VALUES (w.product_code,p_wh,p_good,w.wip_cost-bad)
  ON CONFLICT (item_code,warehouse_id) DO UPDATE
    SET qty=stock_balance.qty+excluded.qty, value=stock_balance.value+excluded.value;
  PERFORM add_line(e,'12305',w.wip_cost-bad,0);
  PERFORM add_line(e,'61205',bad,0);
  PERFORM add_line(e,'12304',0,w.wip_cost);
  UPDATE work_order SET is_closed=true, wip_cost=0 WHERE id=p_wo;
  PERFORM close_entry(e,p_doc);
END $$;

-- ===== المستخلص (النظام 14% فقط) =====
-- الخصم تحت حساب الضريبة يُسجل عند التحصيل وليس هنا
INSERT INTO tax_code VALUES ('VAT_OUT','2025-07-18',0.14,false,'21301');

CREATE FUNCTION post_ipc(p_doc bigint) RETURNS void LANGUAGE plpgsql AS $$
DECLARE e bigint := open_entry(p_doc, ARRAY['IPC','FINAL_IPC']); d document; p project;
  gross numeric; vat numeric; ret numeric; r numeric;
BEGIN
  SELECT * INTO d FROM document WHERE id=p_doc;
  SELECT * INTO p FROM project WHERE id=d.project_id;
  IF p.vat_regime IS DISTINCT FROM 'standard_14' THEN RAISE EXCEPTION 'النظام الضريبي غير مدعوم بعد'; END IF;
  SELECT rate INTO r FROM tax_code WHERE code='VAT_OUT' AND valid_from<=d.doc_date
    ORDER BY valid_from DESC LIMIT 1;
  SELECT round(sum(qty*unit_price)*d.fx_rate,2) INTO gross FROM document_line WHERE document_id=p_doc;
  IF r IS NULL OR gross IS NULL THEN RAISE EXCEPTION 'لا توجد بنود أو نسبة ضريبة'; END IF;
  vat := round(gross*r,2); ret := round(gross*p.retention_pct/100,2);
  PERFORM add_line(e,'12201',gross+vat-ret,0,p.id,NULL,p.client_id);
  PERFORM add_line(e,'12202',ret,0,p.id,NULL,p.client_id);
  PERFORM add_line(e,'41101',0,gross,p.id);
  PERFORM add_line(e,'21301',0,vat,p.id);
  PERFORM close_entry(e,p_doc);
END $$;

-- ===== عروض Power BI =====
CREATE VIEW vw_ledger AS
SELECT e.entry_date, p.code AS project_code, p.name AS project_name, l.cost_code,
       a.code AS account_code, a.name AS account_name, l.debit, l.credit
FROM journal_line l JOIN journal_entry e ON e.id=l.entry_id AND e.status='posted'
JOIN account a ON a.code=l.account_code LEFT JOIN project p ON p.id=l.project_id;

CREATE VIEW vw_project_pnl AS
SELECT project_code, project_name,
  coalesce(sum(credit-debit) FILTER (WHERE account_code LIKE '4%'),0) AS revenue,
  coalesce(sum(debit-credit) FILTER (WHERE account_code LIKE '5%'),0) AS cost,
  coalesce(sum(credit-debit) FILTER (WHERE account_code ~ '^[45]'),0) AS profit
FROM vw_ledger WHERE project_code IS NOT NULL GROUP BY 1,2;

CREATE VIEW vw_budget_actual AS
SELECT p.code AS project_code, c.code AS cost_code, c.name, c.budget,
       coalesce(sum(v.debit-v.credit),0) AS actual
FROM cost_code c JOIN project p ON p.id=c.project_id
LEFT JOIN vw_ledger v ON v.project_code=p.code AND v.cost_code=c.code AND v.account_code LIKE '5%'
GROUP BY p.code, c.code, c.name, c.budget;

COMMIT;
-- DAX:
-- الهامش = DIVIDE(SUM(vw_project_pnl[profit]), SUM(vw_project_pnl[revenue]))
-- انحراف الموازنة = SUM(vw_budget_actual[actual]) - SUM(vw_budget_actual[budget])
