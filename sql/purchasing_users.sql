-- يُشغّل بعد contracts_tashwinat.sql
-- الصلاحيات تعتمد على متغير الجلسة app.user_id الذي يضبطه الـ Backend بعد تسجيل الدخول:
--   SET LOCAL app.user_id = '3';
-- لا تعطِ المستخدمين اتصالاً مباشراً بقاعدة البيانات، وإلا أمكنهم تغيير المتغير.
BEGIN;

-- ===== المستخدمون والصلاحيات =====
CREATE TABLE app_user (
  id int GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  username text UNIQUE NOT NULL,
  password_hash text NOT NULL,            -- argon2/bcrypt من الـ Backend
  role text NOT NULL CHECK (role IN ('admin','finance_mgr','accountant','site_eng',
       'procurement','storekeeper','legal','tax')),
  is_active boolean NOT NULL DEFAULT true
);
CREATE TABLE role_permission (role text, doc_type text, action text
  CHECK (action IN ('create','approve','post')), PRIMARY KEY (role,doc_type,action));
INSERT INTO role_permission
SELECT r, d, a FROM (VALUES
 ('accountant','IPC TASHWIN TASHWIN_REC SUP_INV JV','create'),
 ('accountant','IPC TASHWIN TASHWIN_REC SUP_INV GRN ISSUE','post'),
 ('site_eng','IPC TASHWIN TASHWIN_REC PR','create'),
 ('procurement','PO','create'),
 ('storekeeper','GRN ISSUE','create'),
 ('finance_mgr','IPC TASHWIN TASHWIN_REC PR PO GRN ISSUE SUP_INV JV CONTRACT','approve'),
 ('finance_mgr','JV','post')
) v(r,docs,a), unnest(string_to_array(docs,' ')) d;

CREATE FUNCTION can(p_type text, p_action text) RETURNS int LANGUAGE plpgsql AS $$
DECLARE u int;
BEGIN
  SELECT a.id INTO u FROM app_user a JOIN role_permission p ON p.role=a.role
   WHERE a.id=nullif(current_setting('app.user_id',true),'')::int AND a.is_active
     AND p.doc_type=p_type AND p.action=p_action;
  IF u IS NULL THEN RAISE EXCEPTION 'لا تملك صلاحية % على %', p_action, p_type; END IF;
  RETURN u;
END $$;

ALTER TABLE document ADD created_by int REFERENCES app_user;
CREATE FUNCTION guard_perm() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE u int;
BEGIN
  IF TG_OP='INSERT' THEN
    IF NEW.status<>'draft' THEN RAISE EXCEPTION 'المستند يبدأ مسودة'; END IF;
    NEW.created_by := can(NEW.doc_type,'create');
  ELSIF NEW.status<>OLD.status THEN
    u := can(NEW.doc_type, CASE NEW.status WHEN 'posted' THEN 'post' ELSE 'approve' END);
    IF NEW.status='approved' AND u=OLD.created_by THEN RAISE EXCEPTION 'لا يعتمد المنشئ مستنده'; END IF;
    IF NEW.status='posted' AND OLD.status<>'approved' THEN RAISE EXCEPTION 'اعتمد أولاً'; END IF;
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER trg_perm BEFORE INSERT OR UPDATE ON document FOR EACH ROW EXECUTE FUNCTION guard_perm();

