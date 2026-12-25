#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""تهيئة قاعدة بيانات نظام المقاولات (PostgreSQL 15+) — تعمل أكثر من مرة بأمان.

ما تفعله:
  1. تشغيل ملفات sql/ بالترتيب، كل ملف مرة واحدة فقط (يُسجَّل في جدول bootstrap_state،
     ويُتعرَّف على قاعدة مهيأة مسبقًا من وجود جداولها فلا يُعاد تشغيلها).
  2. إنشاء حساب قاعدة البيانات المقيّد erp_api وضبط كلمة مروره (ERP_API_PASSWORD)
     ومنحه الصلاحيات. لو الحساب لا يملك صلاحية إنشاء الأدوار، يُكمل باقي الإعداد
     ويشغّل التطبيق بحساب المالك مع تحذير واضح.
  3. إنشاء مستخدم أول بدور admin من ADMIN_USERNAME / ADMIN_PASSWORD، أو إعادة تعيين
     كلمة مروره عند ADMIN_PASSWORD_RESET=1.
  4. إضافة فترة مالية للسنة الحالية والسنة التالية لو غير موجودة.
  5. التحقق فعليًا من صلاحيات حساب التطبيق، وطباعة DSN الذي يعمل به التطبيق.

المتغيرات:
  DATABASE_URL            اتصال حساب المالك (Render يضبطه تلقائيًا من قاعدة البيانات).
  ADMIN_DATABASE_URL      بديل اختياري لاتصال المالك.
  ERP_API_PASSWORD        كلمة مرور erp_api. بدونها يعمل التطبيق بحساب المالك.
  ADMIN_USERNAME          افتراضي: admin
  ADMIN_PASSWORD          كلمة مرور المدير. لو غير موجودة تُولَّد وتُطبع مرة واحدة.
  ADMIN_PASSWORD_RESET    =1 لإعادة تعيين كلمة مرور المدير عند كل تشغيل.
  FISCAL_YEAR             افتراضي: السنة الحالية (تُضاف هي والسنة التالية).
  BOOTSTRAP_ATTEMPTS / BOOTSTRAP_RETRY_DELAY   يقرأهما serve.py فقط.
"""
from __future__ import annotations

import os
import secrets
import shlex
import sys
import time
from datetime import date
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo

HERE = Path(__file__).resolve().parent
SQL_DIR = HERE / "sql"
API_ROLE = "erp_api"
LOCK_KEY = 4400231001  # قفل استشاري ثابت: يمنع تشغيل نسختين من التهيئة معًا

# (اسم الملف، استعلام يثبت أن الملف طُبّق فعلًا، وصف عربي)
STEPS = [
    ("contracting_erp_core.sql", "SELECT to_regclass('public.account') IS NOT NULL",
     "الجداول الأساسية وشجرة الحسابات"),
    ("manufacturing_posting.sql", "SELECT to_regclass('public.bom') IS NOT NULL",
     "التصنيع والترحيل وقيود اليومية"),
    ("contracts_tashwinat.sql", "SELECT to_regclass('public.contract_checklist') IS NOT NULL",
     "مراجعة العقود والتشوينات"),
    ("purchasing_users.sql", "SELECT to_regclass('public.app_user') IS NOT NULL",
     "المشتريات والمستخدمين والصلاحيات"),
    ("backend_setup.sql", "SELECT to_regprocedure('public.app_username()') IS NOT NULL",
     "سجل التدقيق وحساب erp_api"),
    ("phase1_accounting.sql", "SELECT to_regprocedure('public.post_jv(bigint)') IS NOT NULL",
     "المرحلة 1: قيود يدوية وسندات قبض/صرف وتقارير الميزان والقوائم"),
]

ROLE_GRANTS = """
GRANT USAGE ON SCHEMA public TO erp_api;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO erp_api;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO erp_api;
GRANT INSERT, UPDATE ON document, document_line, contract_review, journal_entry, journal_line,
      stock_balance, work_order, shipment TO erp_api;
