"""Backend نظام المقاولات.  تشغيل:  uvicorn app:app
المتغيرات المطلوبة: DATABASE_URL (بحساب erp_api) و JWT_SECRET (32 حرفاً على الأقل)."""
import os, time
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Literal

import jwt, psycopg
from psycopg.rows import dict_row
from fastapi import Depends, FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

DSN, SECRET = os.environ["DATABASE_URL"], os.environ["JWT_SECRET"]
if len(SECRET) < 32:
    raise RuntimeError("JWT_SECRET قصير")
app = FastAPI(title="Contracting ERP")
bearer = HTTPBearer()

def connect():
    return psycopg.connect(DSN, row_factory=dict_row)

@app.exception_handler(psycopg.Error)
def db_error(_, exc):
    # رسائل RAISE من قواعد الرقابة تظهر للمستخدم، وغيرها لا يكشف تفاصيل
    if exc.sqlstate == "P0001":
        return JSONResponse({"detail": exc.diag.message_primary}, status_code=400)
    if isinstance(exc, psycopg.errors.UniqueViolation):
        return JSONResponse({"detail": "هذه القيمة مستخدمة بالفعل (كود أو اسم مكرر)"}, status_code=409)
    if isinstance(exc, psycopg.errors.ForeignKeyViolation):
        return JSONResponse({"detail": "مرجع غير موجود — تأكد من العميل أو المشروع المختار"}, status_code=400)
    if isinstance(exc, psycopg.errors.NotNullViolation):
        return JSONResponse({"detail": "حقل مطلوب ناقص"}, status_code=400)
    if isinstance(exc, psycopg.errors.CheckViolation):
        return JSONResponse({"detail": "قيمة خارج النطاق المسموح"}, status_code=400)
    return JSONResponse({"detail": "العملية مرفوضة من قاعدة البيانات", "code": exc.sqlstate}, status_code=400)

# رسائل التحقق من المدخلات بالعربية بدل رسائل pydantic الإنجليزية
ARABIC_ERRORS = {
    "missing": "مطلوب",
    "string_too_short": "أقصر من الحد المسموح",
    "string_too_long": "أطول من الحد المسموح",
    "string_pattern_mismatch": "صيغة غير صحيحة (حروف إنجليزية وأرقام و . _ - فقط)",
    "string_type": "لازم يكون نصًا",
    "int_parsing": "لازم يكون رقمًا صحيحًا",
    "int_type": "لازم يكون رقمًا صحيحًا",
    "decimal_parsing": "لازم يكون رقمًا",
    "float_parsing": "لازم يكون رقمًا",
    "greater_than_equal": "لازم يكون صفرًا أو أكثر",
    "less_than_equal": "أكبر من الحد المسموح",
    "literal_error": "قيمة غير مسموحة",
    "date_parsing": "تاريخ غير صحيح (السنة-الشهر-اليوم)",
    "date_from_datetime_parsing": "تاريخ غير صحيح (السنة-الشهر-اليوم)",
    "json_invalid": "صيغة الطلب غير صحيحة",
    "model_attributes_type": "صيغة الطلب غير صحيحة",
}

@app.exception_handler(RequestValidationError)
def validation_error(_, exc):
    parts = []
    for err in exc.errors():
        loc = [str(x) for x in err.get("loc", ()) if x not in ("body", "query", "path")]
        field = ".".join(loc) or "الطلب"
        message = err.get("msg", "")
        if err.get("type") == "value_error" and message:
            message = message.replace("Value error, ", "")
        else:
            message = ARABIC_ERRORS.get(err.get("type"), "قيمة غير صحيحة")
        parts.append(f"{field}: {message}")
    return JSONResponse({"detail": "بيانات غير صحيحة — " + "، ".join(parts)}, status_code=422)

