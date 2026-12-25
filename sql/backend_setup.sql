-- يُشغّل بعد purchasing_users.sql بحساب مالك القاعدة
--
-- نسخة معدّلة للنشر المستضاف (Render أو أي Postgres مُدار). الفروق عن الأصل:
--   1) صارت تعمل أكثر من مرة: CREATE OR REPLACE للدوال، ADD COLUMN IF NOT EXISTS،
--      DROP TRIGGER IF EXISTS قبل كل CREATE TRIGGER.
--   2) CREATE ROLE erp_api لم يعد يُسقط الملف كله لو الحساب لا يملك CREATEROLE
--      (Render يمنح حساب القاعدة ملكية القاعدة لكن ليس بالضرورة صلاحية إنشاء أدوار).
--      لو تعذّر إنشاء الدور، يُسجّل NOTICE ويُكمل باقي الإعداد، والتطبيق يعمل بحساب المالك.
--   3) GRANT احتياطي على الـ SEQUENCES: أعمدة IDENTITY الحالية لا تحتاج USAGE
--      (تحققت عمليًا)، لكن أي عمود serial يُضاف لاحقًا سيحتاجه.
--   4) دالة create_app_user لإضافة مستخدمين من داخل التطبيق بصلاحية المدير،
--      حتى لا تحتاج Shell على الاستضافة.
BEGIN;
CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- سجل التدقيق باسم مستخدم البرنامج وليس حساب قاعدة البيانات
CREATE OR REPLACE FUNCTION app_username() RETURNS text LANGUAGE sql STABLE AS $$
  SELECT coalesce((SELECT username FROM app_user
    WHERE id = nullif(current_setting('app.user_id', true), '')::int), current_user::text)
$$;
ALTER TABLE journal_entry ALTER created_by SET DEFAULT app_username();
ALTER TABLE contract_review ALTER reviewed_by SET DEFAULT app_username();
ALTER TABLE document ADD COLUMN IF NOT EXISTS approved_by text, ADD COLUMN IF NOT EXISTS posted_by text;
CREATE OR REPLACE FUNCTION stamp_entry() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.status = 'posted' THEN NEW.posted_by := app_username(); END IF;
  RETURN NEW;
END $$;
DROP TRIGGER IF EXISTS trg_entry_user ON journal_entry;
CREATE TRIGGER trg_entry_user BEFORE UPDATE ON journal_entry FOR EACH ROW EXECUTE FUNCTION stamp_entry();
CREATE OR REPLACE FUNCTION stamp_doc() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.status = 'approved' AND OLD.status <> 'approved' THEN NEW.approved_by := app_username(); END IF;
  IF NEW.status = 'posted' THEN NEW.posted_by := app_username(); END IF;
  RETURN NEW;
END $$;
DROP TRIGGER IF EXISTS trg_stamp ON document;
CREATE TRIGGER trg_stamp BEFORE UPDATE ON document FOR EACH ROW EXECUTE FUNCTION stamp_doc();

-- حساب محدود للـ Backend (كلمة المرور يضبطها bootstrap.py من ERP_API_PASSWORD)
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'erp_api') THEN
    BEGIN
      CREATE ROLE erp_api LOGIN;
    EXCEPTION WHEN insufficient_privilege THEN
      RAISE NOTICE 'تعذّر إنشاء الدور erp_api (الحساب لا يملك CREATEROLE). سيستخدم التطبيق حساب المالك.';
    END;
  END IF;
END $$;

DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'erp_api') THEN
    EXECUTE 'GRANT USAGE ON SCHEMA public TO erp_api';
    EXECUTE 'GRANT SELECT ON ALL TABLES IN SCHEMA public TO erp_api';
    -- احتياط لأي عمود serial يُضاف لاحقًا (IDENTITY لا يحتاجها)
    EXECUTE 'GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO erp_api';
    EXECUTE 'GRANT INSERT, UPDATE ON document, document_line, contract_review, journal_entry, journal_line,
             stock_balance, work_order, shipment TO erp_api';
    EXECUTE 'GRANT UPDATE (contract_status) ON project TO erp_api';
    -- البيانات الأساسية: الإضافة والتعديل من الواجهة (شاشات العملاء والمشروعات والأصناف والمخازن)
    EXECUTE 'GRANT INSERT, UPDATE ON party, project, item, warehouse TO erp_api';
  END IF;
END $$;

-- قفل الفترة يحتاج صلاحية المالك، دون منح erp_api حق فتح الفترات
ALTER FUNCTION guard_entry() SECURITY DEFINER SET search_path = public;

-- إضافة مستخدم من داخل التطبيق: تُنفَّذ بصلاحية المالك، وتتحقق أن المستخدم الحالي مدير.
-- هكذا لا نمنح erp_api حق INSERT على app_user.
CREATE OR REPLACE FUNCTION create_app_user(p_username text, p_password text, p_role text)
RETURNS int LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
DECLARE new_id int;
BEGIN
  IF NOT EXISTS (SELECT 1 FROM app_user
                 WHERE id = nullif(current_setting('app.user_id', true), '')::int
                   AND role = 'admin' AND is_active) THEN
    RAISE EXCEPTION 'غير مصرح: إضافة المستخدمين للمدير فقط';
  END IF;
  IF length(coalesce(p_password, '')) < 8 THEN
    RAISE EXCEPTION 'كلمة المرور أقل من 8 أحرف';
  END IF;
  IF p_role NOT IN ('admin','finance_mgr','accountant','site_eng','procurement','storekeeper','legal','tax') THEN
    RAISE EXCEPTION 'دور غير معروف: %', p_role;
  END IF;
  IF EXISTS (SELECT 1 FROM app_user WHERE username = p_username) THEN
    RAISE EXCEPTION 'اسم المستخدم مستخدم بالفعل';
  END IF;
  INSERT INTO app_user(username, password_hash, role)
  VALUES (p_username, crypt(p_password, gen_salt('bf', 12)), p_role)
  RETURNING id INTO new_id;
  RETURN new_id;
END $$;
COMMIT;