GRANT UPDATE (contract_status) ON project TO erp_api;
GRANT INSERT, UPDATE ON party, project, item, warehouse TO erp_api;
"""

PRIVILEGE_CHECKS = """
SELECT has_table_privilege(current_user, 'public.document', 'INSERT')        AS document_insert,
       has_table_privilege(current_user, 'public.document_line', 'INSERT')   AS line_insert,
       has_table_privilege(current_user, 'public.journal_entry', 'INSERT')   AS entry_insert,
       has_table_privilege(current_user, 'public.vw_project_pnl', 'SELECT')  AS pnl_select
"""


class BootstrapError(RuntimeError):
    """خطأ يوقف التهيئة برسالة عربية واضحة."""


def log(message: str) -> None:
    print(message, flush=True)


def env(name: str, default: str | None = None) -> str | None:
    value = os.environ.get(name)
    return value if value not in (None, "") else default


def error_text(exc: Exception) -> str:
    diag = getattr(exc, "diag", None)
    primary = getattr(diag, "message_primary", None)
    return primary or str(exc).strip().splitlines()[0]


HINTS = (
    ("pgcrypto",
     "\n  الحل: امتداد pgcrypto غير متاح أو يحتاج صلاحية أعلى. على Render هو متاح لحساب مالك "
     "القاعدة. أنشئه يدويًا بحساب أعلى صلاحية: CREATE EXTENSION pgcrypto;"),
    ("permission denied",
     "\n  الحل: الحساب المستخدم في DATABASE_URL لا يملك الصلاحية الكافية. استخدم اتصال حساب "
     "مالك القاعدة (Render يوفره في Connection String)."),
    ("already exists",
     "\n  الحل: القاعدة مهيأة جزئيًا. أعد تشغيل bootstrap؛ الملفات المطبقة تُتخطى تلقائيًا."),
)


def hint_for(exc: Exception) -> str:
    text = str(exc).lower()
    for needle, hint in HINTS:
        if needle in text:
            return hint
    return ""


def safe_rollback(conn: psycopg.Connection) -> None:
    """يغلق أي معاملة مفتوحة/فاشلة حتى يبقى الاتصال صالحًا للاستخدام."""
    try:
        conn.execute("ROLLBACK")
    except psycopg.Error:
        pass


def connect(dsn: str, attempts: int = 6, delay: float = 5.0) -> psycopg.Connection:
    """اتصال بالقاعدة مع إعادة محاولة (القاعدة المستضافة تحتاج وقتًا لتجهز)."""
    last: Exception | None = None
    for attempt in range(1, attempts + 1):
        try:
            return psycopg.connect(dsn, autocommit=True, connect_timeout=15)
        except psycopg.OperationalError as exc:
            last = exc
            log(f"[db] محاولة الاتصال {attempt}/{attempts} لم تنجح: {error_text(exc)}")
            if attempt < attempts:
                time.sleep(delay)
    raise BootstrapError(f"تعذّر الاتصال بقاعدة البيانات: {error_text(last) if last else 'سبب غير معروف'}")


def ensure_state_table(conn: psycopg.Connection) -> None:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS bootstrap_state (
          step       text PRIMARY KEY,
          applied_at timestamptz NOT NULL DEFAULT now(),
          note       text
        )""")


def mark_step(conn: psycopg.Connection, step: str, note: str) -> None:
    conn.execute(
        "INSERT INTO bootstrap_state(step, note) VALUES (%s, %s) "
        "ON CONFLICT (step) DO UPDATE SET note = excluded.note",
        [step, note],
    )