def session(cred: HTTPAuthorizationCredentials = Depends(bearer)):
    """اتصال داخل معاملة واحدة، مضبوط عليها المستخدم الحالي."""
    try:
        uid = int(jwt.decode(cred.credentials, SECRET, algorithms=["HS256"])["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise HTTPException(401, "سجّل الدخول من جديد")
    with connect() as db:
        user = db.execute("SELECT id, role FROM app_user WHERE id=%s AND is_active", [uid]).fetchone()
        if not user:
            raise HTTPException(401, "المستخدم موقوف")
        db.execute("SELECT set_config('app.user_id', %s, true)", [str(uid)])
        yield db, user

# scope="function" يثبّت المعاملة قبل إرسال الرد
Session = Depends(session, scope="function")

# ===== فرض الصلاحيات في الـAPI (نفس جدول role_permission الذي تفرضه القاعدة) =====
ROLE_AR = {"admin": "مدير النظام", "finance_mgr": "مدير مالي", "accountant": "محاسب",
           "site_eng": "مهندس موقع", "procurement": "مشتريات", "storekeeper": "أمين مخزن",
           "legal": "قانوني", "tax": "ضرائب"}
ACTION_AR = {"create": "إنشاء", "approve": "اعتماد", "post": "ترحيل"}
DOC_AR = {"CONTRACT": "العقود", "JV": "قيود اليومية", "RECEIPT": "سندات القبض",
          "PAYMENT": "سندات الصرف", "SUP_INV": "فواتير الموردين", "IPC": "المستخلصات"}
FIN_ROLES = ("finance_mgr", "accountant", "admin")

def require_perm(db, user, doc_type: str, action: str) -> None:
    """403 برسالة عربية واضحة لو الدور لا يملك الصلاحية. القاعدة تفرضها أيضاً في guard_perm."""
    if not db.execute("SELECT 1 FROM role_permission WHERE role=%s AND doc_type=%s AND action=%s",
                      [user["role"], doc_type, action]).fetchone():
        raise HTTPException(403, f"دورك «{ROLE_AR.get(user['role'], user['role'])}» لا يملك صلاحية "
                                 f"{ACTION_AR.get(action, action)} على {DOC_AR.get(doc_type, doc_type)}")

def require_finance(user) -> None:
    if user["role"] not in FIN_ROLES:
        raise HTTPException(403, "غير مصرح: التقارير المالية للمحاسب والمدير المالي فقط")

class Login(BaseModel):
    username: str
    password: str

@app.post("/login")
def login(body: Login):
    with connect() as db:
        u = db.execute("SELECT id, role FROM app_user WHERE username=%s AND is_active "
                       "AND password_hash = crypt(%s, password_hash)",
                       [body.username, body.password]).fetchone()
    if not u:
        raise HTTPException(401, "بيانات الدخول غير صحيحة")
    token = jwt.encode({"sub": str(u["id"]), "exp": int(time.time()) + 8 * 3600}, SECRET, "HS256")
    return {"token": token, "role": u["role"]}

class Line(BaseModel):
    qty: Decimal = Field(default=Decimal(1), gt=0)
    unit_price: Decimal = Field(default=Decimal(0), ge=0)
    item_code: str | None = None
    warehouse_id: int | None = None
    project_id: int | None = None
    cost_code: str | None = None
    destination: Literal["stock", "site_direct"] | None = None
    source_line: int | None = None
    work_order_id: int | None = None
    boq_line_id: int | None = None
    prev_pct: Decimal | None = None
    cur_pct: Decimal | None = None
    prev_qty: Decimal | None = None
    cur_qty: Decimal | None = None
    total_qty: Decimal | None = None
    tashwinat: Decimal | None = None
    # سطور القيد اليدوي (JV) فقط
    account_code: str | None = None
    debit: Decimal = Field(default=Decimal(0), ge=0)
    credit: Decimal = Field(default=Decimal(0), ge=0)
    party_id: int | None = None

class Deduction(BaseModel):
    type_code: str
    rate: Decimal = Field(default=Decimal(0))
    base_amount: Decimal = Field(default=Decimal(0))
    prev_amount: Decimal = Field(default=Decimal(0))
    cur_amount: Decimal = Field(default=Decimal(0))
    total_amount: Decimal = Field(default=Decimal(0))

class Doc(BaseModel):
    doc_type: str
    doc_no: str
    doc_date: date
    project_id: int | None = None
    party_id: int | None = None
    shipment_id: int | None = None
    # سندات القبض والصرف
    cash_account: str | None = None
    contra_account: str | None = None
    settle_doc_id: int | None = None
    lines: list[Line] = Field(min_length=1)
    deductions: list[Deduction] = Field(default_factory=list)

@app.post("/documents", status_code=201)
def create_document(d: Doc, s=Session):
    db, user = s
    require_perm(db, user, d.doc_type, "create")
    head = d.model_dump(exclude={"lines", "deductions"})
    def insert(table, row):
        sql = f"INSERT INTO {table} ({','.join(row)}) VALUES ({','.join(['%s'] * len(row))}) RETURNING id"
        return db.execute(sql, list(row.values())).fetchone()["id"]   # أسماء الأعمدة من النموذج فقط
    doc_id = insert("document", head)
    for line in d.lines:
        insert("document_line", {"document_id": doc_id, **line.model_dump()})
    for ded in d.deductions:
        insert("document_deduction", {"document_id": doc_id, **ded.model_dump()})
    return {"id": doc_id}

@app.post("/documents/{doc_id}/approve")
def approve(doc_id: int, s=Session):
    db, user = s
    row = db.execute("SELECT doc_type, status FROM document WHERE id=%s", [doc_id]).fetchone()
    if not row:
        raise HTTPException(404, "المستند غير موجود")
    require_perm(db, user, row["doc_type"], "approve")
    if not db.execute("UPDATE document SET status='approved' WHERE id=%s AND status='draft' RETURNING id",
                      [doc_id]).fetchone():
        raise HTTPException(409, "المستند ليس مسودة")
    return {"status": "approved"}

# SUP_INV: post_supplier_invoice توجّه فاتورة الشحنة إلى post_ship_cost والمحلية إلى post_local_invoice
POSTERS = {"IPC": "post_ipc", "FINAL_IPC": "post_ipc", "ISSUE": "post_issue",
           "TASHWIN": "post_tashwin", "TASHWIN_REC": "post_tashwin",
           "MFG_CONVERT": "post_conversion", "MFG_RECEIPT": "post_mfg_receipt", "GRN": "post_grn",
           "SUP_INV": "post_supplier_invoice",
           "JV": "post_jv", "RECEIPT": "post_receipt", "PAYMENT": "post_payment",
           "VARIATION": "post_variation", "PRICE_DIFF": "post_variation"}

@app.post("/documents/{doc_id}/post")
def post_document(doc_id: int, s=Session):
    db, user = s
    d = db.execute("SELECT doc_type, shipment_id, status FROM document WHERE id=%s", [doc_id]).fetchone()
    if not d:
        raise HTTPException(404, "المستند غير موجود")
    if d["doc_type"] not in POSTERS:
        raise HTTPException(400, "لا يوجد ترحيل لهذا المستند بعد")
    require_perm(db, user, d["doc_type"], "post")
    if d["status"] == "posted":
        raise HTTPException(409, "المستند مرحّل بالفعل")
    # اسم الدالة من قاموس ثابت، وليس من مدخل المستخدم
    fn = "post_import_grn" if d["doc_type"] == "GRN" and d["shipment_id"] else POSTERS[d["doc_type"]]
    db.execute(f"SELECT {fn}(%s)", [doc_id])
    return {"status": "posted"}

class Review(BaseModel):
    item_code: str
    result: Literal["accepted", "conditional", "rejected"]
    risk: Literal["low", "medium", "high"]
    notes: str | None = None

@app.put("/projects/{pid}/review")
def review(pid: int, r: Review, s=Session):
    db, _ = s
    db.execute("INSERT INTO contract_review(project_id,item_code,result,risk,notes) VALUES (%s,%s,%s,%s,%s) "
               "ON CONFLICT (project_id,item_code) DO UPDATE SET result=excluded.result, risk=excluded.risk, "
               "notes=excluded.notes, reviewed_by=app_username(), reviewed_at=now()",
               [pid, r.item_code, r.result, r.risk, r.notes])
    return {"ok": True}

@app.post("/projects/{pid}/approve-contract")
def approve_contract(pid: int, s=Session):
    db, user = s
    require_perm(db, user, "CONTRACT", "approve")
    if not db.execute("UPDATE project SET contract_status='approved' WHERE id=%s RETURNING id",
                      [pid]).fetchone():
        raise HTTPException(404, "المشروع غير موجود")
    return {"ok": True}

@app.get("/reports/pnl")
def pnl(s=Session):
    db, user = s
    if user["role"] not in ("finance_mgr", "accountant", "admin"):
        raise HTTPException(403, "غير مصرح")
    return db.execute("SELECT * FROM vw_project_pnl ORDER BY project_code").fetchall()

# ===== تقارير المرحلة 1: ميزان المراجعة وقائمة الدخل والميزانية العمومية =====
def resolve_period(db, period_id: int | None, date_from: date | None, date_to: date | None) -> dict:
    """الفترة المالية: بالمعرّف صراحةً، أو بمدى تواريخ، أو الفترة التي تشمل تاريخ اليوم."""
    if period_id is not None:
        row = db.execute("SELECT id, start_date, end_date, is_open FROM fiscal_period WHERE id=%s",
                         [period_id]).fetchone()
        if not row:
            raise HTTPException(404, "الفترة المالية غير موجودة")
        return row
    if date_from and date_to:
        if date_from > date_to:
            raise HTTPException(400, "بداية الفترة بعد نهايتها")
        row = db.execute("SELECT id, is_open FROM fiscal_period "
                         "WHERE start_date <= %s AND end_date >= %s ORDER BY start_date DESC LIMIT 1",
                         [date_from, date_from]).fetchone()
        return {"id": row["id"] if row else None, "start_date": date_from, "end_date": date_to,
                "is_open": row["is_open"] if row else None}
    row = db.execute("SELECT id, start_date, end_date, is_open FROM fiscal_period "
                     "WHERE current_date BETWEEN start_date AND end_date "
                     "ORDER BY start_date DESC LIMIT 1").fetchone()
    if not row:
        raise HTTPException(400, "لا توجد فترة مالية تشمل تاريخ اليوم؛ حدد period_id أو مدى التواريخ")
    return row

def period_json(per: dict) -> dict:
    return {"id": per.get("id"), "start_date": per["start_date"],
            "end_date": per["end_date"], "is_open": per.get("is_open")}

@app.get("/reports/periods")
def report_periods(s=Session):
    db, user = s
    require_finance(user)
    return db.execute("SELECT id, start_date, end_date, is_open FROM fiscal_period "
                      "ORDER BY start_date DESC").fetchall()

@app.get("/reports/trial-balance")
def trial_balance(period_id: int | None = None, date_from: date | None = None,
                  date_to: date | None = None, s=Session):
    """ميزان المراجعة: رصيد افتتاحي وحركة الفترة ورصيد ختامي مدين/دائن لكل حساب."""
    db, user = s
    require_finance(user)
    per = resolve_period(db, period_id, date_from, date_to)
    rows = db.execute("SELECT * FROM fn_trial_balance(%s, %s)",
                      [per["start_date"], per["end_date"]]).fetchall()
    zero = Decimal(0)
    return {"period": period_json(per), "rows": rows,
            "totals": {"period_debit": sum((r["period_debit"] for r in rows), zero),
                       "period_credit": sum((r["period_credit"] for r in rows), zero),
                       "closing_debit": sum((r["closing_debit"] for r in rows), zero),
                       "closing_credit": sum((r["closing_credit"] for r in rows), zero)}}

@app.get("/reports/income-statement")
def income_statement(period_id: int | None = None, date_from: date | None = None,
                     date_to: date | None = None, s=Session):
    """قائمة دخل مبسطة: إيراد، تكلفة، مجمل، مصروفات عمومية، صافي."""
    db, user = s
    require_finance(user)
    per = resolve_period(db, period_id, date_from, date_to)
    rows = db.execute("SELECT * FROM fn_income_statement(%s, %s)",
                      [per["start_date"], per["end_date"]]).fetchall()
    net = next((r["amount"] for r in rows if r["section"] == "net"), Decimal(0))
    return {"period": period_json(per), "lines": rows, "net_profit": net}

@app.get("/reports/balance-sheet")
def balance_sheet(period_id: int | None = None, as_of: date | None = None, s=Session):
    """ميزانية عمومية مجمعة حتى تاريخ (افتراضياً نهاية الفترة)، مع فرق تحقق = صفر."""
    db, user = s
    require_finance(user)
    per = resolve_period(db, period_id, None, None)
    as_of = as_of or per["end_date"]
    rows = db.execute("SELECT * FROM fn_balance_sheet(%s)", [as_of]).fetchall()
    zero = Decimal(0)
    def total(section: str):
        return sum((r["amount"] for r in rows if r["section"] == section and r["level"] == 1), zero)
    return {"as_of": as_of, "period": period_json(per), "rows": rows,
            "totals": {"assets": total("assets"), "liabilities": total("liabilities"),
                       "equity": total("equity"), "result": total("result"),
                       "difference": next((r["amount"] for r in rows if r["section"] == "check"), zero)}}

# ===== تطبيق الموبايل =====
@app.get("/api/lookups")
def lookups(s=Session):
    db, user = s
    return {"role": user["role"],
            "can_edit_master": user["role"] in WRITE_ROLES,
            "projects": db.execute(
                "SELECT id, name, contract_status FROM project p WHERE NOT EXISTS "
                "  (SELECT 1 FROM void_record v WHERE v.kind='project' AND v.ref_id=p.id) "
                "ORDER BY name").fetchall(),
            "items": db.execute("SELECT code, name, uom FROM item ORDER BY name").fetchall(),
            "clients": db.execute("SELECT id, name FROM party WHERE kind='client' ORDER BY name").fetchall(),
            "warehouses": db.execute("SELECT id, name FROM warehouse ORDER BY name").fetchall(),
            "inventory_accounts": db.execute(
                "SELECT code, name FROM account WHERE is_postable AND code LIKE '123%' ORDER BY code").fetchall(),
            "item_categories": [row["category"] for row in db.execute(
                "SELECT DISTINCT category FROM item WHERE category IS NOT NULL ORDER BY category").fetchall()],
            "parties": db.execute("SELECT id, kind, name FROM party ORDER BY kind, name").fetchall(),
            "cash_accounts": db.execute(
                "SELECT code, name FROM account WHERE is_postable AND code LIKE '121%' ORDER BY code").fetchall(),
            "ar_accounts": db.execute(
                "SELECT code, name FROM account WHERE is_postable AND code LIKE '122%' ORDER BY code").fetchall(),
            "ap_accounts": db.execute(
                "SELECT code, name FROM account WHERE is_postable AND code LIKE '211%' ORDER BY code").fetchall(),
            "accounts": db.execute(
                "SELECT code, name FROM account WHERE is_postable ORDER BY code").fetchall(),
            "doc_types": [row["doc_type"] for row in db.execute(
                "SELECT DISTINCT doc_type FROM role_permission WHERE role=%s AND action='create' "
                "ORDER BY doc_type", [user["role"]]).fetchall()]}

@app.get("/api/pending")
def pending(s=Session):
    db, user = s
    # المدير المالي يرى كل المسودات، وغيره يرى مستنداته فقط
    return db.execute(
        "SELECT d.id, d.doc_type, d.doc_no, d.doc_date, p.name AS project, "
        "  (SELECT string_agg(coalesce(i.name,'بند') || ' × ' || trim_scale(l.qty), '، ') "
        "     FROM document_line l LEFT JOIN item i ON i.code=l.item_code WHERE l.document_id=d.id) AS details, "
        "  (SELECT sum(qty*unit_price) FROM document_line WHERE document_id=d.id) AS total "
        "FROM document d LEFT JOIN project p ON p.id=d.project_id "
        "WHERE d.status='draft' AND (%s OR d.created_by=%s) ORDER BY d.id DESC LIMIT 100",
        [user["role"] == "finance_mgr", user["id"]]).fetchall()

@app.get("/documents/{doc_id}")
def document_detail(doc_id: int, s=Session):
    """تفاصيل مستند: الرأس والبنود ومن أنشأه/اعتمده/رحّله والقيد المحاسبي الناتج."""
    db, user = s
    d = db.execute(
        "SELECT d.*, d.is_void, d.void_reason, p.name AS project_name, p.ipc_vat_inclusive AS project_vat_inclusive, "
        "  pt.name AS party_name, u.username AS created_by_name "
        "FROM document d LEFT JOIN project p ON p.id=d.project_id "
        "LEFT JOIN party pt ON pt.id=d.party_id LEFT JOIN app_user u ON u.id=d.created_by "
        "WHERE d.id=%s", [doc_id]).fetchone()
    if not d:
        raise HTTPException(404, "المستند غير موجود")
    if user["role"] not in ("admin", "finance_mgr") and d["created_by"] != user["id"]:
        raise HTTPException(403, "غير مصرح بعرض هذا المستند")
    lines = db.execute(
        "SELECT l.id, l.item_code, i.name AS item_name, i.uom, l.qty, l.unit_price, "
        "  (l.qty * l.unit_price) AS line_total, l.account_code, l.debit, l.credit, "
        "  l.boq_line_id, l.prev_pct, l.cur_pct, l.prev_qty, l.cur_qty, l.total_qty, l.tashwinat, "
        "  b.line_no AS boq_line_no, b.description AS boq_description, b.uom AS boq_uom, "
        "  b.contract_qty AS boq_contract_qty, b.unit_price AS boq_unit_price "
        "FROM document_line l LEFT JOIN item i ON i.code=l.item_code "
        "LEFT JOIN boq_line b ON b.id=l.boq_line_id "
        "WHERE l.document_id=%s ORDER BY l.id", [doc_id]).fetchall()
    entries = db.execute(
        "SELECT id, entry_date, status, created_by, posted_by, posted_at "
        "FROM journal_entry WHERE document_id=%s ORDER BY id", [doc_id]).fetchall()
    jlines = []
    if entries:
        jlines = db.execute(
            "SELECT l.entry_id, l.account_code, a.name AS account_name, l.debit, l.credit "
            "FROM journal_line l LEFT JOIN account a ON a.code=l.account_code "
            "WHERE l.entry_id = ANY(%s) ORDER BY l.id",
            [[e["id"] for e in entries]]).fetchall()
    source = db.execute(
        "SELECT DISTINCT sd.id, sd.doc_no, sd.doc_type FROM document_line dl "
        "JOIN document_line sl ON sl.id=dl.source_line JOIN document sd ON sd.id=sl.document_id "
        "WHERE dl.document_id=%s", [doc_id]).fetchall()
    derived = db.execute(
        "SELECT DISTINCT dd.id, dd.doc_no, dd.doc_type, dd.status FROM document_line dl "
        "JOIN document_line sl ON sl.source_line=dl.id JOIN document dd ON dd.id=sl.document_id "
        "WHERE dl.document_id=%s", [doc_id]).fetchall()
    deds = db.execute(
        "SELECT dd.id, dd.type_code, dt.name AS type_name, dt.calc, dd.rate, dd.base_amount, "
        "  dd.prev_amount, dd.cur_amount, dd.total_amount, dt.account_code, a.name AS account_name "
        "FROM document_deduction dd JOIN deduction_type dt ON dt.code=dd.type_code "
        "LEFT JOIN account a ON a.code=dt.account_code "
        "WHERE dd.document_id=%s ORDER BY dt.sort_order, dt.code", [doc_id]).fetchall()
    gross = sum((+l["qty"] or 0) * (+l["unit_price"] or 0) for l in lines)
    ded_total = sum(+x["cur_amount"] or 0 for x in deds)
    totals = {"gross": gross, "vat": 0.0, "revenue": gross, "deductions": ded_total,
              "net_due": gross - ded_total, "total_due": gross - ded_total,
              "rate": None, "vat_mode": "none", "vat_base": "none"}
    if d["doc_type"] in ("IPC", "FINAL_IPC"):
        row = db.execute("SELECT * FROM fn_ipc_totals(%s)", [doc_id]).fetchone()
        if row and row["gross"] is not None:
            totals = {k: (float(row[k]) if k not in ("vat_mode", "vat_base") and row[k] is not None else row[k])
                      for k in ("gross", "vat", "rev", "ded", "net_due", "total_due", "rate",
                                "vat_mode", "vat_base")}
            totals["revenue"] = totals.pop("rev")
            totals["deductions"] = totals.pop("ded")
            totals["gross"] = totals["gross"] or gross
    return {"document": d, "lines": lines, "journal": entries, "journal_lines": jlines,
            "source_docs": source, "derived_docs": derived,
            "deductions": deds, "deductions_total": ded_total, "net_amount": gross - ded_total,
            "totals": totals}

@app.get("/api/stock/balances")
def stock_balances(q: str = "", warehouse_id: int | None = None, s=Session):
    """أرصدة الأصناف في المخازن (من جدول الأرصدة الذي يحدّثه الترحيل)."""
    db, user = s
    rows = db.execute(
        "SELECT b.item_code, i.name AS item_name, i.uom, b.warehouse_id, w.name AS warehouse_name, "
        "  b.qty, b.value "
        "FROM stock_balance b LEFT JOIN item i ON i.code=b.item_code "
        "LEFT JOIN warehouse w ON w.id=b.warehouse_id "
        "WHERE (%s::text='' OR i.name ILIKE %s::text OR b.item_code ILIKE %s::text) "
        "  AND (%s::int IS NULL OR b.warehouse_id=%s::int) "
        "ORDER BY i.name, w.name LIMIT 1000",
        [q, f"%{q}%", f"%{q}%", warehouse_id, warehouse_id]).fetchall()
    wh = db.execute("SELECT id, name FROM warehouse ORDER BY name").fetchall()
    return {"balances": rows, "warehouses": wh}

@app.get("/api/stock/movements")
def stock_movements(item_code: str = "", warehouse_id: int | None = None,
                    project_id: int | None = None, limit: int = 300, s=Session):
    """حركات المخزن: استلام (+qty) وصرف (-qty) من المستندات المرحّلة فقط."""
    db, user = s
    rows = db.execute(
        "SELECT d.id AS document_id, d.doc_no, d.doc_type, d.doc_date, l.item_code, "
        "  i.name AS item_name, i.uom, l.warehouse_id, w.name AS warehouse_name, "
        "  l.qty, l.unit_price, p.name AS project_name, "
        "  CASE WHEN d.doc_type='GRN' THEN l.qty ELSE -l.qty END AS signed_qty "
        "FROM document_line l JOIN document d ON d.id=l.document_id "
        "LEFT JOIN item i ON i.code=l.item_code LEFT JOIN warehouse w ON w.id=l.warehouse_id "
        "LEFT JOIN project p ON p.id=d.project_id "
        "WHERE d.status='posted' AND d.doc_type IN ('GRN','ISSUE') "
        "  AND (%s::text='' OR l.item_code=%s::text) AND (%s::int IS NULL OR l.warehouse_id=%s::int) "
        "  AND (%s::int IS NULL OR d.project_id=%s::int) "
        "ORDER BY d.doc_date DESC, d.id DESC LIMIT %s::int",
        [item_code, item_code, warehouse_id, warehouse_id, project_id, project_id, limit]).fetchall()
    # تشوينات الموقع تظهر كحركة داخل (استلام موقع) في نفس الشاشة
    if warehouse_id is None:
        store = db.execute(
            "SELECT s.id AS document_id, s.doc_no, 'TASHWIN' AS doc_type, s.doc_date, l.item_code, "
            "  coalesce(i.name, l.description) AS item_name, coalesce(i.uom, l.uom) AS uom, "
            "  NULL::int AS warehouse_id, 'تشوينات الموقع'::text AS warehouse_name, l.qty, l.unit_price, "
            "  p.name AS project_name, l.qty AS signed_qty "
            "FROM site_store_line l JOIN site_store_doc s ON s.id=l.doc_id "
            "LEFT JOIN item i ON i.code=l.item_code LEFT JOIN project p ON p.id=s.project_id "
            "WHERE (%s::text='' OR l.item_code=%s::text OR l.description ILIKE %s::text) "
            "  AND (%s::int IS NULL OR s.project_id=%s::int) "
            "ORDER BY s.doc_date DESC, s.id DESC LIMIT %s::int",
            [item_code, item_code, f"%{item_code}%", project_id, project_id, limit]).fetchall()
        rows = sorted(list(rows) + list(store),
                      key=lambda r: (str(r["doc_date"]), r["document_id"]), reverse=True)[:limit]
    items = db.execute("SELECT code, name, uom FROM item ORDER BY name").fetchall()
    wh = db.execute("SELECT id, name FROM warehouse ORDER BY name").fetchall()
    return {"movements": rows, "items": items, "warehouses": wh}

@app.get("/api/accounts")
def accounts_tree(s=Session):
    """دليل الحسابات كامل لبناء شجرة الحسابات في الواجهة."""
    db, user = s
    rows = db.execute(
        "SELECT code, name, parent_code, is_postable, require_project FROM account ORDER BY code").fetchall()
    return {"accounts": rows}

class DocAdjust(BaseModel):
    rounding_diff: Decimal | None = None
    notes: str | None = Field(default=None, max_length=1000)

@app.put("/documents/{doc_id}/adjust")
def adjust_document(doc_id: int, a: DocAdjust, s=Session):
    """ضبط فرق التقريب وملاحظات المستند — للمسودات فقط."""
    db, user = s
    if user["role"] not in ("admin", "finance_mgr", "accountant"):
        raise HTTPException(403, "غير مصرح بتعديل المستند")
    row = db.execute("SELECT status FROM document WHERE id=%s", [doc_id]).fetchone()
    if not row:
        raise HTTPException(404, "المستند غير موجود")
    if row["status"] != "draft":
        raise HTTPException(409, "لا يمكن التعديل بعد الاعتماد")
    if a.rounding_diff is not None:
        db.execute("UPDATE document SET rounding_diff=%s WHERE id=%s", [a.rounding_diff, doc_id])
    if a.notes is not None:
        db.execute("UPDATE document SET notes=%s WHERE id=%s", [a.notes, doc_id])
    return {"ok": True}

@app.get("/api/contract-checklist")
def contract_checklist(project_id: int | None = None, s=Session):
    """بنود مراجعة العقد وحالة كل بند لمشروع معيّن."""
    db, _ = s
    rows = db.execute(
        "SELECT c.code, c.dept, c.title, r.result, r.risk, r.notes, r.reviewed_by "
        "FROM contract_checklist c LEFT JOIN contract_review r "
        "  ON r.item_code=c.code AND r.project_id=%s ORDER BY c.code", [project_id]).fetchall()
    return {"checklist": rows}

class BoqIn(BaseModel):
    id: int | None = None
    project_id: int
    line_no: str | None = Field(default=None, max_length=30)
    description: str = Field(min_length=1, max_length=400)
    uom: str | None = Field(default=None, max_length=20)
    contract_qty: Decimal = Field(default=Decimal(0), ge=0)
    unit_price: Decimal = Field(default=Decimal(0), ge=0)
    sort_order: int = 0

@app.get("/api/boq")
def boq_list(project_id: int, s=Session):
    """بنود مقايسة المشروع + ما نُفّذ فيها من المستخلصات المعتمدة/المرحّلة."""
    db, _ = s
    rows = db.execute(
        "SELECT b.id, b.project_id, b.line_no, b.description, b.uom, b.contract_qty, b.unit_price, "
        "  round(b.contract_qty*b.unit_price,2) AS contract_total, b.sort_order, "
        "  coalesce((SELECT sum(l.cur_qty) FROM document_line l JOIN document d ON d.id=l.document_id "
        "     WHERE l.boq_line_id=b.id AND d.status IN ('approved','posted') AND d.doc_type IN ('IPC','FINAL_IPC')),0) AS done_qty, "
        "  coalesce((SELECT sum(l.qty*l.unit_price) FROM document_line l JOIN document d ON d.id=l.document_id "
        "     WHERE l.boq_line_id=b.id AND d.status IN ('approved','posted') AND d.doc_type IN ('IPC','FINAL_IPC')),0) AS done_amount "
        "FROM boq_line b WHERE b.project_id=%s ORDER BY b.sort_order, b.id", [project_id]).fetchall()
    total = sum(float(r["contract_total"] or 0) for r in rows)
    return {"lines": rows, "total": total}

@app.post("/api/boq")
def boq_save(b: BoqIn, s=Session):
    db, user = s
    require_writer(user)
    if b.id:
        db.execute("UPDATE boq_line SET line_no=%s, description=%s, uom=%s, contract_qty=%s, "
                   "unit_price=%s, sort_order=%s WHERE id=%s AND project_id=%s",
                   [clean(b.line_no), b.description.strip(), clean(b.uom), b.contract_qty,
                    b.unit_price, b.sort_order, b.id, b.project_id])
        return {"id": b.id}
    row = db.execute(
        "INSERT INTO boq_line(project_id,line_no,description,uom,contract_qty,unit_price,sort_order) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING id",
        [b.project_id, clean(b.line_no), b.description.strip(), clean(b.uom), b.contract_qty,
         b.unit_price, b.sort_order]).fetchone()
    return {"id": row["id"]}

@app.delete("/api/boq/{boq_id}")
def boq_delete(boq_id: int, s=Session):
    db, user = s
    require_writer(user)
    used = db.execute("SELECT 1 FROM document_line WHERE boq_line_id=%s LIMIT 1", [boq_id]).fetchone()
    if used:
        raise HTTPException(409, "البند مستخدم في مستخلص — لا يمكن حذفه")
    db.execute("DELETE FROM boq_line WHERE id=%s", [boq_id])
    return {"ok": True}

class BoqImport(BaseModel):
    project_id: int
    csv: str

@app.post("/api/boq/import")
def boq_import(body: BoqImport, s=Session):
    """استيراد مقايسة من CSV: line_no,description,uom,contract_qty,unit_price"""
    db, user = s
    require_writer(user)
    import csv as _csv
    import io as _io
    reader = _csv.reader(_io.StringIO(body.csv))
    added = 0
    order = db.execute("SELECT coalesce(max(sort_order),0) AS m FROM boq_line WHERE project_id=%s",
                       [body.project_id]).fetchone()["m"]
    for i, row in enumerate(reader):
        if not row or len(row) < 4:
            continue
        head = row[0].strip().lower()
        if i == 0 and head in ("line_no", "كود", "م", "code"):
            continue
        line_no, desc, uom = row[0].strip(), row[1].strip(), row[2].strip()
        try:
            qty = Decimal(row[3].strip() or 0)
            price = Decimal(row[4].strip() or 0) if len(row) > 4 else Decimal(0)
        except Exception:
            continue
        order += 10
        db.execute("INSERT INTO boq_line(project_id,line_no,description,uom,contract_qty,unit_price,sort_order) "
                   "VALUES (%s,%s,%s,%s,%s,%s,%s)",
                   [body.project_id, line_no, desc, uom, qty, price, order])
        added += 1
    return {"added": added}

@app.get("/api/account-ledger")
def account_ledger(code: str, date_from: date, date_to: date, s=Session):
    """كشف حركة حساب: رصيد افتتاحي + الحركات في الفترة + رصيد ختامي (من القيود المرحّلة)."""
    db, _ = s
    acc = db.execute("SELECT code, name, parent_code, is_postable FROM account WHERE code=%s", [code]).fetchone()
    if not acc:
        raise HTTPException(404, "الحساب غير موجود")
    opening = db.execute(
        "SELECT coalesce(sum(l.debit),0) AS dr, coalesce(sum(l.credit),0) AS cr FROM journal_line l "
        "JOIN journal_entry e ON e.id=l.entry_id AND e.status='posted' "
        "WHERE l.account_code=%s AND e.entry_date < %s", [code, date_from]).fetchone()
    rows = db.execute(
        "SELECT e.id AS entry_id, e.entry_date, l.debit, l.credit, l.cost_code, "
        "  p.name AS project_name, l.party_id, pt.name AS party_name "
        "FROM journal_line l JOIN journal_entry e ON e.id=l.entry_id AND e.status='posted' "
        "LEFT JOIN project p ON p.id=l.project_id LEFT JOIN party pt ON pt.id=l.party_id "
        "WHERE l.account_code=%s AND e.entry_date BETWEEN %s AND %s "
        "ORDER BY e.entry_date, e.id, l.id", [code, date_from, date_to]).fetchall()
    dr = sum(float(r["debit"] or 0) for r in rows)
    cr = sum(float(r["credit"] or 0) for r in rows)
    return {
        "account": acc,
        "opening": float(opening["dr"]) - float(opening["cr"]),
        "lines": rows,
        "period_debit": dr,
        "period_credit": cr,
        "closing": float(opening["dr"]) - float(opening["cr"]) + dr - cr,
    }

@app.get("/api/deduction-types")
def deduction_types(s=Session):
    """أنواع استقطاعات المستخلصات: النسبة/المبلغ والحساب المدين."""
    db, _ = s
    rows = db.execute(
        "SELECT dt.code, dt.name, dt.calc, dt.rate, dt.account_code, a.name AS account_name, "
        "  dt.sort_order, dt.is_active FROM deduction_type dt "
        "LEFT JOIN account a ON a.code=dt.account_code ORDER BY dt.sort_order, dt.code").fetchall()
    return {"types": rows}

class DeductionTypeIn(BaseModel):
    code: str = Field(min_length=2, max_length=20)
    name: str = Field(min_length=2, max_length=80)
    calc: Literal["percent", "fixed"] = "percent"
    rate: Decimal = Field(default=Decimal(0), ge=0)
    account_code: str | None = None
    sort_order: int = 0
    is_active: bool = True

@app.post("/api/deduction-types")
def save_deduction_type(t: DeductionTypeIn, s=Session):
    db, user = s
    if user["role"] not in ("admin", "finance_mgr"):
        raise HTTPException(403, "تعريف أنواع الاستقطاعات للمدير أو المدير المالي")
    if t.account_code:
        acc = db.execute("SELECT is_postable FROM account WHERE code=%s", [t.account_code]).fetchone()
        if not acc or not acc["is_postable"]:
            raise HTTPException(400, "حساب الاستقطاع غير موجود أو غير قابل للقيود")
    db.execute(
        "INSERT INTO deduction_type(code,name,calc,rate,account_code,sort_order,is_active) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s) "
        "ON CONFLICT (code) DO UPDATE SET name=excluded.name, calc=excluded.calc, rate=excluded.rate, "
        "  account_code=excluded.account_code, sort_order=excluded.sort_order, is_active=excluded.is_active",
        [t.code.strip().upper(), t.name.strip(), t.calc, t.rate, t.account_code, t.sort_order, t.is_active])
    return {"ok": True, "code": t.code.strip().upper()}

@app.get("/api/documents")
def documents(s=Session):
    """قائمة المستندات (المسودات والمعتمدة والمرحّلة) + ملخص للشاشة الرئيسية."""
    db, user = s
    sees_all = user["role"] in ("admin", "finance_mgr")
    rows = db.execute(
        "SELECT d.id, d.doc_type, d.doc_no, d.doc_date, d.status, d.is_void, "
        "  p.name AS project, pt.name AS party, "
        "  (SELECT coalesce(sum(qty*unit_price),0) FROM document_line WHERE document_id=d.id) AS total, "
        "  (SELECT sd.doc_no FROM document_line dl JOIN document_line sl ON sl.id=dl.source_line "
        "     JOIN document sd ON sd.id=sl.document_id WHERE dl.document_id=d.id LIMIT 1) AS source_doc_no, "
        "  (SELECT sd.id FROM document_line dl JOIN document_line sl ON sl.id=dl.source_line "
        "     JOIN document sd ON sd.id=sl.document_id WHERE dl.document_id=d.id LIMIT 1) AS source_doc_id, "
        "  u.username AS created_by, "
        "  (SELECT count(*) FROM file_blob f WHERE f.entity_type='document' AND f.entity_id=d.id) AS attachments "
        "FROM document d LEFT JOIN project p ON p.id=d.project_id "
        "LEFT JOIN party pt ON pt.id=d.party_id LEFT JOIN app_user u ON u.id=d.created_by "
        "WHERE (%s OR d.created_by=%s) AND NOT EXISTS "
        "  (SELECT 1 FROM void_record v WHERE v.kind='document' AND v.ref_id=d.id) "
        "ORDER BY d.id DESC LIMIT 100",
        [sees_all, user["id"]]).fetchall()
    summary = db.execute(
        "SELECT (SELECT count(*) FROM project) AS projects, "
        "  (SELECT count(*) FROM document WHERE status='draft') AS pending, "
        "  (SELECT count(*) FROM document) AS documents, "
        "  (SELECT count(*) FROM document WHERE status='posted') AS posted").fetchone()
    return {"documents": rows, "summary": summary}

# ===== البيانات الأساسية: عملاء وموردون، مشروعات، أصناف، مخازن =====
# القراءة متاحة لكل مستخدم مسجّل، والكتابة لأدوار محددة (MASTER_DATA_ROLES، افتراضيًا المدير والمدير المالي).
WRITE_ROLES = {r.strip() for r in os.environ.get("MASTER_DATA_ROLES", "admin,finance_mgr").split(",") if r.strip()}

def require_writer(user):
    if user["role"] not in WRITE_ROLES:
        raise HTTPException(403, "غير مصرح بتعديل البيانات الأساسية — التعديل للمدير أو المدير المالي")

def clean(value):
    value = (value or "").strip()
    return value or None

class PartyIn(BaseModel):
    kind: Literal["client", "supplier", "subcontractor", "bank", "employee"]
    name: str = Field(min_length=2, max_length=200)
    tax_id: str | None = Field(default=None, max_length=50)
    phone: str | None = Field(default=None, max_length=50)
    email: str | None = Field(default=None, max_length=120)
    address: str | None = Field(default=None, max_length=300)

PARTY_COLUMNS = "id, kind, name, tax_id, phone, email, address"

@app.get("/parties")
def list_parties(kind: str | None = None, q: str | None = None, s=Session):
    db, _ = s
    where, params = [], []
    if kind:
        where.append("kind = %s"); params.append(kind)
    if q:
        where.append("name ILIKE %s"); params.append(f"%{q.strip()}%")
    clause = (" WHERE " + " AND ".join(where)) if where else ""
    return db.execute(f"SELECT {PARTY_COLUMNS} FROM party{clause} ORDER BY kind, name", params).fetchall()

@app.post("/parties", status_code=201)
def create_party(body: PartyIn, s=Session):
    db, user = s
    require_writer(user)
    return db.execute(
        f"INSERT INTO party(kind, name, tax_id, phone, email, address) VALUES (%s, %s, %s, %s, %s, %s) "
        f"RETURNING {PARTY_COLUMNS}",
        [body.kind, body.name.strip(), clean(body.tax_id), clean(body.phone),
         clean(body.email), clean(body.address)]).fetchone()

@app.put("/parties/{party_id}")
def update_party(party_id: int, body: PartyIn, s=Session):
    db, user = s
    require_writer(user)
    row = db.execute(
        f"UPDATE party SET kind=%s, name=%s, tax_id=%s, phone=%s, email=%s, address=%s "
        f"WHERE id=%s RETURNING {PARTY_COLUMNS}",
        [body.kind, body.name.strip(), clean(body.tax_id), clean(body.phone),
         clean(body.email), clean(body.address), party_id]).fetchone()
    if not row:
        raise HTTPException(404, "الطرف غير موجود")
    return row

class ProjectIn(BaseModel):
    code: str = Field(min_length=1, max_length=30, pattern=r"^[A-Za-z0-9._-]+$")
    name: str = Field(min_length=2, max_length=200)
    client_id: int
    contract_value: Decimal = Field(ge=0)
    contract_date: date
    vat_regime: Literal["standard_14", "transitional", "exempt"]
    retention_pct: Decimal = Field(default=Decimal("5"), ge=0, le=100)
    tashwin_pct: Decimal = Field(default=Decimal("0"), ge=0, le=100)
    site_location: str | None = Field(default=None, max_length=200)
    ipc_vat_inclusive: bool = False
    ipc_vat_mode: Literal["none", "standard_14"] = "none"
    ipc_vat_base: Literal["gross", "net"] = "gross"

PROJECT_SELECT = ("SELECT p.id, p.code, p.name, p.client_id, c.name AS client_name, p.contract_value, "
                  "p.contract_date, p.vat_regime, p.retention_pct, p.tashwin_pct, p.contract_status, "
                  "p.site_location, p.ipc_vat_inclusive, p.ipc_vat_mode, p.ipc_vat_base "
                  "FROM project p JOIN party c ON c.id = p.client_id")

def ensure_client(db, client_id: int):
    row = db.execute("SELECT kind FROM party WHERE id=%s", [client_id]).fetchone()
    if not row:
        raise HTTPException(400, "العميل غير موجود")
    if row["kind"] != "client":
        raise HTTPException(400, "الطرف المختار ليس عميلًا")

@app.get("/projects")
def list_projects(s=Session):
    db, _ = s
    return db.execute(PROJECT_SELECT + " WHERE NOT EXISTS "
                      "  (SELECT 1 FROM void_record v WHERE v.kind='project' AND v.ref_id=p.id) "
                      "ORDER BY p.code").fetchall()

@app.post("/projects", status_code=201)
def create_project(body: ProjectIn, s=Session):
    db, user = s
    require_writer(user)
    ensure_client(db, body.client_id)
    row = db.execute(
        "INSERT INTO project(code, name, client_id, contract_value, contract_date, vat_regime, "
        "retention_pct, tashwin_pct, site_location, ipc_vat_inclusive, ipc_vat_mode, ipc_vat_base) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
        [body.code.strip(), body.name.strip(), body.client_id, body.contract_value, body.contract_date,
         body.vat_regime, body.retention_pct, body.tashwin_pct, clean(body.site_location),
         body.ipc_vat_inclusive, body.ipc_vat_mode, body.ipc_vat_base]).fetchone()
    return db.execute(PROJECT_SELECT + " WHERE p.id = %s", [row["id"]]).fetchone()

@app.put("/projects/{project_id}")
def update_project(project_id: int, body: ProjectIn, s=Session):
    db, user = s
    require_writer(user)
    ensure_client(db, body.client_id)
    # حالة العقد لا تُعدّل من هنا: لها مسار المراجعة والاعتماد الخاص بها
    row = db.execute(
        "UPDATE project SET code=%s, name=%s, client_id=%s, contract_value=%s, contract_date=%s, "
        "vat_regime=%s, retention_pct=%s, tashwin_pct=%s, site_location=%s, ipc_vat_inclusive=%s, "
        "ipc_vat_mode=%s, ipc_vat_base=%s "
        "WHERE id=%s RETURNING id",
        [body.code.strip(), body.name.strip(), body.client_id, body.contract_value, body.contract_date,
         body.vat_regime, body.retention_pct, body.tashwin_pct, clean(body.site_location),
         body.ipc_vat_inclusive, body.ipc_vat_mode, body.ipc_vat_base, project_id]).fetchone()
    if not row:
        raise HTTPException(404, "المشروع غير موجود")
    return db.execute(PROJECT_SELECT + " WHERE p.id = %s", [project_id]).fetchone()

class ItemIn(BaseModel):
    code: str = Field(min_length=1, max_length=40, pattern=r"^[A-Za-z0-9._-]+$")
    name: str = Field(min_length=2, max_length=200)
    uom: str = Field(min_length=1, max_length=20)
    category: str | None = Field(default=None, max_length=60)
    stock_account: str | None = Field(default=None, max_length=10)

ITEM_COLUMNS = "code, name, uom, category, stock_account"

def ensure_stock_account(db, code: str | None):
    if not code:
        return None
    row = db.execute("SELECT is_postable FROM account WHERE code=%s", [code]).fetchone()
    if not row or not row["is_postable"]:
        raise HTTPException(400, "حساب المخزون غير موجود أو غير قابل للقيود")
    return code

@app.get("/items")
def list_items(q: str | None = None, s=Session):
    db, _ = s
    if q:
        return db.execute(f"SELECT {ITEM_COLUMNS} FROM item WHERE name ILIKE %s OR code ILIKE %s ORDER BY name",
                          [f"%{q.strip()}%", f"%{q.strip()}%"]).fetchall()
    return db.execute(f"SELECT {ITEM_COLUMNS} FROM item ORDER BY name").fetchall()

@app.post("/items", status_code=201)
def create_item(body: ItemIn, s=Session):
    db, user = s
    require_writer(user)
    account = ensure_stock_account(db, clean(body.stock_account))
    return db.execute(
        f"INSERT INTO item(code, name, uom, category, stock_account) VALUES (%s, %s, %s, %s, %s) "
        f"RETURNING {ITEM_COLUMNS}",
        [body.code.strip(), body.name.strip(), body.uom.strip(), clean(body.category), account]).fetchone()

@app.put("/items/{code}")
def update_item(code: str, body: ItemIn, s=Session):
    db, user = s
    require_writer(user)
    account = ensure_stock_account(db, clean(body.stock_account))
    row = db.execute(
        f"UPDATE item SET code=%s, name=%s, uom=%s, category=%s, stock_account=%s WHERE code=%s "
        f"RETURNING {ITEM_COLUMNS}",
        [body.code.strip(), body.name.strip(), body.uom.strip(), clean(body.category), account, code]).fetchone()
    if not row:
        raise HTTPException(404, "الصنف غير موجود")
    return row

class WarehouseIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    project_id: int | None = None

WAREHOUSE_SELECT = ("SELECT w.id, w.name, w.project_id, p.name AS project_name FROM warehouse w "
                    "LEFT JOIN project p ON p.id = w.project_id")

def ensure_project_exists(db, project_id: int | None):
    if project_id is None:
        return None
    if not db.execute("SELECT 1 FROM project WHERE id=%s", [project_id]).fetchone():
        raise HTTPException(400, "المشروع غير موجود")
    return project_id

@app.get("/warehouses")
def list_warehouses(s=Session):
    db, _ = s
    return db.execute(WAREHOUSE_SELECT + " ORDER BY w.name").fetchall()

@app.post("/warehouses", status_code=201)
def create_warehouse(body: WarehouseIn, s=Session):
    db, user = s
    require_writer(user)
    project_id = ensure_project_exists(db, body.project_id)
    row = db.execute("INSERT INTO warehouse(name, project_id) VALUES (%s, %s) RETURNING id",
                     [body.name.strip(), project_id]).fetchone()
    return db.execute(WAREHOUSE_SELECT + " WHERE w.id = %s", [row["id"]]).fetchone()

@app.put("/warehouses/{warehouse_id}")
def update_warehouse(warehouse_id: int, body: WarehouseIn, s=Session):
    db, user = s
    require_writer(user)
    project_id = ensure_project_exists(db, body.project_id)
    row = db.execute("UPDATE warehouse SET name=%s, project_id=%s WHERE id=%s RETURNING id",
                     [body.name.strip(), project_id, warehouse_id]).fetchone()
    if not row:
        raise HTTPException(404, "المخزن غير موجود")
    return db.execute(WAREHOUSE_SELECT + " WHERE w.id = %s", [warehouse_id]).fetchone()

# ===== فحوص الحالة (Render يستخدم /healthz) =====
@app.get("/healthz")
def healthz():
    """فحص حياة لا يلمس القاعدة: لو تعطلت القاعدة لحظيًا لا تعيد Render تشغيل الخدمة."""
    return {"ok": True}

@app.get("/healthz/db")
def healthz_db():
    """فحص جاهزية مع القاعدة: 200 لو الاتصال سليم، 503 لو لا."""
    try:
        with connect() as db:
            db.execute("SELECT 1")
    except psycopg.Error:
        return JSONResponse({"ok": False, "db": False}, status_code=503)
    return {"ok": True, "db": True}

# ===== إدارة المستخدمين (للمدير فقط) =====
# دالة create_app_user معرّفة في backend_setup.sql بصلاحية المالك وتتحقق بنفسها
# أن الطالب مدير، حتى لا نحتاج منح erp_api حق الكتابة على app_user.
class NewUser(BaseModel):
    username: str = Field(min_length=2, max_length=64, pattern=r"^[A-Za-z0-9._-]+$")
    password: str = Field(min_length=8, max_length=200)
    role: Literal["admin", "finance_mgr", "accountant", "site_eng",
                  "procurement", "storekeeper", "legal", "tax"]

@app.get("/admin/users")
def list_users(s=Session):
    db, user = s
    if user["role"] != "admin":
        raise HTTPException(403, "غير مصرح")
    return db.execute("SELECT id, username, role, is_active FROM app_user ORDER BY id").fetchall()

@app.post("/admin/users", status_code=201)
def create_user(body: NewUser, s=Session):
    db, user = s
    if user["role"] != "admin":            # نفس الشرط موجود أيضًا داخل الدالة في القاعدة
        raise HTTPException(403, "غير مصرح")
    row = db.execute("SELECT create_app_user(%s, %s, %s) AS id",
                     [body.username, body.password, body.role]).fetchone()
    return {"id": row["id"], "username": body.username, "role": body.role}

# وحدات إضافية: الضرائب والخزينة والموازنة ودفتر اليومية
import finance_extra
import durability_extra
import assistant_extra
import manufacturing_extra
import attachments_extra
import techoffice_extra
import planning_extra
import pricing_extra

finance_extra.install(app)
durability_extra.install(app)
assistant_extra.install(app)
manufacturing_extra.install(app)
attachments_extra.install(app)
techoffice_extra.install(app)
planning_extra.install(app)
pricing_extra.install(app)

# يجب أن يبقى آخر سطر حتى لا يحجب مسارات الـ API
app.mount("/", StaticFiles(directory=Path(__file__).parent / "static", html=True))