-- ===== الاستلام المحلي: PO معتمد -> GRN =====
CREATE FUNCTION post_grn(p_doc bigint) RETURNS void LANGUAGE plpgsql AS $$
DECLARE e bigint := open_entry(p_doc, ARRAY['GRN']); d document; l record; po record; v numeric; acc text;
BEGIN
  SELECT * INTO d FROM document WHERE id=p_doc;
  IF d.shipment_id IS NOT NULL THEN RAISE EXCEPTION 'استخدم post_import_grn'; END IF;
  FOR l IN SELECT * FROM document_line WHERE document_id=p_doc ORDER BY id LOOP
    SELECT x.qty INTO po FROM document_line x JOIN document h ON h.id=x.document_id
     WHERE x.id=l.source_line AND h.doc_type='PO' AND h.status='approved'
       AND x.item_code=l.item_code FOR UPDATE OF x;
    IF po.qty IS NULL OR po.qty < (SELECT sum(y.qty) FROM document_line y JOIN document g ON g.id=y.document_id
        WHERE y.source_line=l.source_line AND g.doc_type='GRN' AND (g.status='posted' OR g.id=p_doc))
      THEN RAISE EXCEPTION 'لا يوجد أمر شراء أو الكمية أكبر منه'; END IF;
    v := round(l.qty*l.unit_price*d.fx_rate,2);
    IF l.destination='stock' THEN
      INSERT INTO stock_balance VALUES (l.item_code,l.warehouse_id,l.qty,v)
      ON CONFLICT (item_code,warehouse_id) DO UPDATE
        SET qty=stock_balance.qty+excluded.qty, value=stock_balance.value+excluded.value;
      SELECT CASE WHEN project_id IS NULL THEN '12301' ELSE '12302' END INTO acc
        FROM warehouse WHERE id=l.warehouse_id;
      PERFORM add_line(e,acc,v,0);
    ELSIF l.destination='site_direct' THEN
      PERFORM add_line(e,'51103',v,0,l.project_id,l.cost_code);
    ELSE RAISE EXCEPTION 'حدد وجهة الاستلام';
    END IF;
    PERFORM add_line(e,'21105',0,v,NULL,NULL,d.party_id);
  END LOOP;
  PERFORM close_entry(e,p_doc);
END $$;

-- ===== الاستيراد =====
-- كل مصروف شحنة (مستند SUP_INV + سطر في shipment_cost) بدون الضرائب القابلة للخصم
CREATE FUNCTION post_ship_cost(p_doc bigint) RETURNS void LANGUAGE plpgsql AS $$
DECLARE e bigint := open_entry(p_doc, ARRAY['SUP_INV']); c shipment_cost;
BEGIN
  SELECT * INTO c FROM shipment_cost WHERE document_id=p_doc;
  PERFORM 1 FROM shipment WHERE id=c.shipment_id AND NOT is_closed FOR UPDATE;
  IF NOT FOUND THEN RAISE EXCEPTION 'الشحنة مغلقة أو غير موجودة'; END IF;
  PERFORM add_line(e,'12402',c.amount_egp,0);
  PERFORM add_line(e,CASE c.cost_type WHEN 'goods' THEN '21102' ELSE '21101' END,0,c.amount_egp,
    NULL,NULL,(SELECT party_id FROM document WHERE id=p_doc));
  PERFORM close_entry(e,p_doc);
END $$;

-- استلام الشحنة: توزيع كامل التكلفة المحملة حسب القيمة، والكسور على آخر سطر
CREATE FUNCTION post_import_grn(p_doc bigint) RETURNS void LANGUAGE plpgsql AS $$
DECLARE e bigint := open_entry(p_doc, ARRAY['GRN']); sh int; total numeric; base numeric;
  done numeric := 0; n int; i int := 0; v numeric; l record;