def run_sql_steps(conn: psycopg.Connection) -> tuple[list[str], list[str]]:
    applied: list[str] = []
    skipped: list[str] = []
    for name, sentinel, label in STEPS:
        path = SQL_DIR / name
        if not path.exists():
            raise BootstrapError(f"ملف SQL مفقود: {path}")
        if conn.execute("SELECT 1 FROM bootstrap_state WHERE step = %s", [name]).fetchone():
            skipped.append(name)
            continue
        if conn.execute(sentinel).fetchone()[0]:
            mark_step(conn, name, "موجود مسبقًا — سُجّل بدون تشغيل")
            log(f"[sql] {name}: موجود في القاعدة مسبقًا — تخطٍّ")
            skipped.append(name)
            continue
        log(f"[sql] تشغيل {name} — {label}")
        try:
            conn.execute(path.read_text(encoding="utf-8"))
        except psycopg.Error as exc:
            safe_rollback(conn)  # ملف SQL يبدأ معاملة بنفسه؛ ننظّف الحالة قبل الرسالة
            raise BootstrapError(f"فشل تشغيل {name}: {error_text(exc)}{hint_for(exc)}")
        mark_step(conn, name, "applied")
        applied.append(name)
    return applied, skipped


MASTER_DATA_SQL = SQL_DIR / "master_data.sql"


def ensure_master_data(conn: psycopg.Connection) -> str:
    """يطبّق sql/master_data.sql في كل تشغيل (idempotent) حتى تصل الأعمدة لقاعدة قائمة أيضًا."""
    if not MASTER_DATA_SQL.exists():
        return "ملف sql/master_data.sql غير موجود — لم تُطبَّق أعمدة البيانات الأساسية"
    try:
        conn.execute(MASTER_DATA_SQL.read_text(encoding="utf-8"))
    except psycopg.Error as exc:
        safe_rollback(conn)
        raise BootstrapError(f"فشل تطبيق ترقية البيانات الأساسية: {error_text(exc)}{hint_for(exc)}")
    return "أعمدة البيانات الأساسية مطبقة"


def role_exists(conn: psycopg.Connection) -> bool:
    return conn.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", [API_ROLE]).fetchone() is not None


def ensure_api_role(conn: psycopg.Connection) -> tuple[bool, str]:
    """ينشئ erp_api إن أمكن ويضبط كلمة مروره. يرجع (هل الحساب صالح للاستخدام، ملاحظة)."""
    if not role_exists(conn):
        try:
            conn.execute(sql.SQL("CREATE ROLE {} LOGIN").format(sql.Identifier(API_ROLE)))
            log(f"[role] أُنشئ الدور {API_ROLE}")
        except psycopg.Error as exc:
            return False, (f"تعذّر إنشاء الدور {API_ROLE} (صلاحية CREATEROLE غير متاحة: "
                           f"{error_text(exc)}). سيعمل التطبيق بحساب المالك.")
    password = env("ERP_API_PASSWORD")
    if not password:
        return False, (f"ERP_API_PASSWORD غير مضبوط، لذلك لا تُضبط كلمة مرور {API_ROLE} "
                       "ويعمل التطبيق بحساب المالك.")
    try:
        conn.execute(sql.SQL("ALTER ROLE {} WITH LOGIN PASSWORD {}")
                     .format(sql.Identifier(API_ROLE), sql.Literal(password)))
    except psycopg.Error as exc:
        return False, f"تعذّر ضبط كلمة مرور {API_ROLE}: {error_text(exc)}. سيعمل التطبيق بحساب المالك."
    try:
        conn.execute(ROLE_GRANTS)
    except psycopg.Error as exc:
        return False, f"تعذّر منح صلاحيات {API_ROLE}: {error_text(exc)}"
    return True, f"حساب {API_ROLE} جاهز بكلمة مروره وصلاحياته"


