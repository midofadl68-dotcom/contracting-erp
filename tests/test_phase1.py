#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""اختبارات المرحلة 1 على PostgreSQL حقيقي (نجاح وفشل لكل بند).

  PG_ADMIN_DSN   اتصال حساب مالك القاعدة (افتراضي: postgresql://postgres@/postgres?host=/tmp&port=5433)
  PG_TEST_DB     اسم قاعدة الاختبار (افتراضي erp_phase1_test؛ تُنشأ من جديد في كل تشغيل)
  python tests/test_phase1.py

الخطوات: إنشاء قاعدة فاضية ← bootstrap.py (نفس مسار النشر: كل ملفات SQL + erp_api + المدير
+ الفترات) ← التطبيق نفسه (app:app) عبر TestClient متصلاً بحساب erp_api المقيّد.
"""
from __future__ import annotations

import contextlib
import io
import os
import sys
from decimal import Decimal
from pathlib import Path

import psycopg
from psycopg.conninfo import conninfo_to_dict, make_conninfo

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

ADMIN_DSN = os.environ.get("PG_ADMIN_DSN", "postgresql://postgres@/postgres?host=/tmp&port=5433")
TEST_DB = os.environ.get("PG_TEST_DB", "erp_phase1_test")
JWT_SECRET = "0123456789abcdef0123456789abcdef"
ADMIN_PASSWORD = "AdminPass123!"
API_PASSWORD = "ApiPass123!"

passed = 0
failed = 0
failures: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> bool:
    global passed, failed
    if cond:
        passed += 1
        print(f"  PASS  {name}" + (f"  [{detail}]" if detail else ""))
    else:
        failed += 1
        failures.append(name)
        print(f"  FAIL  {name}  [{detail}]")
    return cond


def eq(name: str, got, want, detail: str = "") -> bool:
    ok = got == want
    return check(name, ok, f"{got} == {want}" if ok else f"got {got!r}, want {want!r} {detail}")


def section(title: str) -> None:
    print(f"\n== {title}")


def owner_dsn(db: str) -> str:
    params = conninfo_to_dict(ADMIN_DSN)
    params["dbname"] = db
    return make_conninfo(**params)


OWNER = owner_dsn(TEST_DB)


@contextlib.contextmanager
def tx(user: str | None = None, dsn: str | None = None):
    """معاملة واحدة؛ تضبط app.user_id لو حُدد المستخدم (كما يفعل الـAPI)."""
    conn = psycopg.connect(dsn or OWNER, autocommit=False)
    try:
        if user:
            uid = conn.execute("SELECT id FROM app_user WHERE username=%s", [user]).fetchone()[0]
            conn.execute("SELECT set_config('app.user_id', %s, true)", [str(uid)])
        yield conn
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.close()


def expect_error(name: str, sql: str, params: list, contains: str, user: str | None = "acc") -> None:
    """يتوقع فشل الأمر برسالة عربية تحتوي النص المطلوب."""
    try:
        with tx(user) as c:
            c.execute(sql, params)
    except psycopg.Error as exc:
        msg = (exc.diag.message_primary or str(exc)).strip()
        check(name, contains in msg, msg[:110])
        return
    check(name, False, "لم يرفض الأمر")


def one(sql: str, params: list | None = None):
    with tx() as c:
        return c.execute(sql, params or []).fetchone()


def create_test_database() -> None:
    with psycopg.connect(ADMIN_DSN, autocommit=True) as c:
        c.execute(f'DROP DATABASE IF EXISTS "{TEST_DB}" WITH (FORCE)')
        c.execute(f'CREATE DATABASE "{TEST_DB}"')


def bootstrap_database() -> str:
    os.environ.update(DATABASE_URL=OWNER, JWT_SECRET=JWT_SECRET,
                      ADMIN_USERNAME="admin", ADMIN_PASSWORD=ADMIN_PASSWORD,
                      ERP_API_PASSWORD=API_PASSWORD)
    os.environ.pop("SEED_DEMO", None)
    import bootstrap
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        app_dsn = bootstrap.run_bootstrap()
    print("[bootstrap] " + " | ".join(line.strip() for line in buf.getvalue().splitlines()
                                      if line.startswith(("ملفات", "حساب", "مستخدم", "الفترات"))))
    return app_dsn


# ===== التطبيق نفسه، متصلاً بحساب erp_api كما في الإنتاج =====
create_test_database()
APP_DSN = bootstrap_database()
os.environ["DATABASE_URL"] = APP_DSN
import app as erp_app                      # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

client = TestClient(erp_app.app)


def api(method: str, path: str, token: str | None = None, **kw):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    return client.request(method, path, headers=headers, **kw)


def login(user: str, password: str) -> str:
    r = api("POST", "/login", json={"username": user, "password": password})
    assert r.status_code == 200, (user, r.status_code, r.text)
    return r.json()["token"]


TOK: dict[str, str] = {}


def new_doc(token: str, **body) -> tuple[int, object]:
    r = api("POST", "/documents", token, json=body)
    return r.status_code, (r.json().get("id") if r.status_code == 201 else r.json())


def post_doc(token: str, doc_id: int):
    return api("POST", f"/documents/{doc_id}/post", token)


def approve_doc(token: str, doc_id: int):
    return api("POST", f"/documents/{doc_id}/approve", token)


def doc_lines(doc_id: int) -> list[tuple]:
    with tx() as c:
        return c.execute("SELECT account_code, debit, credit FROM journal_line WHERE entry_id="
                         "(SELECT id FROM journal_entry WHERE document_id=%s) ORDER BY id",
                         [doc_id]).fetchall()


def doc_status(doc_id: int) -> str:
    return one("SELECT status FROM document WHERE id=%s", [doc_id])[0]


# ===== بيانات الأساس =====
section("٠) تهيئة القاعدة والمستخدمين وبيانات الأساس")
r = api("GET", "/healthz/db")
check("/healthz/db على قاعدة حقيقية", r.status_code == 200 and r.json().get("db") is True, str(r.status_code))
TOK["admin"] = login("admin", ADMIN_PASSWORD)
for user, role in [("fm", "finance_mgr"), ("acc", "accountant"), ("eng", "site_eng"),
                   ("leg", "legal"), ("tax", "tax")]:
    r = api("POST", "/admin/users", TOK["admin"],
            json={"username": user, "password": f"Passw0rd!{user}", "role": role})
    check(f"مستخدم {user} ({role})", r.status_code == 201, str(r.status_code))
    TOK[user] = login(user, f"Passw0rd!{user}")

with tx() as c:
    CLIENT = c.execute("INSERT INTO party(kind,name) VALUES ('client','شركة عميل') RETURNING id").fetchone()[0]
    SUPPLIER = c.execute("INSERT INTO party(kind,name) VALUES ('supplier','مورد محلي') RETURNING id").fetchone()[0]
    SUBCON = c.execute("INSERT INTO party(kind,name) VALUES ('subcontractor','مقاول باطن') RETURNING id").fetchone()[0]
    P1 = c.execute("INSERT INTO project(code,name,client_id,contract_value,contract_date,vat_regime,retention_pct,tashwin_pct) "
                   "VALUES ('P1','مشروع أول',%s,1000000,'2026-01-10','standard_14',5,10) RETURNING id",
                   [CLIENT]).fetchone()[0]
    c.execute("INSERT INTO cost_code(project_id,code,name,budget) VALUES (%s,'C01','خامات',200000)", [P1])
    W1 = c.execute("INSERT INTO warehouse(name) VALUES ('المخزن الرئيسي') RETURNING id").fetchone()[0]
    W2 = c.execute("INSERT INTO warehouse(name,project_id) VALUES ('مخزن الموقع',%s) RETURNING id", [P1]).fetchone()[0]
    c.execute("INSERT INTO item(code,name,uom) VALUES ('CU22','ماسورة نحاس','متر'),('OUT-O2','مخرج أكسجين','عدد')")
check("بيانات الأساس (أطراف، مشروع، مخازن، أصناف)", P1 > 0 and W1 > 0 and W2 > 0)

CHECKLIST = {"F1": "fm", "F2": "fm", "F3": "fm", "F4": "fm", "F5": "fm",
             "T1": "eng", "T2": "eng", "T3": "eng", "L1": "leg", "L2": "leg", "L3": "leg", "X1": "tax"}
for code, who in CHECKLIST.items():
    r = api("PUT", f"/projects/{P1}/review", TOK[who],
            json={"item_code": code, "result": "accepted", "risk": "low"})
    assert r.status_code == 200, (code, r.status_code, r.text)
r = api("POST", f"/projects/{P1}/approve-contract", TOK["fm"])
check("اعتماد العقد بعد المراجعة الكاملة", r.status_code == 200, str(r.status_code))


def make_doc(user: str, doc_type: str, doc_no: str, doc_date: str, lines: list[dict], **head) -> int:
    """إنشاء مستند بسطوره مباشرة (لاختبارات مستوى القاعدة). أسماء الأعمدة من الاختبار نفسه."""
    cols = {"doc_type": doc_type, "doc_no": doc_no, "doc_date": doc_date, **head}
    with tx(user) as c:
        doc_id = c.execute(
            f"INSERT INTO document ({','.join(cols)}) VALUES ({','.join(['%s'] * len(cols))}) RETURNING id",
            list(cols.values())).fetchone()[0]
        for line in lines:
            row = {"document_id": doc_id, **line}
            c.execute(f"INSERT INTO document_line ({','.join(row)}) VALUES "
                      f"({','.join(['%s'] * len(row))})", list(row.values()))
    return doc_id


def approve_db(user: str, doc_id: int) -> None:
    with tx(user) as c:
        c.execute("UPDATE document SET status='approved' WHERE id=%s", [doc_id])


# ======================= أ) الصلاحيات في الـAPI + ترحيل قيد يدوي =======================
section("أ) فرض الصلاحيات في الـAPI وترحيل قيد اليومية اليدوي (البند ١ و٥)")

status, jv = new_doc(TOK["acc"], doc_type="JV", doc_no="JV-001", doc_date="2026-03-01",
                     lines=[{"account_code": "61102", "debit": "1000"},
                            {"account_code": "12101", "credit": "1000"}])
check("المحاسب ينشئ قيداً يدوياً (201)", status == 201, str(jv))

r = approve_doc(TOK["acc"], jv)
check("المحاسب لا يعتمد القيد (403)", r.status_code == 403, f"{r.status_code} {r.json().get('detail')}")
check("رسالة الرفض عربية وواضحة", "لا يملك صلاحية اعتماد" in r.text, r.json().get("detail", "")[:80])

r = post_doc(TOK["eng"], jv)
check("مهندس الموقع لا يرقّل القيد (403)", r.status_code == 403, f"{r.status_code} {r.json().get('detail')}")

r = approve_doc(TOK["fm"], jv)
check("المدير المالي يعتمد القيد (200)", r.status_code == 200, f"{r.status_code} {r.text[:80]}")
r = post_doc(TOK["fm"], jv)
check("المدير المالي يرقّل القيد (200)", r.status_code == 200, f"{r.status_code} {r.text[:120]}")
eq("حالة المستند بعد الترحيل", doc_status(jv), "posted")
lines = doc_lines(jv)
eq("سطور القيد اليدوي", lines, [("61102", Decimal("1000.00"), Decimal("0.00")),
                               ("12101", Decimal("0.00"), Decimal("1000.00"))])
with tx() as c:
    st, by = c.execute("SELECT status, posted_by FROM journal_entry WHERE document_id=%s", [jv]).fetchone()
eq("القيد مرحّل ومنسوب للمستخدم", (st, by), ("posted", "fm"))
r = post_doc(TOK["fm"], jv)
check("منع الترحيل المزدوج عبر الـAPI (409)", r.status_code == 409, str(r.status_code))

# ======================= ب) post_jv: حالات الفشل على مستوى القاعدة =======================
section("ب) post_jv: رفض غير المتوازن والترحيل المزدوج (البند ١)")

bad = make_doc("acc", "JV", "JV-BAD-1", "2026-03-02",
               [{"account_code": "61102", "debit": 1000}, {"account_code": "12101", "credit": 900}])
approve_db("fm", bad)
expect_error("قيد غير متوازن يُرفض", "SELECT post_jv(%s)", [bad], "قيد غير متوازن", user="fm")
eq("المستند المرفوض يبقى معتمداً (لا ترحيل جزئي)", doc_status(bad), "approved")
eq("لا قيد يومية للمستند المرفوض", one("SELECT count(*) FROM journal_entry WHERE document_id=%s", [bad])[0], 0)

one_line = make_doc("acc", "JV", "JV-BAD-2", "2026-03-02", [{"account_code": "61102", "debit": 500}])
approve_db("fm", one_line)
expect_error("قيد بسطر واحد يُرفض", "SELECT post_jv(%s)", [one_line], "سطرين على الأقل", user="fm")

zero = make_doc("acc", "JV", "JV-BAD-3", "2026-03-02",
                [{"account_code": "61102", "debit": 1}, {"account_code": "12101", "credit": 1}])
expect_error("سطر بلا مبلغ يُرفض عند الإدخال",
             "INSERT INTO document_line(document_id,account_code,debit,credit) VALUES (%s,'61102',0,0)",
             [zero], "مدين أو دائن", user="acc")
expect_error("سطر بمدين ودائن معاً يُرفض",
             "INSERT INTO document_line(document_id,account_code,debit,credit) VALUES (%s,'61102',100,100)",
             [zero], "مدين أو دائن", user="acc")

draft_jv = make_doc("acc", "JV", "JV-BAD-4", "2026-03-02",
                    [{"account_code": "61102", "debit": 100}, {"account_code": "12101", "credit": 100}])
expect_error("لا ترحيل قبل الاعتماد", "SELECT post_jv(%s)", [draft_jv], "غير معتمد", user="fm")

expect_error("إعادة ترحيل نفس القيد مرفوضة في القاعدة", "SELECT post_jv(%s)", [jv], "غير معتمد", user="fm")
eq("لا قيد ثانٍ لنفس المستند", one("SELECT count(*) FROM journal_entry WHERE document_id=%s", [jv])[0], 1)
head_jv = make_doc("acc", "JV", "JV-BAD-5", "2026-03-02",
                   [{"account_code": "1", "debit": 100}, {"account_code": "12101", "credit": 100}])
approve_db("fm", head_jv)
expect_error("رفض الحساب الرئيسي في القيد", "SELECT post_jv(%s)", [head_jv], "حساب رئيسي", user="fm")
proj_jv = make_doc("acc", "JV", "JV-BAD-6", "2026-03-02",
                   [{"account_code": "51103", "debit": 100}, {"account_code": "12101", "credit": 100}])
approve_db("fm", proj_jv)
expect_error("حساب التكلفة يحتاج مشروعاً وبند تكلفة", "SELECT post_jv(%s)", [proj_jv],
             "حساب رئيسي أو ينقصه المشروع", user="fm")

# ======================= ج) المستخلص (مرجع) وسندات القبض =======================
section("ج) سندات القبض مربوطة بالمستخلص (البند ٢)")

status, ipc = new_doc(TOK["acc"], doc_type="IPC", doc_no="IPC-001", doc_date="2026-04-01",
                      project_id=P1,
                      lines=[{"qty": "100", "unit_price": "500", "project_id": P1, "cost_code": "C01"}])
check("إنشاء المستخلص", status == 201, str(ipc))
r = approve_doc(TOK["fm"], ipc)
check("اعتماد المستخلص", r.status_code == 200, str(r.status_code))
r = post_doc(TOK["acc"], ipc)
check("ترحيل المستخلص (المنطق القديم كما هو)", r.status_code == 200, r.text[:120])
eq("سطور المستخلص: 4 ومدين = دائن", doc_lines(ipc),
   [("12201", Decimal("54500.00"), Decimal("0.00")),
    ("12202", Decimal("2500.00"), Decimal("0.00")),
    ("41101", Decimal("0.00"), Decimal("50000.00")),
    ("21301", Decimal("0.00"), Decimal("7000.00"))])


def receipt(no: str, amount: str, settle: int | None, party: int | None = None,
            cash: str | None = "12101", date: str = "2026-04-10") -> tuple[int, int]:
    body = {"doc_type": "RECEIPT", "doc_no": no, "doc_date": date, "party_id": party or CLIENT,
            "lines": [{"qty": "1", "unit_price": amount}]}
    if cash:
        body["cash_account"] = cash
    if settle:
        body["settle_doc_id"] = settle
    st, doc_id = new_doc(TOK["acc"], **body)
    assert st == 201, (st, doc_id)
    assert approve_doc(TOK["fm"], doc_id).status_code == 200
    return doc_id, st


rc1, _ = receipt("RC-001", "30000", ipc)
r = post_doc(TOK["acc"], rc1)
check("ترحيل سند قبض جزئي (200)", r.status_code == 200, r.text[:150])
eq("سند القبض: مدين نقدية / دائن عميل", doc_lines(rc1),
   [("12101", Decimal("30000.00"), Decimal("0.00")),
    ("12201", Decimal("0.00"), Decimal("30000.00"))])
with tx() as c:
    prj = c.execute("SELECT project_id, party_id FROM journal_line WHERE entry_id="
                    "(SELECT id FROM journal_entry WHERE document_id=%s) AND account_code='12201'",
                    [rc1]).fetchone()
eq("سند القبض مربوط بالمشروع والعميل", prj, (P1, CLIENT))

rc2, _ = receipt("RC-002", "30000", ipc)
r = post_doc(TOK["acc"], rc2)
check("رفض تحصيل أكبر من المتبقي على المستخلص", r.status_code == 400, str(r.status_code))
check("رسالة الرفض تحدد المتبقي", "أكبر من المتبقي" in r.text, r.text[:110])
eq("السند المرفوض يبقى معتمداً بلا قيد", (doc_status(rc2),
   one("SELECT count(*) FROM journal_entry WHERE document_id=%s", [rc2])[0]), ("approved", 0))

rc3, _ = receipt("RC-003", "24500", ipc)
r = post_doc(TOK["acc"], rc3)
check("تحصيل المتبقي بالكامل (200)", r.status_code == 200, r.text[:150])

rc4, _ = receipt("RC-004", "100", ipc)
r = post_doc(TOK["acc"], rc4)
check("رفض تحصيل إضافي بعد السداد الكامل", r.status_code == 400 and "أكبر من المتبقي" in r.text, r.text[:110])

rc5, _ = receipt("RC-005", "5000", None, cash=None)
r = post_doc(TOK["acc"], rc5)
check("رفض سند قبض بلا حساب نقدية", r.status_code == 400 and "حدد حساب النقدية" in r.text, r.text[:110])

rc6, _ = receipt("RC-006", "5000", None, cash="12201")
r = post_doc(TOK["acc"], rc6)
check("رفض حساب ليس نقدية/بنك", r.status_code == 400 and "حساب النقدية/البنك غير صالح" in r.text, r.text[:110])

rc7, _ = receipt("RC-007", "5000", None, party=SUPPLIER)
r = post_doc(TOK["acc"], rc7)
check("رفض سند قبض على طرف ليس عميلاً", r.status_code == 400 and "يجب أن يكون عميلاً" in r.text, r.text[:110])

status, ipc2 = new_doc(TOK["acc"], doc_type="IPC", doc_no="IPC-002", doc_date="2026-04-02", project_id=P1,
                       lines=[{"qty": "10", "unit_price": "100", "project_id": P1, "cost_code": "C01"}])
rc8, _ = receipt("RC-008", "1000", ipc2)
r = post_doc(TOK["acc"], rc8)
check("رفض التحصيل على مستخلص غير مرحّل", r.status_code == 400 and "مرحّلاً" in r.text, r.text[:110])

rc9, _ = receipt("RC-009", "2500", None, cash="12102")
r = post_doc(TOK["acc"], rc9)
check("سند قبض على الحساب (بلا مستند) يُرحّل", r.status_code == 200, r.text[:120])
eq("سند القبض العام: دائن 12201", doc_lines(rc9)[1],
   ("12201", Decimal("0.00"), Decimal("2500.00")))

# ======================= د) فاتورة المورد المحلي =======================
section("د) فاتورة المورد المحلي SUP_INV بلا شحنة (البند ٣)")


def supplier_invoice(no: str, lines: list[dict], party: int | None = None,
                     date: str = "2026-05-01", **head) -> int:
    body = {"doc_type": "SUP_INV", "doc_no": no, "doc_date": date,
            "party_id": party or SUPPLIER, "lines": lines, **head}
    st, doc_id = new_doc(TOK["acc"], **body)
    assert st == 201, (st, doc_id)
    assert approve_doc(TOK["fm"], doc_id).status_code == 200
    return doc_id


inv1 = supplier_invoice("SI-001", [
    {"qty": "10", "unit_price": "1000", "item_code": "CU22", "warehouse_id": W1, "destination": "stock"},
    {"qty": "1", "unit_price": "5000", "project_id": P1, "cost_code": "C01", "destination": "site_direct"},
])
r = post_doc(TOK["acc"], inv1)
check("ترحيل فاتورة مورد محلية (200)", r.status_code == 200, r.text[:150])
eq("قيود الفاتورة: مخزون + تكلفة + ض.ق.م مدخلات / المورد", doc_lines(inv1),
   [("12301", Decimal("10000.00"), Decimal("0.00")),
    ("51103", Decimal("5000.00"), Decimal("0.00")),
    ("12501", Decimal("2100.00"), Decimal("0.00")),
    ("21101", Decimal("0.00"), Decimal("17100.00"))])
with tx() as c:
    sb = c.execute("SELECT qty, value FROM stock_balance WHERE item_code='CU22' AND warehouse_id=%s",
                   [W1]).fetchone()
eq("رصيد المخزون تحدّث من الفاتورة", (Decimal(sb[0]), Decimal(sb[1])), (Decimal("10.000"), Decimal("10000.00")))

inv2 = supplier_invoice("SI-002", [
    {"qty": "1", "unit_price": "700", "project_id": P1, "destination": "site_direct"}])
r = post_doc(TOK["acc"], inv2)
check("رفض تكلفة مباشرة بلا بند تكلفة", r.status_code == 400 and "بند تكلفة" in r.text, r.text[:110])

inv3 = supplier_invoice("SI-003", [
    {"qty": "1", "unit_price": "700", "item_code": "CU22", "warehouse_id": W1}])
r = post_doc(TOK["acc"], inv3)
check("رفض سطر بلا وجهة", r.status_code == 400 and "حدد وجهة السطر" in r.text, r.text[:110])

inv4 = supplier_invoice("SI-004", [
    {"qty": "1", "unit_price": "700", "item_code": "CU22", "destination": "stock"}])
r = post_doc(TOK["acc"], inv4)
check("رفض سطر مخزون بلا مخزن", r.status_code == 400 and "مخزناً" in r.text, r.text[:110])

inv5 = supplier_invoice("SI-005", [{"qty": "1", "unit_price": "700",
                                    "item_code": "CU22", "warehouse_id": W1, "destination": "stock"}],
                        party=CLIENT)
r = post_doc(TOK["acc"], inv5)
check("رفض فاتورة مورد على طرف ليس مورداً", r.status_code == 400 and "يجب أن يكون مورداً" in r.text, r.text[:110])

# فاتورة شحنة استيراد: تبقى على المنطق القديم post_ship_cost
with tx() as c:
    SHIP = c.execute("INSERT INTO shipment(acid,supplier_id,currency) VALUES ('ACID-1',%s,'USD') RETURNING id",
                     [SUPPLIER]).fetchone()[0]
ship_inv = make_doc("acc", "SUP_INV", "SI-SHIP-1", "2026-05-02", [{"qty": 1, "unit_price": 0}],
                    party_id=SUPPLIER, shipment_id=SHIP)
with tx() as c:
    c.execute("INSERT INTO shipment_cost(shipment_id,document_id,cost_type,amount_egp,alloc_basis) "
              "VALUES (%s,%s,'freight',2500,'value')", [SHIP, ship_inv])
approve_db("fm", ship_inv)
r = post_doc(TOK["acc"], ship_inv)
check("فاتورة الشحنة تُرحّل بالمنطق القديم (12402 / 21101)", r.status_code == 200, r.text[:120])
eq("سطور فاتورة الشحنة", doc_lines(ship_inv),
   [("12402", Decimal("2500.00"), Decimal("0.00")), ("21101", Decimal("0.00"), Decimal("2500.00"))])

# ======================= هـ) سندات الصرف =======================
section("هـ) سندات الصرف (البند ٢)")


def payment(no: str, amount: str, settle: int | None, party: int | None = None,
            cash: str | None = "12101", contra: str | None = None, date: str = "2026-05-10") -> int:
    body = {"doc_type": "PAYMENT", "doc_no": no, "doc_date": date,
            "party_id": party or SUPPLIER, "lines": [{"qty": "1", "unit_price": amount}]}
    if cash:
        body["cash_account"] = cash
    if settle:
        body["settle_doc_id"] = settle
    if contra:
        body["contra_account"] = contra
    st, doc_id = new_doc(TOK["acc"], **body)
    assert st == 201, (st, doc_id)
    assert approve_doc(TOK["fm"], doc_id).status_code == 200
    return doc_id


pay1 = payment("PY-001", "17100", inv1)
r = post_doc(TOK["acc"], pay1)
check("ترحيل سند صرف مقابل فاتورة المورد (200)", r.status_code == 200, r.text[:150])
eq("سند الصرف: مدين المورد / دائن نقدية", doc_lines(pay1),
   [("21101", Decimal("17100.00"), Decimal("0.00")),
    ("12101", Decimal("0.00"), Decimal("17100.00"))])

pay2 = payment("PY-002", "1", inv1)
r = post_doc(TOK["acc"], pay2)
check("رفض صرف أكبر من المتبقي على الفاتورة", r.status_code == 400 and "أكبر من المتبقي" in r.text, r.text[:110])

pay3 = payment("PY-003", "5000", None, party=CLIENT)
r = post_doc(TOK["acc"], pay3)
check("رفض سند صرف على طرف ليس مورداً", r.status_code == 400 and "مورداً أو مقاول باطن" in r.text, r.text[:110])

pay4 = payment("PY-004", "5000", None, cash=None)
r = post_doc(TOK["acc"], pay4)
check("رفض سند صرف بلا حساب نقدية", r.status_code == 400 and "حدد حساب النقدية" in r.text, r.text[:110])

# التزام مقاول باطن بقيد يدوي ثم سداده (يختبر الحساب الافتراضي 21103)
status, jv2 = new_doc(TOK["acc"], doc_type="JV", doc_no="JV-002", doc_date="2026-05-05",
                      lines=[{"account_code": "51102", "debit": "5000", "project_id": P1, "cost_code": "C01"},
                             {"account_code": "21103", "credit": "5000", "party_id": SUBCON}])
check("قيد استحقاق مقاول باطن", status == 201, str(jv2))
assert approve_doc(TOK["fm"], jv2).status_code == 200
r = post_doc(TOK["fm"], jv2)
check("ترحيل قيد استحقاق المقاول", r.status_code == 200, r.text[:120])

pay5 = payment("PY-005", "5000", None, party=SUBCON)
r = post_doc(TOK["acc"], pay5)
check("سند صرف لمقاول باطن (21103 افتراضياً)", r.status_code == 200, r.text[:120])
eq("حساب المقاول الافتراضي 21103", doc_lines(pay5)[0],
   ("21103", Decimal("5000.00"), Decimal("0.00")))

# ======================= و) حماية حالة «مرحّل» =======================
section("و) منع الوصول لحالة «مرحّل» بلا دالة ترحيل (البند ٤)")

guard1 = make_doc("acc", "JV", "JV-GUARD-1", "2026-06-01",
                  [{"account_code": "61102", "debit": 200}, {"account_code": "12101", "credit": 200}])
approve_db("fm", guard1)
expect_error("تحديث الحالة إلى posted مباشرة يُرفض",
             "UPDATE document SET status='posted' WHERE id=%s", [guard1], "دالة الترحيل", user="fm")
eq("المستند بقي معتمداً", doc_status(guard1), "approved")
expect_error("إنشاء مستند مرحّل من البداية يُرفض",
             "INSERT INTO document(doc_type,doc_no,doc_date,status) VALUES ('JV','JV-GUARD-X','2026-06-01','posted')",
             [], "المستند يبدأ مسودة", user="acc")
expect_error("ترحيل قيد يومية مباشرة بلا اعتماد يُرفض", """
    DO $$ DECLARE e bigint; per int;
    BEGIN
      SELECT id INTO per FROM fiscal_period WHERE '2026-06-01' BETWEEN start_date AND end_date;
      INSERT INTO journal_entry(entry_date, period_id, document_id)
        VALUES ('2026-06-01', per, %d) RETURNING id INTO e;
      INSERT INTO journal_line(entry_id, account_code, debit, credit)
        VALUES (e, '61102', 200, 0), (e, '12101', 0, 200);
      UPDATE journal_entry SET status = 'posted' WHERE id = e;
    END $$;""" % int(guard1), [], "الترحيل بعد الاعتماد فقط", user="fm")

guard2 = make_doc("acc", "JV", "JV-GUARD-2", "2026-06-02",
                  [{"account_code": "61102", "debit": 300}, {"account_code": "12101", "credit": 300}])
guard3 = make_doc("acc", "JV", "JV-GUARD-3", "2026-06-02",
                  [{"account_code": "61102", "debit": 400}, {"account_code": "12101", "credit": 400}])
approve_db("fm", guard2)
approve_db("fm", guard3)
conn = psycopg.connect(OWNER)
try:
    uid = conn.execute("SELECT id FROM app_user WHERE username='fm'").fetchone()[0]
    conn.execute("SELECT set_config('app.user_id', %s, true)", [str(uid)])
    conn.execute("SELECT post_jv(%s)", [guard2])
    left = conn.execute("SELECT count(*) FROM posting_attestation").fetchone()[0]
    check("إثبات الترحيل يُستهلك ولا يبقى مفتوحاً", left == 0, str(left))
    try:
        conn.execute("UPDATE document SET status='posted' WHERE id=%s", [guard3])
        check("لا يمكن تعليم مستند آخر مرحّلاً في نفس المعاملة", False, "لم يرفض")
    except psycopg.Error as exc:
        msg = exc.diag.message_primary or str(exc)
        check("لا يمكن تعليم مستند آخر مرحّلاً في نفس المعاملة", "دالة الترحيل" in msg, msg[:90])
finally:
    conn.rollback()
    conn.close()

# حساب التطبيق المقيّد لا يستطيع تزوير إثبات الترحيل
conn = psycopg.connect(APP_DSN)
try:
    uid = conn.execute("SELECT id FROM app_user WHERE username='fm'").fetchone()[0]
    conn.execute("SELECT set_config('app.user_id', %s, true)", [str(uid)])
    try:
        conn.execute("INSERT INTO posting_attestation(document_id) VALUES (%s)", [guard3])
        check("حساب التطبيق لا يزوّر إثبات الترحيل", False, "نجح الإدخال!")
    except psycopg.errors.InsufficientPrivilege:
        check("حساب التطبيق لا يزوّر إثبات الترحيل", True, "permission denied")
    conn.rollback()
    try:
        conn.execute("UPDATE document SET status='posted' WHERE id=%s", [guard3])
        check("حساب التطبيق لا يعلّم مستنداً مرحّلاً مباشرة", False, "نجح التحديث!")
    except psycopg.Error as exc:
        msg = exc.diag.message_primary or str(exc)
        check("حساب التطبيق لا يعلّم مستنداً مرحّلاً مباشرة", True, msg[:70])
finally:
    conn.rollback()
    conn.close()

# ======================= ز) انحدار المنطق القديم =======================
section("ز) انحدار: أمر شراء ← استلام ← صرف مخزني ← تشوينات (لم يتغير منطقها)")

for user, role in [("proc", "procurement"), ("store", "storekeeper")]:
    r = api("POST", "/admin/users", TOK["admin"],
            json={"username": user, "password": f"Passw0rd!{user}", "role": role})
    check(f"مستخدم {user} ({role})", r.status_code == 201, str(r.status_code))
    TOK[user] = login(user, f"Passw0rd!{user}")

st, po = new_doc(TOK["proc"], doc_type="PO", doc_no="PO-001", doc_date="2026-06-10", party_id=SUPPLIER,
                 lines=[{"qty": "10", "unit_price": "100", "item_code": "CU22",
                         "warehouse_id": W1, "destination": "stock"}])
check("إنشاء أمر شراء (مشتريات)", st == 201, str(po))
r = approve_doc(TOK["fm"], po)
check("اعتماد أمر الشراء", r.status_code == 200, str(r.status_code))
po_line = one("SELECT id FROM document_line WHERE document_id=%s", [po])[0]
st, grn = new_doc(TOK["store"], doc_type="GRN", doc_no="GRN-001", doc_date="2026-06-11", party_id=SUPPLIER,
                  lines=[{"qty": "10", "unit_price": "100", "item_code": "CU22", "warehouse_id": W1,
                          "destination": "stock", "source_line": po_line}])
check("إنشاء إذن استلام (أمين مخزن)", st == 201, str(grn))
r = approve_doc(TOK["fm"], grn)
check("اعتماد إذن الاستلام", r.status_code == 200, str(r.status_code))
r = post_doc(TOK["acc"], grn)
check("ترحيل الاستلام المحلي (post_grn كما هو)", r.status_code == 200, r.text[:120])
eq("سطور الاستلام", doc_lines(grn),
   [("12301", Decimal("1000.00"), Decimal("0.00")), ("21105", Decimal("0.00"), Decimal("1000.00"))])

st, issue = new_doc(TOK["store"], doc_type="ISSUE", doc_no="IS-001", doc_date="2026-06-12",
                    project_id=P1, lines=[{"qty": "2", "unit_price": "0", "item_code": "CU22",
                                           "warehouse_id": W1, "project_id": P1, "cost_code": "C01"}])
check("إنشاء إذن صرف", st == 201, str(issue))
r = approve_doc(TOK["fm"], issue)
check("اعتماد إذن الصرف", r.status_code == 200, str(r.status_code))
r = post_doc(TOK["acc"], issue)
check("ترحيل الصرف بالمتوسط المرجح (post_issue كما هو)", r.status_code == 200, r.text[:120])
eq("سطور الصرف: 51103 / 12301 بقيمة 1100", doc_lines(issue),
   [("51103", Decimal("1100.00"), Decimal("0.00")), ("12301", Decimal("0.00"), Decimal("1100.00"))])

st, tw = new_doc(TOK["acc"], doc_type="TASHWIN", doc_no="TW-001", doc_date="2026-06-15", project_id=P1,
                 lines=[{"qty": "100", "unit_price": "500", "project_id": P1, "cost_code": "C01"}])
check("إنشاء تشوينات", st == 201, str(tw))
r = approve_doc(TOK["fm"], tw)
check("اعتماد التشوينات", r.status_code == 200, str(r.status_code))
r = post_doc(TOK["acc"], tw)
check("ترحيل التشوينات (post_tashwin كما هو)", r.status_code == 200, r.text[:120])
eq("سطور التشوينات: 12201 / 21202 / 21301", doc_lines(tw),
   [("12201", Decimal("5700.00"), Decimal("0.00")),
    ("21202", Decimal("0.00"), Decimal("5000.00")),
    ("21301", Decimal("0.00"), Decimal("700.00"))])

# ======================= ح) التقارير =======================
section("ح) ميزان المراجعة وقائمة الدخل والميزانية العمومية (البند ٦)")

P2026 = one("SELECT id FROM fiscal_period WHERE 2026 BETWEEN extract(year from start_date) "
            "AND extract(year from end_date)")[0]
P2027 = one("SELECT id FROM fiscal_period WHERE 2027 BETWEEN extract(year from start_date) "
            "AND extract(year from end_date)")[0]

with tx() as c:
    tb = c.execute("SELECT * FROM fn_trial_balance('2026-01-01','2026-12-31')").fetchall()
    tot_dr = sum(r[7] for r in tb)
    tot_cr = sum(r[8] for r in tb)
    row12201 = [r for r in tb if r[0] == "12201"][0]
check("الميزان: مجموع الأرصدة المدينة = الدائنة", tot_dr == tot_cr, f"{tot_dr} / {tot_cr}")
eq("الميزان: رصيد 12201 ختامي مدين", (row12201[7], row12201[8]), (Decimal("3200.00"), Decimal("0.00")))
with tx() as c:
    inc = c.execute("SELECT section, amount FROM fn_income_statement('2026-01-01','2026-12-31')").fetchall()
incd = dict(inc)
eq("قائمة الدخل: الإيراد", incd["revenue"], Decimal("50000.00"))
eq("قائمة الدخل: التكاليف", incd["cost"], Decimal("11100.00"))
eq("قائمة الدخل: المصروفات العمومية", incd["admin"], Decimal("1000.00"))
eq("قائمة الدخل: صافي الربح", incd["net"], Decimal("37900.00"))
with tx() as c:
    bs = c.execute("SELECT section, level, amount FROM fn_balance_sheet('2026-12-31')").fetchall()
bsd = {(s, l): a for s, l, a in bs}
diff = [a for s, l, a in bs if s == "check"][0]
eq("الميزانية: الأصول", bsd[("assets", 1)], Decimal("54100.00"))
eq("الميزانية: الالتزامات", bsd[("liabilities", 1)], Decimal("16200.00"))
eq("الميزانية: صافي ربح غير مقفل", bsd[("result", 1)], Decimal("37900.00"))
eq("الميزانية: فرق التحقق صفر", diff, Decimal("0.00"))

status, jv27 = new_doc(TOK["acc"], doc_type="JV", doc_no="JV-2027", doc_date="2027-01-15",
                       lines=[{"account_code": "61102", "debit": "500"},
                              {"account_code": "12101", "credit": "500"}])
assert approve_doc(TOK["fm"], jv27).status_code == 200
check("ترحيل قيد في 2027", post_doc(TOK["fm"], jv27).status_code == 200)
with tx() as c:
    tb27 = {r[0]: r for r in c.execute("SELECT * FROM fn_trial_balance('2027-01-01','2027-12-31')").fetchall()}
    tb26 = {r[0]: r for r in c.execute("SELECT * FROM fn_trial_balance('2026-01-01','2026-12-31')").fetchall()}
eq("فلترة الفترة: 2026 لا تتأثر بقيد 2027", tb26["12101"][7], Decimal("31400.00"))
eq("فلترة الفترة: 2027 تبدأ برصيد افتتاحي", tb27["12101"][3], Decimal("31400.00"))
eq("فلترة الفترة: حركة 2027", (tb27["12101"][5], tb27["12101"][6]), (Decimal("0.00"), Decimal("500.00")))
with tx() as c:
    net27 = c.execute("SELECT amount FROM fn_income_statement('2027-01-01','2027-12-31') "
                      "WHERE section='net'").fetchone()[0]
eq("قائمة دخل 2027: صافي -500", net27, Decimal("-500.00"))

r = api("GET", f"/reports/trial-balance?period_id={P2026}", TOK["acc"])
check("/reports/trial-balance (محاسب) 200", r.status_code == 200, str(r.status_code))
if r.status_code == 200:
    body = r.json()
    eq("الميزان عبر الـAPI: مدين = دائن",
       float(body["totals"]["closing_debit"]), float(body["totals"]["closing_credit"]))
    check("الميزان عبر الـAPI: سطور موجودة", len(body["rows"]) > 5, str(len(body["rows"])))
r = api("GET", f"/reports/income-statement?period_id={P2026}", TOK["acc"])
check("/reports/income-statement 200", r.status_code == 200, str(r.status_code))
if r.status_code == 200:
    eq("صافي الربح عبر الـAPI", float(r.json()["net_profit"]), 37900.0)
r = api("GET", f"/reports/balance-sheet?period_id={P2026}", TOK["fm"])
check("/reports/balance-sheet 200", r.status_code == 200, str(r.status_code))
if r.status_code == 200:
    t = r.json()["totals"]
    eq("الميزانية عبر الـAPI: الأصول", float(t["assets"]), 54100.0)
    eq("الميزانية عبر الـAPI: فرق صفر", float(t["difference"]), 0.0)
r = api("GET", "/reports/trial-balance?date_from=2026-01-01&date_to=2026-12-31", TOK["acc"])
check("الميزان بمدى تواريخ مخصص 200", r.status_code == 200, str(r.status_code))
r = api("GET", "/reports/trial-balance", TOK["eng"])
check("مهندس الموقع لا يرى التقارير المالية (403)", r.status_code == 403, str(r.status_code))
r = api("GET", "/reports/periods", TOK["acc"])
check("/reports/periods يعرض الفترات", r.status_code == 200 and len(r.json()) >= 2,
      str(r.status_code))

# ======================= ط) ترقية idempotent =======================
section("ط) الترقية idempotent على قاعدة قائمة (البند ٨)")
before_docs = one("SELECT count(*) FROM document")[0]
before_lines = one("SELECT count(*) FROM journal_line")[0]
sql_text = (ROOT / "sql" / "phase1_accounting.sql").read_text(encoding="utf-8")
for i in (1, 2):
    try:
        with psycopg.connect(OWNER, autocommit=True) as c:
            c.execute(sql_text)
        check(f"إعادة تشغيل الترقية ({i}) بلا خطأ", True)
    except psycopg.Error as exc:
        check(f"إعادة تشغيل الترقية ({i}) بلا خطأ", False, (exc.diag.message_primary or str(exc))[:110])
eq("لا فقد بيانات: عدد المستندات كما هو", one("SELECT count(*) FROM document")[0], before_docs)
eq("لا فقد بيانات: سطور القيود كما هي", one("SELECT count(*) FROM journal_line")[0], before_lines)
eq("سطر واحد في schema_version", one("SELECT count(*) FROM schema_version WHERE version='2026.12.25-phase1'")[0], 1)
with tx() as c:
    fns = c.execute("SELECT to_regprocedure('public.post_jv(bigint)'), to_regprocedure('public.post_receipt(bigint)'), "
                    "to_regprocedure('public.post_payment(bigint)'), to_regprocedure('public.post_local_invoice(bigint)'), "
                    "to_regprocedure('public.post_supplier_invoice(bigint)'), "
                    "to_regprocedure('public.fn_trial_balance(date,date)'), "
                    "to_regprocedure('public.fn_income_statement(date,date)'), "
                    "to_regprocedure('public.fn_balance_sheet(date)')").fetchone()
check("كل الدوال الجديدة موجودة", all(x is not None for x in fns), str(fns))
with tx() as c:
    cols = c.execute("SELECT count(*) FROM information_schema.columns WHERE table_name='document' "
                     "AND column_name IN ('cash_account','contra_account','settle_doc_id')").fetchone()[0]
    lcols = c.execute("SELECT count(*) FROM information_schema.columns WHERE table_name='document_line' "
                      "AND column_name IN ('account_code','debit','credit','party_id')").fetchone()[0]
eq("أعمدة المستند الجديدة", cols, 3)
eq("أعمدة السطور الجديدة", lcols, 4)

# ======================= الملخص =======================
print("\n" + "=" * 60)
print(f"النتيجة: {passed} ناجح، {failed} فاشل")
if failures:
    print("الفاشل: " + "، ".join(failures))
print("=" * 60)
sys.exit(1 if failed else 0)