BEGIN
  SELECT shipment_id INTO sh FROM document WHERE id=p_doc;
  PERFORM 1 FROM shipment WHERE id=sh AND NOT is_closed FOR UPDATE;
  IF NOT FOUND THEN RAISE EXCEPTION 'الشحنة مغلقة أو غير موجودة'; END IF;
  IF EXISTS (SELECT 1 FROM shipment_cost c JOIN document d ON d.id=c.document_id
             WHERE c.shipment_id=sh AND d.status<>'posted') THEN RAISE EXCEPTION 'مصاريف لم ترحل'; END IF;
  SELECT sum(amount_egp) INTO total FROM shipment_cost WHERE shipment_id=sh;
  SELECT sum(qty*unit_price), count(*) INTO base, n FROM document_line WHERE document_id=p_doc;
  IF total IS NULL OR coalesce(base,0)=0 THEN RAISE EXCEPTION 'لا توجد تكاليف أو بنود'; END IF;
  FOR l IN SELECT dl.*, w.project_id AS wp FROM document_line dl
           JOIN warehouse w ON w.id=dl.warehouse_id WHERE dl.document_id=p_doc ORDER BY dl.id LOOP
    i := i+1;
    v := CASE WHEN i=n THEN total-done ELSE round(total*l.qty*l.unit_price/base,2) END;
    done := done+v;
    INSERT INTO stock_balance VALUES (l.item_code,l.warehouse_id,l.qty,v)
    ON CONFLICT (item_code,warehouse_id) DO UPDATE
      SET qty=stock_balance.qty+excluded.qty, value=stock_balance.value+excluded.value;
    PERFORM add_line(e,CASE WHEN l.wp IS NULL THEN '12301' ELSE '12302' END,v,0);
  END LOOP;
  IF i<>n THEN RAISE EXCEPTION 'حدد المخزن لكل سطر'; END IF;
  PERFORM add_line(e,'12402',0,total);
  UPDATE shipment SET is_closed=true WHERE id=sh;
  PERFORM close_entry(e,p_doc);
END $$;

-- ===== صلاحيات مراجعة العقود =====
CREATE FUNCTION guard_review() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF EXISTS (SELECT 1 FROM project WHERE id=NEW.project_id AND contract_status='approved')
    THEN RAISE EXCEPTION 'العقد معتمد ولا تعدل مراجعته'; END IF;
  PERFORM 1 FROM app_user u JOIN contract_checklist c ON c.code=NEW.item_code
   WHERE u.id=nullif(current_setting('app.user_id',true),'')::int AND u.is_active
     AND u.role = CASE c.dept WHEN 'financial' THEN 'finance_mgr' WHEN 'technical' THEN 'site_eng'
                              WHEN 'legal' THEN 'legal' ELSE 'tax' END;
  IF NOT FOUND THEN RAISE EXCEPTION 'هذا البند ليس من اختصاصك'; END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER trg_review BEFORE INSERT OR UPDATE ON contract_review
  FOR EACH ROW EXECUTE FUNCTION guard_review();

CREATE FUNCTION guard_contract_perm() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.contract_status<>OLD.contract_status THEN PERFORM can('CONTRACT','approve'); END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER trg_contract_perm BEFORE UPDATE ON project
  FOR EACH ROW EXECUTE FUNCTION guard_contract_perm();
-- صلاحيات التصنيع والمستخلصات الأخرى
INSERT INTO role_permission
SELECT r, d, a FROM (VALUES
 ('accountant','MFG_CONVERT FINAL_IPC VARIATION PRICE_DIFF','create'),
 ('accountant','MFG_CONVERT MFG_RECEIPT FINAL_IPC','post'),
 ('storekeeper','MFG_RECEIPT','create'),
 ('finance_mgr','MFG_CONVERT MFG_RECEIPT FINAL_IPC VARIATION PRICE_DIFF','approve')
) v(r,docs,a), unnest(string_to_array(docs,' ')) d;

-- بنود المستند ومصاريف الشحنة لا تتغير بعد الاعتماد
CREATE FUNCTION guard_doc_child() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF TG_OP <> 'INSERT' THEN
    PERFORM 1 FROM document WHERE id=OLD.document_id AND status<>'draft' FOR UPDATE;
    IF FOUND THEN RAISE EXCEPTION 'المستند معتمد أو مرحل'; END IF;
    IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
  END IF;
  PERFORM 1 FROM document WHERE id=NEW.document_id AND status<>'draft' FOR UPDATE;
  IF FOUND THEN RAISE EXCEPTION 'المستند معتمد أو مرحل'; END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER trg_doc_line BEFORE INSERT OR UPDATE OR DELETE ON document_line
  FOR EACH ROW EXECUTE FUNCTION guard_doc_child();
CREATE TRIGGER trg_ship_cost BEFORE INSERT OR UPDATE OR DELETE ON shipment_cost
  FOR EACH ROW EXECUTE FUNCTION guard_doc_child();
COMMIT;