def ensure_admin(conn: psycopg.Connection) -> str:
    username = env("ADMIN_USERNAME", "admin")
    password = env("ADMIN_PASSWORD")
    reset = str(env("ADMIN_PASSWORD_RESET", "0")).lower() in ("1", "true", "yes", "on")
    generated = False
    if not password:
        password = secrets.token_urlsafe(18)
        generated = True
    row = conn.execute("SELECT id FROM app_user WHERE username = %s", [username]).fetchone()
    if row is None:
        conn.execute(
            "INSERT INTO app_user(username, password_hash, role) "
            "VALUES (%s, crypt(%s, gen_salt('bf', 12)), 'admin')",
            [username, password],
        )
        note = f"أُنشئ المستخدم «{username}» بدور admin"
        if generated:
            note += f" — كلمة المرور المولّدة (تُطبع مرة واحدة، احفظها الآن): {password}"
        return note
    if reset:
        conn.execute(
            "UPDATE app_user SET password_hash = crypt(%s, gen_salt('bf', 12)), "
            "role = 'admin', is_active = true WHERE username = %s",
            [password, username],
        )
        return f"أُعيد تعيين كلمة مرور «{username}» من ADMIN_PASSWORD (ADMIN_PASSWORD_RESET=1)"
    return (f"المستخدم «{username}» موجود — لم تُغيَّر كلمة المرور. "
            "لتغييرها: اضبط ADMIN_PASSWORD و ADMIN_PASSWORD_RESET=1 ثم أعد النشر.")


def ensure_periods(conn: psycopg.Connection) -> tuple[list[int], list[int]]:
    forced = env("FISCAL_YEAR")
    base = int(forced) if forced and str(forced).isdigit() else date.today().year
    years = [base, base + 1]
    added: list[int] = []
    for year in years:
        start, end = date(year, 1, 1), date(year, 12, 31)
        row = conn.execute(
            "INSERT INTO fiscal_period(start_date, end_date) "
            "SELECT %s, %s WHERE NOT EXISTS ("
            "  SELECT 1 FROM fiscal_period "
            "   WHERE daterange(start_date, end_date, '[]') && daterange(%s::date, %s::date, '[]')) "
            "RETURNING id",
            [start, end, start, end],
        ).fetchone()
        if row:
            added.append(year)
    return years, added


DEMO_USERS = [("fm", "finance_mgr"), ("acc", "accountant"), ("eng", "site_eng"),
              ("leg", "legal"), ("tax", "tax")]
DEMO_REVIEWS = [("financial", "fm"), ("technical", "eng"), ("legal", "leg"), ("tax", "tax")]


def seed_demo(conn: psycopg.Connection) -> str | None:
    """بيانات تجربة اختيارية (SEED_DEMO=1): عميل ومشروع معتمد ومستخدم لكل دور.

    الغرض أن تُجرَّب دورة كاملة (مستخلص ← اعتماد ← ترحيل) بعد النشر مباشرة،
    بدون شاشات إدخال بيانات أساسية. لا تعمل شيئًا لو كان المشروع P001 موجودًا.
    """
    if str(env("SEED_DEMO", "0")).lower() not in ("1", "true", "yes", "on"):
        return None
    if conn.execute("SELECT 1 FROM project WHERE code = 'P001'").fetchone():
        return "بيانات التجربة موجودة مسبقًا — لم يُضف شيء"

    password = env("SEED_PASSWORD") or env("ADMIN_PASSWORD")
    if not password:
        return "SEED_DEMO=1 لكن SEED_PASSWORD و ADMIN_PASSWORD غير مضبوطين — تخطي بيانات التجربة"
    for username, role in DEMO_USERS:
        conn.execute(
            "INSERT INTO app_user(username, password_hash, role) "
            "SELECT %s, crypt(%s, gen_salt('bf', 12)), %s "
            "WHERE NOT EXISTS (SELECT 1 FROM app_user WHERE username = %s)",
            [username, password, role, username])

    conn.execute("INSERT INTO party(kind, name) VALUES ('client', 'عميل تجريبي')")
    conn.execute(
        "INSERT INTO project(code, name, client_id, contract_value, contract_date, vat_regime, tashwin_pct) "
        "VALUES ('P001', 'مشروع تجريبي', 1, 1000000, current_date - 60, 'standard_14', 10)")
    project_id = conn.execute("SELECT id FROM project WHERE code = 'P001'").fetchone()[0]
    conn.execute("INSERT INTO cost_code(project_id, code, name, budget) VALUES (%s, 'C01', 'خامات', 200000)",
                 [project_id])
    conn.execute("INSERT INTO warehouse(name) VALUES ('المخزن الرئيسي')")
    conn.execute("INSERT INTO item(code, name, uom) VALUES ('CU22', 'ماسورة نحاس 22 مم', 'متر'), "
                 "('OUT-O2', 'مخرج أكسجين', 'عدد')")

    for dept, username in DEMO_REVIEWS:
        user_id = conn.execute("SELECT id FROM app_user WHERE username = %s", [username]).fetchone()[0]
        conn.execute("SELECT set_config('app.user_id', %s, false)", [str(user_id)])
        conn.execute(
            "INSERT INTO contract_review(project_id, item_code, result, risk, notes) "
            "SELECT %s, c.code, 'accepted', 'low', 'مراجعة تجربة' "
            "FROM contract_checklist c WHERE c.dept = %s "
            "ON CONFLICT (project_id, item_code) DO NOTHING",
            [project_id, dept])

    finance_id = conn.execute("SELECT id FROM app_user WHERE username = 'fm'").fetchone()[0]
    conn.execute("SELECT set_config('app.user_id', %s, false)", [str(finance_id)])
    conn.execute("UPDATE project SET contract_status = 'approved' WHERE id = %s", [project_id])
    conn.execute("SELECT set_config('app.user_id', '', false)")
    return (f"بيانات تجربة: مشروع P001 معتمد + مستخدمون ({'، '.join(u for u, _ in DEMO_USERS)}) "
            "بكلمة مرور SEED_PASSWORD")


def ensure_backup_role(conn: psycopg.Connection) -> str | None:
    """حساب قراءة فقط للنسخ الاحتياطي (erp_backup) عند ضبط BACKUP_PASSWORD."""
    password = env("BACKUP_PASSWORD")
    if not password:
        return None
    if not conn.execute("SELECT 1 FROM pg_roles WHERE rolname = 'erp_backup'").fetchone():
        try:
            conn.execute("CREATE ROLE erp_backup LOGIN")
        except psycopg.Error as exc:
            return f"تعذّر إنشاء erp_backup: {error_text(exc)} — استخدم اتصال المالك في النسخ الاحتياطي"
    try:
        conn.execute(sql.SQL("ALTER ROLE erp_backup WITH LOGIN PASSWORD {}").format(sql.Literal(password)))
    except psycopg.Error as exc:
        return f"تعذّر ضبط كلمة مرور erp_backup: {error_text(exc)}"
    try:
        conn.execute("GRANT pg_read_all_data TO erp_backup")
        mode = "pg_read_all_data"
    except psycopg.Error:
        safe_rollback(conn)
        try:
            conn.execute("GRANT USAGE ON SCHEMA public TO erp_backup")
            conn.execute("GRANT SELECT ON ALL TABLES IN SCHEMA public TO erp_backup")
            conn.execute("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO erp_backup")
            mode = "SELECT على جداول public (pg_read_all_data يحتاج صلاحية أعلى)"
        except psycopg.Error as exc:
            return f"تعذّر منح erp_backup صلاحية القراءة: {error_text(exc)}"
    return f"حساب erp_backup جاهز للنسخ الاحتياطي ({mode})"


def app_dsn_for(owner_dsn: str) -> str:
    params = conninfo_to_dict(owner_dsn)
    params["user"] = API_ROLE
    params["password"] = env("ERP_API_PASSWORD")
    params.pop("passfile", None)
    return make_conninfo(**params)


def verify_app_connection(dsn: str) -> tuple[bool, str]:
    """يفتح اتصالًا حقيقيًا بحساب التطبيق ويتأكد أن الصلاحيات التي يحتاجها موجودة."""
    try:
        with psycopg.connect(dsn, connect_timeout=15) as conn:
            conn.execute("SELECT count(*) FROM app_user").fetchone()
            row = conn.execute(PRIVILEGE_CHECKS).fetchone()
    except psycopg.Error as exc:
        return False, f"الاتصال بحساب التطبيق فشل: {error_text(exc)}"
    names = ["إدراج مستند", "إدراج بنود", "إدراج قيود", "قراءة تقرير الأرباح"]
    missing = [name for name, ok in zip(names, row) if not ok]
    if missing:
        return False, "ناقص صلاحيات: " + "، ".join(missing)
    return True, "الاتصال والصلاحيات سليمة"


def run_bootstrap() -> str:
    """ينفّذ كل خطوات التهيئة ويرجع DSN الذي يعمل به التطبيق."""
    owner = env("ADMIN_DATABASE_URL") or env("DATABASE_URL")
    if not owner:
        raise BootstrapError("DATABASE_URL غير مضبوط. اضبطه على اتصال حساب مالك قاعدة البيانات.")

    secret = env("JWT_SECRET")
    if not secret or len(secret) < 32:
        log("[تحذير] JWT_SECRET غير مضبوط أو أقصر من 32 حرفًا — التطبيق سيرفض العمل. "
            "Render يولّده تلقائيًا من render.yaml.")

    log("[db] الاتصال بقاعدة البيانات...")
    with connect(owner) as conn:
        conn.execute("SELECT pg_advisory_lock(%s)", [LOCK_KEY])
        try:
            ensure_state_table(conn)
            applied, skipped = run_sql_steps(conn)
            master_note = ensure_master_data(conn)
            role_ok, role_note = ensure_api_role(conn)
            admin_note = ensure_admin(conn)
            years, added = ensure_periods(conn)
            backup_note = ensure_backup_role(conn)
            seed_note = seed_demo(conn)
        finally:
            safe_rollback(conn)
            try:
                conn.execute("SELECT pg_advisory_unlock(%s)", [LOCK_KEY])
            except psycopg.Error:
                pass  # القفل يُحرَّر تلقائيًا عند إغلاق الاتصال

    app_dsn, used_role = owner, "حساب المالك"
    if role_ok:
        candidate = app_dsn_for(owner)
        ok, detail = verify_app_connection(candidate)
        if ok:
            app_dsn, used_role = candidate, f"حساب {API_ROLE}"
            role_note = f"{role_note} — {detail}"
        else:
            role_note = f"{role_note} — لكن {detail}. سيعمل التطبيق بحساب المالك."
    else:
        log(f"[تنازل] {role_note}")

    log("")
    log("================ ملخص التهيئة ================")
    log(f"ملفات SQL طُبّقت الآن : {', '.join(applied) if applied else 'لا شيء (كلها مطبقة)'}")
    log(f"ملفات SQL تخطّيت      : {', '.join(skipped) if skipped else 'لا شيء'}")
    log(f"حساب قاعدة التطبيق    : {role_note}")
    log(f"مستخدم الإدارة        : {admin_note}")
    log(f"الفترات المالية       : {', '.join(map(str, years))}"
        + (f" (أُضيفت: {', '.join(map(str, added))})" if added else " (كلها موجودة)"))
    log(f"البيانات الأساسية     : {master_note}")
    if backup_note:
        log(f"حساب النسخ الاحتياطي  : {backup_note}")
    if seed_note:
        log(f"بيانات التجربة        : {seed_note}")
    log(f"اتصال التطبيق         : {used_role}")
    log("=============================================")
    return app_dsn


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    dsn_out = None
    if "--dsn-out" in args:
        index = args.index("--dsn-out")
        if index + 1 >= len(args):
            log("--dsn-out يحتاج مسار ملف")
            return 2
        dsn_out = args[index + 1]
    try:
        dsn = run_bootstrap()
    except BootstrapError as exc:
        log(f"\n[فشل] {exc}")
        return 1
    if dsn_out:
        Path(dsn_out).write_text(f"DATABASE_URL={shlex.quote(dsn)}\n", encoding="utf-8")
        log(f"[dsn] كُتب في {dsn_out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
