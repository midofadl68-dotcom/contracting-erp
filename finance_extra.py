# -*- coding: utf-8 -*-
"""الضرائب والخزينة والموازنة ودفتر اليومية — تُركَّب على تطبيق app.py عبر install(app).

تُستدعى في آخر app.py قبل تركيب الملفات الساكنة:
    import finance_extra; finance_extra.install(app)
الدوال المشتركة (Session / require_finance) تُستورد من app لحظة التركيب لتجنّب الاستيراد الدائري.
"""
from datetime import date, timedelta
from decimal import Decimal
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, Field

# (المفتاح، الاسم، النموذج، حسابات مستحقة، حسابات مقابلة تُخصم)
TAX_TYPES = [
    ("VAT", "ضريبة القيمة المضافة", "نموذج 10", ["21301"], ["12501"]),
    ("WITHHOLD", "الخصم والتحصيل تحت حساب الضريبة", "نموذج 41", ["21302"], ["12502"]),
    ("PAYROLL", "ضريبة المرتبات", "سداد شهري", ["21303"], []),
    ("SOCIAL", "التأمينات الاجتماعية", "سداد شهري", ["21306"], []),
    ("STAMP", "ضريبة الدمغة", "شهري", ["21304"], []),
    ("INCOME", "ضريبة الدخل", "إقرار سنوي", ["21305"], []),
]
TAX_NEEDS = {
    "PAYROLL": ["سجل موظفين (أجر، بدلات، إعفاءات)", "دورة مرتب شهرية تُنشئ قيداً على 21303",
                "كشف استقطاع ضريبة المرتبات لكل موظف"],
    "SOCIAL": ["حصة العامل وحصة الشركة في التأمينات لكل موظف", "قيد شهري على 21306"],
    "STAMP": ["ربط ضريبة الدمغة بمستندات العقود والمستخلصات"],
    "INCOME": ["تسوية ضريبة الدخل السنوية على 21305 (دفعات مقدمة + مستحق)"],
}


def _add_months(d: date, n: int) -> date:
    y = d.year + (d.month - 1 + n) // 12
    m = (d.month - 1 + n) % 12 + 1
    return date(y, m, 1)


def _month_end(d: date) -> date:
    return _add_months(d.replace(day=1), 1) - timedelta(days=1)


def _due_date(period_end: date, rule: dict) -> date:
    if rule.get("due_days_after"):
        return period_end + timedelta(days=int(rule["due_days_after"]))
    base = _add_months(period_end.replace(day=1), int(rule.get("month_offset") or 0))
    last = _month_end(base)
    day = int(rule.get("due_day") or 0) or last.day
    return date(base.year, base.month, min(day, last.day))


def _accounts_for(rule: dict, key: str):
    """حسابات النوع من القاعدة القابلة للتعديل، وإلا الافتراضية."""
    pay = [c for c in (rule.get("payable_accounts") or []) if c]
    off = [c for c in (rule.get("offset_accounts") or []) if c]
    if not pay:
        t = next((x for x in TAX_TYPES if x[0] == key), None)
        if t:
            pay, off = t[3], t[4]
    return pay, off


def _periods(year: int, period_type: str):
    if period_type == "quarterly":
        for q in range(4):
            start = date(year, q * 3 + 1, 1)
            yield start, _month_end(_add_months(start, 2))
    elif period_type == "annual":
        yield date(year, 1, 1), date(year, 12, 31)
    else:
        for m in range(1, 13):
            start = date(year, m, 1)
            yield start, _month_end(start)


def clean_text(v):
    """نص منظّف أو None (لمنع حفظ نصوص فارغة)."""
    if v is None:
        return None
    v = str(v).strip()
    return v or None


class TaxRuleIn(BaseModel):
    tax_key: str
    period_type: Literal["monthly", "quarterly", "annual"]
    due_day: int = Field(ge=0, le=31)
    month_offset: int = Field(ge=0, le=12)
    notes: str | None = Field(default=None, max_length=300)


class ChequeIn(BaseModel):
    direction: Literal["in", "out"]
    cheque_no: str = Field(min_length=1, max_length=40)
    bank_name: str | None = Field(default=None, max_length=120)
    party_id: int | None = None
    project_id: int | None = None
    amount: Decimal = Field(gt=0)
    issue_date: date
    due_date: date
    status: str | None = None
    notes: str | None = Field(default=None, max_length=500)


CHEQUE_STATUS = {
    "in": {"under_collection": "تحت التحصيل", "collected": "محصَّل", "bounced": "مرتدة", "cancelled": "ملغى"},
    "out": {"issued": "صادر", "paid": "مدفوع", "cancelled": "ملغى"},
}


class BudgetIn(BaseModel):
    project_id: int
    account_code: str = Field(min_length=3, max_length=10)
    period_month: date
    amount: Decimal



def compute_taxes(db, year: int):
    rules = {r["tax_key"]: r for r in db.execute("SELECT * FROM tax_due_rule").fetchall()}
    start, end = date(year, 1, 1), date(year, 12, 31)
    filings = {}
    for f in db.execute("SELECT * FROM tax_filing WHERE period_start >= %s AND period_start <= %s",
                        [start, end]).fetchall():
        filings[(f["tax_key"], f["period_start"])] = f

    def agg(codes, lo: date, hi: date) -> dict:
        if not codes:
            return {}
        rows = db.execute(
            "SELECT l.account_code AS code, coalesce(sum(l.debit),0) AS dr, "
            "  coalesce(sum(l.credit),0) AS cr FROM journal_line l "
            "JOIN journal_entry e ON e.id=l.entry_id AND e.status='posted' "
            "WHERE l.account_code = ANY(%s) AND e.entry_date BETWEEN %s AND %s GROUP BY 1",
            [codes, lo, hi]).fetchall()
        return {r["code"]: (float(r["dr"]), float(r["cr"])) for r in rows}

    today = date.today()
    taxes = []
    for key, name, form, _pay0, _off0 in TAX_TYPES:
        rule = rules.get(key) or {"period_type": "monthly", "due_day": 15, "month_offset": 1}
        pay, off = _accounts_for(rule, key)
        prior = agg(sorted(set(pay + off)), date(1990, 1, 1), start - timedelta(days=1))
        balance = 0.0
        for c in pay:
            dr, cr = prior.get(c, (0, 0))
            balance += cr - dr
        for c in off:
            dr, cr = prior.get(c, (0, 0))
            balance -= dr - cr
        periods, any_data = [], abs(balance) > 0.005
        for ps, pe in _periods(year, rule["period_type"]):
            a = agg(sorted(set(pay + off)), ps, pe)
            outputs = sum(a.get(c, (0, 0))[1] for c in pay)
            paid = sum(a.get(c, (0, 0))[0] for c in pay)
            inputs = sum(a.get(c, (0, 0))[0] for c in off)
            recovered = sum(a.get(c, (0, 0))[1] for c in off)
            moved = bool(outputs or paid or inputs or recovered)
            if moved:
                any_data = True
            balance += outputs - paid - inputs + recovered
            due = _due_date(pe, rule)
            if not moved and abs(balance) < 0.005:
                status = "none"
            elif abs(balance) < 0.005:
                status = "settled"
            elif today > due:
                status = "late"
            else:
                status = "due"
            f = filings.get((key, ps))
            if f and f["paid_on"]:
                status = "paid"
            elif f and f["filed_on"]:
                status = "filed"
            periods.append({"from": ps, "to": pe, "due_date": due, "outputs": outputs,
                            "inputs": inputs, "paid": paid, "net": outputs - inputs,
                            "balance": balance, "status": status, "days_left": (due - today).days,
                            "filing": f})
        reason = None
        if not any_data:
            if key in ("PAYROLL", "SOCIAL"):
                reason = "مفيش مسير مرتب لسه — الرقم يتحسب أول ما قسم الرواتب يشتغل."
            elif key == "WITHHOLD":
                reason = ("مفيش خصم وتحصيل مسجل: النظام بيخصم عند تحصيل المستخلصات. "
                          "لو الموردين عندكم بيخصموا، سجّل الخصم على حساب 21302.")
        taxes.append({"key": key, "name": name, "form": form, "rule": rule,
                      "accounts": {"payable": pay, "offset": off}, "periods": periods,
                      "outstanding": balance, "has_data": any_data, "reason": reason,
                      "needs": TAX_NEEDS.get(key, []) if not any_data else []})
    return taxes


def compute_tax_alerts(db, days: int = 14):
    """الفترات المستحقة خلال المدة القادمة أو المتأخرة — لشاشة الضرائب وفحص النظام."""
    out = []
    for year in (date.today().year - 1, date.today().year):
        for t in compute_taxes(db, year):
            for p in t["periods"]:
                if p["status"] in ("paid", "none", "settled") or float(p["balance"] or 0) <= 0:
                    continue
                if p["status"] == "late" or (p["status"] in ("due", "filed") and p["days_left"] <= days):
                    out.append({"key": t["key"], "name": t["name"], "from": p["from"], "to": p["to"],
                                "due_date": p["due_date"], "days_left": p["days_left"],
                                "status": p["status"], "balance": p["balance"]})
    out.sort(key=lambda x: x["due_date"])
    return {"alerts": out, "overdue": len([a for a in out if a["status"] == "late"]),
            "soon": len([a for a in out if a["status"] != "late"])}


def install(app):
    from app import Session, require_finance

    # ================= الضرائب =================
    _compute_taxes = compute_taxes

    @app.get("/api/tax/summary")
    def tax_summary(year: int | None = None, s=Session):
        db, user = s
        require_finance(user)
        year = year or date.today().year
        return {"year": year, "today": date.today(), "taxes": _compute_taxes(db, year)}

    @app.get("/api/tax/alerts")
    def tax_alerts(days: int = 14, s=Session):
        db, user = s
        require_finance(user)
        return compute_tax_alerts(db, days)

    @app.get("/api/tax/rules")
    def tax_rules(s=Session):
        db, user = s
        require_finance(user)
        rows = db.execute("SELECT * FROM tax_due_rule ORDER BY tax_key").fetchall()
        for r in rows:
            pay, off = _accounts_for(r, r["tax_key"])
            r["payable_accounts"] = pay
            r["offset_accounts"] = off
        return {"rules": rows}

    class TaxRuleFull(BaseModel):
        tax_key: str
        period_type: Literal["monthly", "quarterly", "annual"]
        due_day: int = Field(default=0, ge=0, le=31)
        month_offset: int = Field(default=1, ge=0, le=12)
        due_days_after: int | None = Field(default=None, ge=0, le=365)
        rate: Decimal | None = Field(default=None, ge=0, le=1)
        payable_accounts: list[str] = Field(default_factory=list)
        offset_accounts: list[str] = Field(default_factory=list)
        settle_account: str | None = Field(default=None, max_length=10)
        notes: str | None = Field(default=None, max_length=300)

    class FilingIn(BaseModel):
        tax_key: str
        period_start: date
        period_end: date
        filed_on: date | None = None
        receipt_no: str | None = Field(default=None, max_length=80)
        paid_on: date | None = None
        amount_paid: Decimal | None = Field(default=None, ge=0)
        notes: str | None = Field(default=None, max_length=500)

    @app.post("/api/tax/rules")
    def save_tax_rule_full(body: TaxRuleFull, s=Session):
        db, user = s
        if user["role"] not in ("admin", "finance_mgr"):
            raise HTTPException(403, "تعديل قواعد الضرائب للمدير المالي أو مدير النظام")
        for code in (body.payable_accounts + body.offset_accounts + ([body.settle_account] if body.settle_account else [])):
            if not db.execute("SELECT 1 FROM account WHERE code=%s", [code]).fetchone():
                raise HTTPException(400, f"حساب غير موجود: {code}")
        db.execute(
            "UPDATE tax_due_rule SET period_type=%s, due_day=%s, month_offset=%s, due_days_after=%s, "
            "rate=%s, payable_accounts=%s, offset_accounts=%s, settle_account=%s, notes=%s WHERE tax_key=%s",
            [body.period_type, body.due_day, body.month_offset, body.due_days_after, body.rate,
             body.payable_accounts or None, body.offset_accounts or None, body.settle_account,
             body.notes, body.tax_key])
        return {"ok": True}

    @app.get("/api/tax/filings")
    def tax_filings(tax_key: str | None = None, s=Session):
        db, user = s
        require_finance(user)
        rows = db.execute(
            "SELECT f.*, (SELECT count(*) FROM file_blob b WHERE b.entity_type='tax_filing' AND b.entity_id=f.id) "
            "  AS attachments FROM tax_filing f "
            "WHERE (%s::text IS NULL OR f.tax_key=%s::text) ORDER BY f.period_start DESC LIMIT 200",
            [tax_key, tax_key]).fetchall()
        return {"filings": rows}

    @app.post("/api/tax/filings", status_code=201)
    def save_filing(body: FilingIn, s=Session):
        db, user = s
        require_finance(user)
        row = db.execute(
            "INSERT INTO tax_filing(tax_key, period_start, period_end, filed_on, receipt_no, paid_on, "
            "amount_paid, notes, created_by) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) "
            "ON CONFLICT (tax_key, period_start, period_end) DO UPDATE SET "
            "  filed_on=excluded.filed_on, receipt_no=excluded.receipt_no, paid_on=excluded.paid_on, "
            "  amount_paid=excluded.amount_paid, notes=excluded.notes RETURNING id",
            [body.tax_key, body.period_start, body.period_end, body.filed_on, body.receipt_no,
             body.paid_on, body.amount_paid, body.notes,
             db.execute("SELECT username FROM app_user WHERE id=%s", [user["id"]]).fetchone()["username"]]).fetchone()
        return {"id": row["id"]}

    @app.delete("/api/tax/filings/{fid}")
    def delete_filing(fid: int, s=Session):
        db, user = s
        if user["role"] not in ("admin", "finance_mgr"):
            raise HTTPException(403, "حذف الإقرار للمدير المالي أو مدير النظام")
        db.execute("DELETE FROM tax_filing WHERE id=%s", [fid])
        return {"ok": True}

    @app.get("/api/tax/details")
    def tax_details(key: str, date_from: date, date_to: date, s=Session):
        db, user = s
        require_finance(user)
        t = next((x for x in TAX_TYPES if x[0] == key), None)
        if not t:
            raise HTTPException(404, "نوع الضريبة غير معروف")
        rows = db.execute(
            "SELECT e.id AS entry_id, e.entry_date, l.account_code, a.name AS account_name, "
            "  l.debit, l.credit, pt.name AS party_name, pj.name AS project_name, "
            "  d.doc_no, d.id AS document_id, d.doc_type "
            "FROM journal_line l JOIN journal_entry e ON e.id=l.entry_id AND e.status='posted' "
            "JOIN account a ON a.code=l.account_code "
            "LEFT JOIN party pt ON pt.id=l.party_id LEFT JOIN project pj ON pj.id=l.project_id "
            "LEFT JOIN document d ON d.id=e.document_id "
            "WHERE l.account_code = ANY(%s) AND e.entry_date BETWEEN %s AND %s "
            "ORDER BY e.entry_date, e.id", [t[3] + t[4], date_from, date_to]).fetchall()
        return {"key": key, "name": t[1], "lines": rows,
                "totals": {"debit": sum(float(r["debit"]) for r in rows),
                           "credit": sum(float(r["credit"]) for r in rows)}}

    @app.put("/api/tax/rules")
    def save_tax_rule(body: TaxRuleIn, s=Session):
        db, user = s
        if user["role"] not in ("admin", "finance_mgr"):
            raise HTTPException(403, "تعديل قواعد الاستحقاق للمدير المالي أو مدير النظام")
        db.execute("UPDATE tax_due_rule SET period_type=%s, due_day=%s, month_offset=%s, notes=%s "
                   "WHERE tax_key=%s",
                   [body.period_type, body.due_day, body.month_offset, body.notes, body.tax_key])
        return {"ok": True}

    # ================= التدفقات النقدية =================
    def _bucket(code: str) -> str | None:
        """تصنيف الحساب المقابل لحركة النقد: تشغيلي / استثماري / تمويلي."""
        if code.startswith("121"):
            return None
        if code.startswith("111"):
            return "investing"
        if code.startswith("214") or code.startswith("3"):
            return "financing"
        return "operating"

    @app.get("/api/reports/cash-flow")
    def cash_flow(year: int | None = None, date_from: date | None = None,
                  date_to: date | None = None, s=Session):
        db, user = s
        require_finance(user)
        year = year or date.today().year
        start = date_from or date(year, 1, 1)
        end = date_to or date(year, 12, 31)
        if start > end:
            raise HTTPException(400, "بداية الفترة بعد نهايتها")
        opening = db.execute(
            "SELECT coalesce(sum(l.debit - l.credit),0) AS v FROM journal_line l "
            "JOIN journal_entry e ON e.id=l.entry_id AND e.status='posted' "
            "WHERE l.account_code LIKE '121%%' AND e.entry_date < %s", [start]).fetchone()["v"]
        rows = db.execute(
            "SELECT e.id, e.entry_date, l.account_code, l.debit, l.credit FROM journal_entry e "
            "JOIN journal_line l ON l.entry_id=e.id "
            "WHERE e.status='posted' AND e.entry_date BETWEEN %s AND %s "
            "  AND e.id IN (SELECT entry_id FROM journal_line WHERE account_code LIKE '121%%') "
            "ORDER BY e.entry_date, e.id", [start, end]).fetchall()
        entries: dict = {}
        for r in rows:
            e = entries.setdefault(r["id"], {"date": r["entry_date"], "cash_in": 0.0, "cash_out": 0.0,
                                             "weights": {}})
            dr, cr = float(r["debit"]), float(r["credit"])
            if r["account_code"].startswith("121"):
                e["cash_in"] += dr
                e["cash_out"] += cr
            else:
                b = _bucket(r["account_code"])
                if b:
                    e["weights"][b] = e["weights"].get(b, 0.0) + abs(dr - cr)
        months: dict = {}

        def cell(mkey):
            return months.setdefault(mkey, {"operating": [0.0, 0.0], "investing": [0.0, 0.0],
                                            "financing": [0.0, 0.0]})

        for e in entries.values():
            total_w = sum(e["weights"].values())
            if total_w <= 0:
                continue
            c = cell(e["date"].strftime("%Y-%m"))
            for b, w in e["weights"].items():
                share = w / total_w
                c[b][0] += e["cash_in"] * share
                c[b][1] += e["cash_out"] * share
        out, bal = [], float(opening)
        y, m = start.year, start.month
        while (y, m) <= (end.year, end.month):
            mkey = f"{y:04d}-{m:02d}"
            c = months.get(mkey) or {"operating": [0.0, 0.0], "investing": [0.0, 0.0], "financing": [0.0, 0.0]}
            op_in, op_out = c["operating"]
            inv_in, inv_out = c["investing"]
            fin_in, fin_out = c["financing"]
            net = (op_in + inv_in + fin_in) - (op_out + inv_out + fin_out)
            row = {"month": mkey, "opening": bal, "operating_in": op_in, "operating_out": op_out,
                   "investing_in": inv_in, "investing_out": inv_out, "financing_in": fin_in,
                   "financing_out": fin_out, "net": net, "closing": bal + net,
                   "operating_net": op_in - op_out, "investing_net": inv_in - inv_out,
                   "financing_net": fin_in - fin_out}
            bal += net
            out.append(row)
            y, m = (y + 1, 1) if m == 12 else (y, m + 1)
        totals = {k: sum(r[k] for r in out) for k in
                  ("operating_in", "operating_out", "investing_in", "investing_out",
                   "financing_in", "financing_out", "net")}
        return {"date_from": start, "date_to": end, "opening": float(opening),
                "closing": bal, "months": out, "totals": totals,
                "note": "التصنيف تقديري حسب طبيعة الحساب المقابل في كل قيد"}

    # ================= الشيكات =================
    @app.get("/api/cheques")
    def cheques(direction: str = "", status: str = "", q: str = "", s=Session):
        db, user = s
        rows = db.execute(
            "SELECT c.*, pt.name AS party_name, p.name AS project_name "
            "FROM cheque c LEFT JOIN party pt ON pt.id=c.party_id "
            "LEFT JOIN project p ON p.id=c.project_id "
            "WHERE (%s::text='' OR c.direction=%s::text) AND (%s::text='' OR c.status=%s::text) "
            "  AND (%s::text='' OR c.cheque_no ILIKE %s::text OR c.bank_name ILIKE %s::text "
            "       OR pt.name ILIKE %s::text) "
            "ORDER BY c.due_date DESC, c.id DESC LIMIT 500",
            [direction, direction, status, status, q, f"%{q}%", f"%{q}%", f"%{q}%"]).fetchall()
        sums = db.execute(
            "SELECT direction, status, count(*) AS n, coalesce(sum(amount),0) AS total "
            "FROM cheque GROUP BY 1,2").fetchall()
        summary = {"in_under_collection": 0.0, "in_collected": 0.0, "in_bounced": 0.0,
                   "out_issued": 0.0, "out_paid": 0.0, "count": 0}
        for r in sums:
            key = f"{r['direction']}_{r['status']}"
            if key in summary:
                summary[key] = float(r["total"])
            summary["count"] += r["n"]
        overdue = db.execute(
            "SELECT coalesce(sum(amount),0) AS v, count(*) AS n FROM cheque "
            "WHERE direction='out' AND status='issued' AND due_date < current_date").fetchone()
        summary["out_overdue"] = float(overdue["v"])
        summary["out_overdue_count"] = overdue["n"]
        return {"cheques": rows, "summary": summary,
                "statuses": CHEQUE_STATUS,
                "parties": db.execute("SELECT id, name, kind FROM party ORDER BY name").fetchall(),
                "projects": db.execute("SELECT id, name FROM project ORDER BY name").fetchall()}

    @app.post("/api/cheques", status_code=201)
    def create_cheque(body: ChequeIn, s=Session):
        db, user = s
        allowed = CHEQUE_STATUS[body.direction]
        status = body.status or ("under_collection" if body.direction == "in" else "issued")
        if status not in allowed:
            raise HTTPException(400, "حالة الشيك لا تناسب اتجاهه")
        if body.due_date < body.issue_date:
            raise HTTPException(400, "تاريخ الاستحقاق قبل تاريخ الإصدار")
        row = db.execute(
            "INSERT INTO cheque(direction, cheque_no, bank_name, party_id, project_id, amount, "
            "  issue_date, due_date, status, notes, created_by) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id",
            [body.direction, body.cheque_no.strip(), body.bank_name, body.party_id, body.project_id,
             body.amount, body.issue_date, body.due_date, status, body.notes,
             db.execute("SELECT username FROM app_user WHERE id=%s", [user["id"]]).fetchone()["username"]
             ]).fetchone()
        return {"id": row["id"]}

    @app.put("/api/cheques/{cheque_id}")
    def update_cheque(cheque_id: int, body: ChequeIn, s=Session):
        db, user = s
        cur = db.execute("SELECT direction FROM cheque WHERE id=%s", [cheque_id]).fetchone()
        if not cur:
            raise HTTPException(404, "الشيك غير موجود")
        status = body.status or ("under_collection" if body.direction == "in" else "issued")
        if status not in CHEQUE_STATUS[body.direction]:
            raise HTTPException(400, "حالة الشيك لا تناسب اتجاهه")
        db.execute(
            "UPDATE cheque SET direction=%s, cheque_no=%s, bank_name=%s, party_id=%s, project_id=%s, "
            "  amount=%s, issue_date=%s, due_date=%s, status=%s, notes=%s, updated_at=now() WHERE id=%s",
            [body.direction, body.cheque_no.strip(), body.bank_name, body.party_id, body.project_id,
             body.amount, body.issue_date, body.due_date, status, body.notes, cheque_id])
        return {"ok": True}

    @app.delete("/api/cheques/{cheque_id}")
    def delete_cheque(cheque_id: int, s=Session):
        db, user = s
        if user["role"] != "admin":
            raise HTTPException(403, "حذف الشيك لمدير النظام فقط")
        db.execute("DELETE FROM cheque WHERE id=%s", [cheque_id])
        return {"ok": True}

    # ================= الموازنة الشهرية =================
    @app.get("/api/budget")
    def budget(project_id: int, year: int | None = None, s=Session):
        db, user = s
        require_finance(user)
        year = year or date.today().year
        start, end = date(year, 1, 1), date(year, 12, 31)
        proj = db.execute("SELECT id, name, contract_value FROM project WHERE id=%s", [project_id]).fetchone()
        if not proj:
            raise HTTPException(404, "المشروع غير موجود")
        est = db.execute(
            "SELECT b.account_code, to_char(b.period_month,'YYYY-MM') AS m, b.amount "
            "FROM budget_line b WHERE b.project_id=%s AND b.period_month BETWEEN %s AND %s",
            [project_id, start, end]).fetchall()
        act = db.execute(
            "SELECT l.account_code, to_char(e.entry_date,'YYYY-MM') AS m, "
            "  sum(l.debit - l.credit) AS v FROM journal_line l "
            "JOIN journal_entry e ON e.id=l.entry_id AND e.status='posted' "
            "WHERE l.project_id=%s AND e.entry_date BETWEEN %s AND %s "
            "  AND (l.account_code LIKE '4%%' OR l.account_code LIKE '5%%' OR l.account_code LIKE '6%%') "
            "GROUP BY 1,2", [project_id, start, end]).fetchall()
        names = {r["code"]: r["name"] for r in
                 db.execute("SELECT code, name FROM account WHERE is_postable").fetchall()}
        cells: dict = {}

        def cell(code, m):
            return cells.setdefault((code, m), {"estimated": 0.0, "actual": 0.0})

        for r in est:
            cell(r["account_code"], r["m"])["estimated"] += float(r["amount"])
        for r in act:
            v = float(r["v"])
            # حسابات الإيراد (4) طبيعتها دائنة: الفعلي = دائن - مدين
            cell(r["account_code"], r["m"])["actual"] += -v if r["account_code"].startswith("4") else v
        rows = []
        for (code, m), v in sorted(cells.items()):
            if abs(v["estimated"]) < 0.005 and abs(v["actual"]) < 0.005:
                continue
            rows.append({"account_code": code, "account_name": names.get(code, code), "month": m,
                         "estimated": v["estimated"], "actual": v["actual"],
                         "variance": v["actual"] - v["estimated"],
                         "pct": (v["actual"] / v["estimated"] * 100) if v["estimated"] else None})
        months = {}
        for r in rows:
            mm = months.setdefault(r["month"], {"month": r["month"], "estimated": 0.0, "actual": 0.0})
            mm["estimated"] += r["estimated"]
            mm["actual"] += r["actual"]
        month_rows = []
        for m in range(1, 13):
            key = f"{year:04d}-{m:02d}"
            v = months.get(key) or {"estimated": 0.0, "actual": 0.0}
            month_rows.append({"month": key, "estimated": v["estimated"], "actual": v["actual"],
                               "variance": v["actual"] - v["estimated"]})
        tot_est = sum(r["estimated"] for r in rows)
        tot_act = sum(r["actual"] for r in rows)
        return {"project": proj, "year": year, "rows": rows, "months": month_rows,
                "totals": {"estimated": tot_est, "actual": tot_act, "variance": tot_act - tot_est,
                           "pct": (tot_act / tot_est * 100) if tot_est else None},
                "accounts": [{"code": c, "name": n} for c, n in sorted(names.items())
                             if c[0] in "456"]}

    @app.post("/api/budget")
    def save_budget(body: BudgetIn, s=Session):
        db, user = s
        if user["role"] not in ("admin", "finance_mgr", "accountant"):
            raise HTTPException(403, "الموازنة للمحاسب والمدير المالي")
        acc = db.execute("SELECT 1 FROM account WHERE code=%s AND is_postable", [body.account_code]).fetchone()
        if not acc:
            raise HTTPException(400, "حساب غير موجود أو غير قابل للقيود")
        month = body.period_month.replace(day=1)
        if float(body.amount) == 0:
            db.execute("DELETE FROM budget_line WHERE project_id=%s AND account_code=%s "
                       "AND period_month=%s", [body.project_id, body.account_code, month])
            return {"ok": True, "deleted": True}
        db.execute(
            "INSERT INTO budget_line(project_id, account_code, period_month, amount) "
            "VALUES (%s,%s,%s,%s) ON CONFLICT (project_id, account_code, period_month) "
            "DO UPDATE SET amount=excluded.amount",
            [body.project_id, body.account_code, month, body.amount])
        return {"ok": True}

    # ================= دفتر اليومية والإقفال =================
    @app.get("/api/journal")
    def journal(date_from: date | None = None, date_to: date | None = None, q: str = "",
                status: str = "", limit: int = 200, s=Session):
        db, user = s
        require_finance(user)
        year = date.today().year
        start = date_from or date(year, 1, 1)
        end = date_to or date(year, 12, 31)
        rows = db.execute(
            "SELECT e.id, e.entry_date, e.status, e.posted_at, d.id AS document_id, d.doc_no, "
            "  d.doc_type, d.notes AS doc_notes, p.name AS project_name, "
            "  (SELECT coalesce(sum(debit),0) FROM journal_line WHERE entry_id=e.id) AS total "
            "FROM journal_entry e JOIN document d ON d.id=e.document_id "
            "LEFT JOIN project p ON p.id=d.project_id "
            "WHERE e.entry_date BETWEEN %s AND %s AND (%s::text='' OR e.status=%s::text) "
            "  AND (%s::text='' OR d.doc_no ILIKE %s::text OR d.notes ILIKE %s::text) "
            "ORDER BY e.entry_date DESC, e.id DESC LIMIT %s",
            [start, end, status, status, q, f"%{q}%", f"%{q}%", limit]).fetchall()
        totals = db.execute(
            "SELECT coalesce(sum(l.debit),0) AS dr, coalesce(sum(l.credit),0) AS cr "
            "FROM journal_line l JOIN journal_entry e ON e.id=l.entry_id "
            "WHERE e.entry_date BETWEEN %s AND %s", [start, end]).fetchone()
        return {"entries": rows, "date_from": start, "date_to": end,
                "totals": {"debit": float(totals["dr"]), "credit": float(totals["cr"])}}

    @app.get("/api/journal/{entry_id}")
    def journal_entry(entry_id: int, s=Session):
        db, user = s
        require_finance(user)
        head = db.execute(
            "SELECT e.id, e.entry_date, e.status, e.posted_at, d.doc_no, d.doc_type, d.id AS document_id, "
            "  d.notes, p.name AS project_name FROM journal_entry e "
            "JOIN document d ON d.id=e.document_id LEFT JOIN project p ON p.id=d.project_id "
            "WHERE e.id=%s", [entry_id]).fetchone()
        if not head:
            raise HTTPException(404, "القيد غير موجود")
        lines = db.execute(
            "SELECT l.id, l.account_code, a.name AS account_name, l.debit, l.credit, "
            "  pt.name AS party_name, pj.name AS project_name, l.cost_code "
            "FROM journal_line l JOIN account a ON a.code=l.account_code "
            "LEFT JOIN party pt ON pt.id=l.party_id LEFT JOIN project pj ON pj.id=l.project_id "
            "WHERE l.entry_id=%s ORDER BY l.id", [entry_id]).fetchall()
        return {"entry": head, "lines": lines,
                "totals": {"debit": sum(float(l["debit"]) for l in lines),
                           "credit": sum(float(l["credit"]) for l in lines)}}

    @app.get("/api/periods")
    def periods(s=Session):
        db, user = s
        require_finance(user)
        rows = db.execute(
            "SELECT fp.id, fp.start_date, fp.end_date, fp.is_open, "
            "  (SELECT count(*) FROM journal_entry e WHERE e.entry_date BETWEEN fp.start_date AND fp.end_date "
            "     AND e.status <> 'posted') AS unposted, "
            "  (SELECT count(*) FROM journal_entry e WHERE e.entry_date BETWEEN fp.start_date AND fp.end_date) AS entries "
            "FROM fiscal_period fp ORDER BY fp.start_date DESC").fetchall()
        return {"periods": rows, "today": date.today()}

    @app.post("/api/periods/{period_id}/close")
    def close_period(period_id: int, s=Session):
        db, user = s
        if user["role"] not in ("admin", "finance_mgr"):
            raise HTTPException(403, "إقفال الفترة للمدير المالي أو مدير النظام")
        per = db.execute("SELECT * FROM fiscal_period WHERE id=%s", [period_id]).fetchone()
        if not per:
            raise HTTPException(404, "الفترة غير موجودة")
        if not per["is_open"]:
            return {"ok": True, "already_closed": True}
        pending = db.execute(
            "SELECT count(*) AS n FROM journal_entry WHERE entry_date BETWEEN %s AND %s "
            "AND status <> 'posted'", [per["start_date"], per["end_date"]]).fetchone()["n"]
        if pending:
            raise HTTPException(400, f"لا يمكن الإقفال: {pending} قيد غير مرحّل في الفترة — رحّل القيود أولاً")
        db.execute("UPDATE fiscal_period SET is_open=false WHERE id=%s", [period_id])
        return {"ok": True, "closed": True}

    @app.post("/api/periods/{period_id}/open")
    def open_period(period_id: int, s=Session):
        db, user = s
        if user["role"] not in ("admin", "finance_mgr"):
            raise HTTPException(403, "فتح الفترة للمدير المالي أو مدير النظام")
        db.execute("UPDATE fiscal_period SET is_open=true WHERE id=%s", [period_id])
        return {"ok": True, "open": True}

    # ================= تشوينات الموقع (محضر تشوينات) =================
    SITE_STORE_ROLES = ("admin", "finance_mgr", "accountant", "site_eng", "storekeeper")

    class SiteStoreLineIn(BaseModel):
        item_code: str | None = None
        description: str = Field(min_length=2, max_length=300)
        uom: str | None = Field(default=None, max_length=20)
        qty: Decimal = Field(gt=0)
        unit_price: Decimal = Field(default=Decimal(0), ge=0)
        grn_document_id: int | None = None
        notes: str | None = Field(default=None, max_length=300)

    class SiteStoreIn(BaseModel):
        doc_date: date
        project_id: int
        recipient: str = Field(min_length=2, max_length=200)
        entity: str | None = Field(default=None, max_length=200)
        notes: str | None = Field(default=None, max_length=500)
        lines: list[SiteStoreLineIn] = Field(min_length=1)

    def _site_store_docs(db, project_id):
        return db.execute(
            "SELECT d.id, d.doc_no, d.doc_date, d.project_id, p.name AS project_name, d.recipient, "
            "  d.entity, d.notes, "
            "  (SELECT count(*) FROM site_store_line WHERE doc_id=d.id) AS line_count, "
            "  (SELECT coalesce(sum(qty),0) FROM site_store_line WHERE doc_id=d.id) AS total_qty, "
            "  (SELECT coalesce(sum(qty*unit_price),0) FROM site_store_line WHERE doc_id=d.id) AS total_value "
            "FROM site_store_doc d LEFT JOIN project p ON p.id=d.project_id "
            "WHERE (%s::int IS NULL OR d.project_id=%s::int) "
            "ORDER BY d.doc_date DESC, d.id DESC LIMIT 300",
            [project_id, project_id]).fetchall()

    @app.get("/api/site-stores")
    def site_stores(project_id: int | None = None, s=Session):
        db, user = s
        if user["role"] not in SITE_STORE_ROLES:
            raise HTTPException(403, "تشوينات الموقع للمخزن والموقع والحسابات")
        docs = _site_store_docs(db, project_id)
        lines = db.execute(
            "SELECT l.id, l.doc_id, l.item_code, l.description, l.uom, l.qty, l.unit_price, l.notes, "
            "  l.grn_document_id, i.name AS item_name "
            "FROM site_store_line l JOIN site_store_doc d ON d.id=l.doc_id "
            "LEFT JOIN item i ON i.code=l.item_code "
            "WHERE (%s::int IS NULL OR d.project_id=%s::int) "
            "ORDER BY l.doc_id, l.sort_order, l.id", [project_id, project_id]).fetchall()
        consumed = db.execute(
            "SELECT dl.item_code, sum(dl.qty) AS qty FROM document_line dl "
            "JOIN document dd ON dd.id=dl.document_id "
            "WHERE dd.status='posted' AND dd.doc_type='ISSUE' AND dl.item_code IS NOT NULL "
            "  AND (%s::int IS NULL OR dd.project_id=%s::int) GROUP BY 1",
            [project_id, project_id]).fetchall()
        consumed_by = {r["item_code"]: float(r["qty"]) for r in consumed}
        by_doc = {}
        for l in lines:
            by_doc.setdefault(l["doc_id"], []).append(l)
        for d in docs:
            d["lines"] = by_doc.get(d["id"], [])
        items = {}
        for l in lines:
            key = l["item_code"] or (l["description"] or "").strip()
            row = items.setdefault(key, {"key": key, "item_code": l["item_code"],
                                         "name": l["item_name"] or l["description"], "uom": l["uom"],
                                         "received": 0.0, "value": 0.0, "docs": set()})
            row["received"] += float(l["qty"])
            row["value"] += float(l["qty"]) * float(l["unit_price"] or 0)
            row["docs"].add(l["doc_id"])
        agg = []
        for row in items.values():
            used = consumed_by.get(row["item_code"], 0.0) if row["item_code"] else 0.0
            agg.append({"key": row["key"], "item_code": row["item_code"], "name": row["name"],
                        "uom": row["uom"], "received": row["received"], "consumed": used,
                        "remaining": row["received"] - used, "value": row["value"],
                        "avg_price": (row["value"] / row["received"]) if row["received"] else 0.0,
                        "doc_count": len(row["docs"])})
        agg.sort(key=lambda r: r["name"] or "")
        return {"docs": docs, "items": agg,
                "projects": db.execute(
                    "SELECT id, name FROM project p WHERE NOT EXISTS "
                    "  (SELECT 1 FROM void_record v WHERE v.kind='project' AND v.ref_id=p.id) "
                    "ORDER BY name").fetchall(),
                "totals": {"docs": len(docs), "value": sum(r["value"] for r in agg),
                           "items": len(agg), "qty": sum(r["received"] for r in agg)}}

    @app.get("/api/site-stores/{store_id}")
    def site_store_detail(store_id: int, s=Session):
        db, user = s
        if user["role"] not in SITE_STORE_ROLES:
            raise HTTPException(403, "تشوينات الموقع للمخزن والموقع والحسابات")
        doc = db.execute(
            "SELECT d.*, p.name AS project_name, c.name AS client_name FROM site_store_doc d "
            "LEFT JOIN project p ON p.id=d.project_id LEFT JOIN party c ON c.id=p.client_id "
            "WHERE d.id=%s", [store_id]).fetchone()
        if not doc:
            raise HTTPException(404, "محضر التشوين غير موجود")
        doc["lines"] = db.execute(
            "SELECT l.*, i.name AS item_name FROM site_store_line l "
            "LEFT JOIN item i ON i.code=l.item_code WHERE l.doc_id=%s ORDER BY l.sort_order, l.id",
            [store_id]).fetchall()
        return {"doc": doc}

    @app.post("/api/site-stores", status_code=201)
    def create_site_store(body: SiteStoreIn, s=Session):
        db, user = s
        if user["role"] not in SITE_STORE_ROLES:
            raise HTTPException(403, "إنشاء محضر تشوين للمخزن والموقع والحسابات")
        if not db.execute("SELECT 1 FROM project WHERE id=%s", [body.project_id]).fetchone():
            raise HTTPException(400, "المشروع غير موجود")
        who = db.execute("SELECT username FROM app_user WHERE id=%s", [user["id"]]).fetchone()
        doc_id = db.execute(
            "INSERT INTO site_store_doc(doc_date, project_id, recipient, entity, notes, created_by) "
            "VALUES (%s,%s,%s,%s,%s,%s) RETURNING id",
            [body.doc_date, body.project_id, body.recipient.strip(), clean_text(body.entity),
             clean_text(body.notes), who["username"] if who else None]).fetchone()["id"]
        db.execute("UPDATE site_store_doc SET doc_no = 'TSW-' || to_char(doc_date,'YYYY') || '-' || "
                   "lpad(id::text, 3, '0') WHERE id=%s", [doc_id])
        order = 0
        for line in body.lines:
            order += 10
            db.execute(
                "INSERT INTO site_store_line(doc_id, item_code, description, uom, qty, unit_price, "
                "  grn_document_id, notes, sort_order) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                [doc_id, line.item_code or None, line.description.strip(), clean_text(line.uom),
                 line.qty, line.unit_price, line.grn_document_id, clean_text(line.notes), order])
        row = db.execute("SELECT doc_no FROM site_store_doc WHERE id=%s", [doc_id]).fetchone()
        return {"id": doc_id, "doc_no": row["doc_no"]}

    @app.delete("/api/site-stores/{store_id}")
    def delete_site_store(store_id: int, s=Session):
        db, user = s
        if user["role"] not in ("admin", "finance_mgr"):
            raise HTTPException(403, "حذف محضر التشوين للمدير فقط")
        db.execute("DELETE FROM site_store_doc WHERE id=%s", [store_id])
        return {"ok": True}

    # ================= وسم بيانات الاختبار كملغاة =================
    class VoidIn(BaseModel):
        documents: list[int] = Field(default_factory=list)
        parties: list[int] = Field(default_factory=list)
        projects: list[int] = Field(default_factory=list)
        reason: str = Field(default="بيانات اختبار", max_length=300)
        undo: bool = False

    @app.put("/api/admin/void")
    def void_records(body: VoidIn, s=Session):
        db, user = s
        if user["role"] != "admin":
            raise HTTPException(403, "وسم الإلغاء لمدير النظام فقط")
        flag = not body.undo
        who = db.execute("SELECT username FROM app_user WHERE id=%s", [user["id"]]).fetchone()
        who = who["username"] if who else None
        if flag:
            for did in body.documents:
                db.execute("INSERT INTO void_record(kind, ref_id, reason, created_by) "
                           "VALUES ('document', %s, %s, %s) ON CONFLICT DO NOTHING",
                           [did, body.reason, who])
            for pid in body.parties:
                db.execute("INSERT INTO void_record(kind, ref_id, reason, created_by) "
                           "VALUES ('party', %s, %s, %s) ON CONFLICT DO NOTHING",
                           [pid, body.reason, who])
            for pid in body.projects:
                db.execute("INSERT INTO void_record(kind, ref_id, reason, created_by) "
                           "VALUES ('project', %s, %s, %s) ON CONFLICT DO NOTHING",
                           [pid, body.reason, who])
        else:
            for did in body.documents:
                db.execute("DELETE FROM void_record WHERE kind='document' AND ref_id=%s", [did])
            for pid in body.parties:
                db.execute("DELETE FROM void_record WHERE kind='party' AND ref_id=%s", [pid])
            for pid in body.projects:
                db.execute("DELETE FROM void_record WHERE kind='project' AND ref_id=%s", [pid])
        return {"ok": True, "documents": len(body.documents), "parties": len(body.parties),
                "projects": len(body.projects),
                "voided": flag}

    # ================= تنظيف ترحيلات المستندات الملغاة =================
    @app.post("/api/admin/purge-voided-postings")
    def purge_voided_postings(confirm: str = "", s=Session):
        """يحذف قيود اليومية وحركات المخزن الخاصة بمستندات موسومة كملغاة (بيانات اختبار).

        المستندات نفسها تبقى في قاعدة البيانات كسجل تدقيق (void_record)، والحذف هنا
        لترحيلاتها فقط كي لا تظهر في الدفتر والأستاذ وميزان المراجعة والأرصدة.
        """
        db, user = s
        if user["role"] != "admin":
            raise HTTPException(403, "تنظيف القيود لمدير النظام فقط")
        if confirm != "purge-voided":
            raise HTTPException(400, "أرسل confirm=purge-voided للتأكيد")
        ids = [r["ref_id"] for r in db.execute(
            "SELECT ref_id FROM void_record WHERE kind='document'").fetchall()]
        before = db.execute("SELECT coalesce(sum(debit),0) AS d, coalesce(sum(credit),0) AS c "
                            "FROM journal_line").fetchone()
        if not ids:
            return {"ok": True, "documents": 0,
                    "debit": float(before["d"]), "credit": float(before["c"])}
        db.execute("SET LOCAL session_replication_role = replica")
        lines = db.execute("DELETE FROM journal_line WHERE entry_id IN "
                           "(SELECT id FROM journal_entry WHERE document_id = ANY(%s))", [ids]).rowcount
        entries = db.execute("DELETE FROM journal_entry WHERE document_id = ANY(%s)", [ids]).rowcount
        # إعادة بناء أرصدة المخزن من المستندات المرحّلة الباقية فقط (استلام + / صرف -)
        db.execute("DELETE FROM stock_balance")
        db.execute("""INSERT INTO stock_balance(item_code, warehouse_id, qty, value)
                      SELECT l.item_code, l.warehouse_id,
                             sum(CASE WHEN d.doc_type='GRN' THEN l.qty ELSE -l.qty END) AS q,
                             sum(CASE WHEN d.doc_type='GRN' THEN l.qty*l.unit_price
                                      ELSE -(l.qty*l.unit_price) END) AS v
                      FROM document_line l JOIN document d ON d.id=l.document_id
                      WHERE d.status='posted' AND d.doc_type IN ('GRN','ISSUE')
                      GROUP BY 1,2
                      HAVING sum(CASE WHEN d.doc_type='GRN' THEN l.qty ELSE -l.qty END) > 0""")
        after = db.execute("SELECT coalesce(sum(debit),0) AS d, coalesce(sum(credit),0) AS c, "
                           "count(*) AS n FROM journal_line").fetchone()
        return {"ok": True, "documents": len(ids), "entries_deleted": entries, "lines_deleted": lines,
                "debit_before": float(before["d"]), "credit_before": float(before["c"]),
                "debit_after": float(after["d"]), "credit_after": float(after["c"]),
                "lines_after": int(after["n"])}

    # ================= بنود التكلفة (cost_code) =================
    class CostCodeIn(BaseModel):
        project_id: int
        code: str = Field(min_length=1, max_length=20)
        name: str = Field(min_length=2, max_length=120)
        budget: Decimal = Field(default=Decimal(0), ge=0)

    @app.get("/api/cost-codes")
    def cost_codes(project_id: int | None = None, s=Session):
        db, _ = s
        return {"cost_codes": db.execute(
            "SELECT c.id, c.project_id, p.name AS project_name, c.code, c.name, c.budget "
            "FROM cost_code c JOIN project p ON p.id=c.project_id "
            "WHERE (%s::int IS NULL OR c.project_id=%s::int) ORDER BY c.project_id, c.code",
            [project_id, project_id]).fetchall()}

    @app.post("/api/cost-codes", status_code=201)
    def add_cost_code(body: CostCodeIn, s=Session):
        db, user = s
        if user["role"] not in ("admin", "finance_mgr"):
            raise HTTPException(403, "إضافة بنود التكلفة للمدير أو المدير المالي")
        row = db.execute("INSERT INTO cost_code(project_id, code, name, budget) VALUES (%s,%s,%s,%s) "
                         "ON CONFLICT (project_id, code) DO UPDATE SET name=EXCLUDED.name, "
                         "budget=EXCLUDED.budget RETURNING id, project_id, code, name, budget",
                         [body.project_id, body.code.strip(), body.name.strip(), body.budget]).fetchone()
        return row

    # ================= خطابات الضمان =================
    GUARANTEE_KIND = {"bid": "جدية عروض", "advance": "دفعة مقدمة",
                      "performance": "حسن تنفيذ", "final": "ضمان نهائي"}
    GUARANTEE_STATUS = {"active": "سارية", "released": "مُفرج عنها",
                        "claimed": "مُصادرة", "expired": "منتهية"}

    class GuaranteeIn(BaseModel):
        project_id: int
        bank_id: int
        kind: Literal["bid", "advance", "performance", "final"]
        amount: Decimal = Field(gt=0)
        cash_margin: Decimal = Field(default=Decimal(0), ge=0)
        expiry_date: date
        issue_date: date | None = None
        letter_no: str | None = Field(default=None, max_length=60)
        status: Literal["active", "released", "claimed", "expired"] = "active"
        notes: str | None = Field(default=None, max_length=400)

    @app.get("/api/guarantees")
    def guarantees(project_id: int | None = None, s=Session):
        db, user = s
        require_finance(user)
        rows = db.execute(
            "SELECT g.*, p.name AS project_name, b.name AS bank_name, "
            "  (g.expiry_date - current_date) AS days_left, "
            "  (SELECT count(*) FROM file_blob f WHERE f.entity_type='guarantee' AND f.entity_id=g.id) AS attachments "
            "FROM guarantee g LEFT JOIN project p ON p.id=g.project_id "
            "LEFT JOIN party b ON b.id=g.bank_id "
            "WHERE (%s::int IS NULL OR g.project_id=%s::int) "
            "ORDER BY g.expiry_date, g.id", [project_id, project_id]).fetchall()
        active = [r for r in rows if r["status"] == "active"]
        return {"guarantees": rows,
                "totals": {"count": len(rows), "active": len(active),
                           "amount": sum(float(r["amount"]) for r in rows),
                           "active_amount": sum(float(r["amount"]) for r in active),
                           "margin": sum(float(r["cash_margin"]) for r in active),
                           "expiring": len([r for r in active if r["days_left"] is not None and 0 <= r["days_left"] <= 60])},
                "kinds": GUARANTEE_KIND, "statuses": GUARANTEE_STATUS,
                "banks": db.execute("SELECT id, name FROM party WHERE kind='bank' ORDER BY name").fetchall(),
                "projects": db.execute(
                    "SELECT id, name FROM project p WHERE NOT EXISTS "
                    "  (SELECT 1 FROM void_record v WHERE v.kind='project' AND v.ref_id=p.id) "
                    "ORDER BY name").fetchall()}

    @app.post("/api/guarantees", status_code=201)
    def create_guarantee(body: GuaranteeIn, s=Session):
        db, user = s
        require_finance(user)
        row = db.execute(
            "INSERT INTO guarantee(project_id, bank_id, kind, amount, cash_margin, expiry_date, "
            "  issue_date, letter_no, status, notes) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id",
            [body.project_id, body.bank_id, body.kind, body.amount, body.cash_margin,
             body.expiry_date, body.issue_date, clean_text(body.letter_no), body.status,
             clean_text(body.notes)]).fetchone()
        return {"id": row["id"]}

    @app.put("/api/guarantees/{gid}")
    def update_guarantee(gid: int, body: GuaranteeIn, s=Session):
        db, user = s
        require_finance(user)
        db.execute(
            "UPDATE guarantee SET project_id=%s, bank_id=%s, kind=%s, amount=%s, cash_margin=%s, "
            "  expiry_date=%s, issue_date=%s, letter_no=%s, status=%s, notes=%s WHERE id=%s",
            [body.project_id, body.bank_id, body.kind, body.amount, body.cash_margin,
             body.expiry_date, body.issue_date, clean_text(body.letter_no), body.status,
             clean_text(body.notes), gid])
        return {"ok": True}

    @app.delete("/api/guarantees/{gid}")
    def delete_guarantee(gid: int, s=Session):
        db, user = s
        if user["role"] not in ("admin", "finance_mgr"):
            raise HTTPException(403, "حذف خطاب الضمان للمدير المالي أو مدير النظام")
        db.execute("DELETE FROM guarantee WHERE id=%s", [gid])
        return {"ok": True}

    # ================= المبيعات والعملاء =================
    @app.get("/api/customers")
    def customers(s=Session):
        db, user = s
        require_finance(user)
        rows = db.execute(
            "SELECT p.id, p.name, p.phone, p.tax_id, "
            "  coalesce((SELECT sum(l.debit - l.credit) FROM journal_line l "
            "     JOIN journal_entry e ON e.id=l.entry_id AND e.status='posted' "
            "     WHERE l.party_id=p.id AND l.account_code='12201'), 0) AS receivable, "
            "  coalesce((SELECT sum(l.debit - l.credit) FROM journal_line l "
            "     JOIN journal_entry e ON e.id=l.entry_id AND e.status='posted' "
            "     WHERE l.party_id=p.id AND l.account_code='12202'), 0) AS retention, "
            "  coalesce((SELECT sum(l.debit - l.credit) FROM journal_line l "
            "     JOIN journal_entry e ON e.id=l.entry_id AND e.status='posted' "
            "     WHERE l.party_id=p.id AND l.account_code LIKE '122%'), 0) AS balance, "
            "  coalesce((SELECT sum(dl.qty*dl.unit_price) FROM document dd "
            "     JOIN project pj ON pj.id=dd.project_id "
            "     JOIN document_line dl ON dl.document_id=dd.id "
            "     WHERE pj.client_id=p.id AND dd.status='posted' "
            "       AND dd.doc_type IN ('IPC','FINAL_IPC','VARIATION')), 0) AS invoiced, "
            "  coalesce((SELECT sum(dl.qty*dl.unit_price) FROM document dd "
            "     JOIN document_line dl ON dl.document_id=dd.id "
            "     WHERE dd.party_id=p.id AND dd.status='posted' AND dd.doc_type='RECEIPT'), 0) AS collected, "
            "  (SELECT max(e.entry_date) FROM journal_line l "
            "     JOIN journal_entry e ON e.id=l.entry_id AND e.status='posted' "
            "     WHERE l.party_id=p.id AND l.account_code LIKE '122%') AS last_move, "
            "  (SELECT count(*) FROM project pr WHERE pr.client_id=p.id) AS projects, "
            "  (SELECT coalesce(sum(pr.contract_value),0) FROM project pr WHERE pr.client_id=p.id) AS contract_value "
            "FROM party p WHERE p.kind='client' AND NOT EXISTS "
            "  (SELECT 1 FROM void_record v WHERE v.kind='party' AND v.ref_id=p.id) "
            "ORDER BY p.name").fetchall()
        totals = {"balance": sum(float(r["balance"]) for r in rows),
                  "receivable": sum(float(r["receivable"]) for r in rows),
                  "retention": sum(float(r["retention"]) for r in rows),
                  "invoiced": sum(float(r["invoiced"]) for r in rows),
                  "collected": sum(float(r["collected"]) for r in rows)}
        return {"customers": rows, "totals": totals}

    @app.get("/api/customer-statement")
    def customer_statement(party_id: int, date_from: date, date_to: date, s=Session):
        db, user = s
        require_finance(user)
        party = db.execute("SELECT id, name, phone, tax_id FROM party WHERE id=%s", [party_id]).fetchone()
        if not party:
            raise HTTPException(404, "العميل غير موجود")
        opening = db.execute(
            "SELECT coalesce(sum(l.debit - l.credit),0) AS v FROM journal_line l "
            "JOIN journal_entry e ON e.id=l.entry_id AND e.status='posted' "
            "WHERE l.party_id=%s AND l.account_code LIKE '122%%' AND e.entry_date < %s",
            [party_id, date_from]).fetchone()["v"]
        lines = db.execute(
            "SELECT e.id AS entry_id, e.entry_date, l.account_code, a.name AS account_name, "
            "  l.debit, l.credit, d.doc_no, d.id AS document_id, d.doc_type, pj.name AS project_name "
            "FROM journal_line l JOIN journal_entry e ON e.id=l.entry_id AND e.status='posted' "
            "JOIN account a ON a.code=l.account_code "
            "LEFT JOIN document d ON d.id=e.document_id LEFT JOIN project pj ON pj.id=l.project_id "
            "WHERE l.party_id=%s AND l.account_code LIKE '122%%' AND e.entry_date BETWEEN %s AND %s "
            "ORDER BY e.entry_date, e.id, l.id", [party_id, date_from, date_to]).fetchall()
        bal = float(opening)
        out = []
        for l in lines:
            bal += float(l["debit"]) - float(l["credit"])
            out.append({**l, "running": bal})
        return {"party": party, "opening": float(opening), "lines": out, "closing": bal,
                "period_debit": sum(float(l["debit"]) for l in lines),
                "period_credit": sum(float(l["credit"]) for l in lines)}

    @app.get("/api/sales-invoices")
    def sales_invoices(date_from: date | None = None, date_to: date | None = None, s=Session):
        db, user = s
        require_finance(user)
        year = date.today().year
        start = date_from or date(year, 1, 1)
        end = date_to or date(year, 12, 31)
        rows = db.execute(
            "SELECT d.id, d.doc_no, d.doc_type, d.doc_date, d.status, p.name AS project_name, "
            "  pt.name AS party_name, "
            "  (SELECT coalesce(sum(qty*unit_price),0) FROM document_line WHERE document_id=d.id) AS gross, "
            "  (SELECT coalesce(sum(cur_amount),0) FROM document_deduction WHERE document_id=d.id) AS deductions "
            "FROM document d LEFT JOIN project p ON p.id=d.project_id LEFT JOIN party pt ON pt.id=d.party_id "
            "WHERE d.doc_type IN ('IPC','FINAL_IPC','VARIATION','PRICE_DIFF') "
            "  AND NOT EXISTS (SELECT 1 FROM void_record v WHERE v.kind='document' AND v.ref_id=d.id) "
            "  AND d.doc_date BETWEEN %s AND %s ORDER BY d.doc_date DESC, d.id DESC LIMIT 300",
            [start, end]).fetchall()
        return {"invoices": rows, "date_from": start, "date_to": end,
                "totals": {"gross": sum(float(r["gross"]) for r in rows),
                           "deductions": sum(float(r["deductions"]) for r in rows)}}

    # ================= حسابات الاستيراد (Landed cost) =================
    IMPORT_ROLES = ("admin", "finance_mgr", "accountant", "procurement")

    class ImportLineIn(BaseModel):
        item_code: str | None = None
        description: str = Field(min_length=2, max_length=300)
        uom: str | None = Field(default=None, max_length=20)
        qty: Decimal = Field(gt=0)
        unit_price_fx: Decimal = Field(default=Decimal(0), ge=0)
        weight: Decimal = Field(default=Decimal(0), ge=0)
        sell_price: Decimal | None = None

    class ImportCostIn(BaseModel):
        cost_type: str = Field(min_length=2, max_length=40)
        description: str | None = Field(default=None, max_length=200)
        amount: Decimal = Field(gt=0)
        currency: str = Field(default="EGP", min_length=3, max_length=3)
        fx_rate: Decimal = Field(default=Decimal(1), gt=0)
        alloc_basis: Literal["value", "qty", "weight"] | None = None
        is_ours: bool | None = None

    class ImportShipmentIn(BaseModel):
        shipment_no: str = Field(min_length=1, max_length=40)
        supplier_id: int
        currency: str = Field(default="USD", min_length=3, max_length=3)
        fx_rate: Decimal = Field(default=Decimal(1), gt=0)
        ship_date: date | None = None
        arrival_date: date | None = None
        warehouse_id: int | None = None
        alloc_basis: Literal["value", "qty", "weight"] = "value"
        incoterm: str = Field(default="CIF", min_length=3, max_length=3)
        forwarder_ref: str | None = Field(default=None, max_length=120)
        notes: str | None = Field(default=None, max_length=500)
        lines: list[ImportLineIn] = Field(default_factory=list)
        costs: list[ImportCostIn] = Field(default_factory=list)

    class CostTypeIn(BaseModel):
        code: str = Field(min_length=2, max_length=40)
        name: str = Field(min_length=2, max_length=80)
        alloc_basis: Literal["value", "qty", "weight"] = "value"

    def _import_rows(db, shipment_id):
        return db.execute(
            "SELECT a.*, l.item_code, i.name AS item_name, "
            "  l.unit_price_fx, l.weight, l.sell_price "
            "FROM fn_import_alloc(%s) a "
            "JOIN import_shipment_line l ON l.id=a.line_id "
            "LEFT JOIN item i ON i.code=l.item_code "
            "ORDER BY l.sort_order, l.id", [shipment_id]).fetchall()

    @app.get("/api/import-shipments")
    def import_shipments(s=Session):
        db, user = s
        if user["role"] not in IMPORT_ROLES:
            raise HTTPException(403, "شاشة الاستيراد للمشتريات والحسابات")
        rows = db.execute(
            "SELECT s.*, pt.name AS supplier_name, w.name AS warehouse_name, "
            "  (SELECT coalesce(sum(qty*unit_price_fx),0) FROM import_shipment_line WHERE shipment_id=s.id) AS goods_fx, "
            "  (SELECT coalesce(sum(amount_egp),0) FROM import_cost WHERE shipment_id=s.id) AS costs_egp, "
            "  (SELECT count(*) FROM import_shipment_line WHERE shipment_id=s.id) AS line_count "
            "FROM import_shipment s LEFT JOIN party pt ON pt.id=s.supplier_id "
            "LEFT JOIN warehouse w ON w.id=s.warehouse_id "
            "ORDER BY coalesce(s.arrival_date, s.ship_date) DESC NULLS LAST, s.id DESC LIMIT 200",
            ).fetchall()
        out = []
        for r in rows:
            goods_egp = float(r["goods_fx"]) * float(r["fx_rate"])
            costs = float(r["costs_egp"])
            out.append({**r, "goods_egp": round(goods_egp, 2),
                        "landed_egp": round(goods_egp + costs, 2),
                        "cost_ratio": (costs / goods_egp * 100) if goods_egp else None})
        totals = {"count": len(out),
                  "goods": sum(x["goods_egp"] for x in out if x["status"] != "void"),
                  "costs": sum(float(x["costs_egp"]) for x in out if x["status"] != "void"),
                  "landed": sum(x["landed_egp"] for x in out if x["status"] != "void")}
        return {"shipments": out, "totals": totals,
                "cost_types": db.execute("SELECT code, name, alloc_basis FROM import_cost_type "
                                         "WHERE is_active ORDER BY sort_order, name").fetchall(),
                "incoterms": db.execute("SELECT term, name_ar, included_types FROM incoterm_rule "
                                        "ORDER BY term").fetchall(),
                "suppliers": db.execute("SELECT id, name FROM party WHERE kind IN ('supplier') "
                                        "ORDER BY name").fetchall(),
                "warehouses": db.execute("SELECT id, name FROM warehouse ORDER BY name").fetchall()}

    @app.get("/api/import-shipments/{sid}")
    def import_shipment_detail(sid: int, s=Session):
        db, user = s
        if user["role"] not in IMPORT_ROLES:
            raise HTTPException(403, "شاشة الاستيراد للمشتريات والحسابات")
        head = db.execute(
            "SELECT s.*, pt.name AS supplier_name, w.name AS warehouse_name FROM import_shipment s "
            "LEFT JOIN party pt ON pt.id=s.supplier_id LEFT JOIN warehouse w ON w.id=s.warehouse_id "
            "WHERE s.id=%s", [sid]).fetchone()
        if not head:
            raise HTTPException(404, "الشحنة غير موجودة")
        lines = db.execute("SELECT * FROM import_shipment_line WHERE shipment_id=%s "
                           "ORDER BY sort_order, id", [sid]).fetchall()
        costs = db.execute(
            "SELECT c.*, t.name AS type_name FROM import_cost c "
            "LEFT JOIN import_cost_type t ON t.code=c.cost_type "
            "WHERE c.shipment_id=%s ORDER BY c.sort_order, c.id", [sid]).fetchall()
        alloc = _import_rows(db, sid)
        goods = sum(float(r["goods_egp"]) for r in alloc)
        costs_total = sum(float(r["cost_egp"]) for r in alloc)
        top = max(alloc, key=lambda r: float(r["cost_egp"]), default=None)
        rule = db.execute("SELECT term, name_ar, included_types FROM incoterm_rule WHERE term=%s",
                          [head["incoterm"]]).fetchone() or {"term": head["incoterm"], "name_ar": head["incoterm"],
                                                             "included_types": []}
        included = set(rule["included_types"] or [])
        inside, ours = [], []
        for c in costs:
            flag = c["is_ours"] if c["is_ours"] is not None else (c["cost_type"] not in included)
            (ours if flag else inside).append({**c, "ours": flag})
        return {"shipment": head, "incoterm": rule, "costs_included": inside, "costs_ours": ours,
                "lines": lines, "costs": costs, "alloc": alloc,
                "totals": {"goods": round(goods, 2), "costs": round(costs_total, 2),
                           "landed": round(goods + costs_total, 2),
                           "ratio": (costs_total / goods * 100) if goods else None,
                           "top_item": (top["description"] if top else None),
                           "top_cost": (float(top["cost_egp"]) if top else 0)}}

    @app.post("/api/import-shipments", status_code=201)
    def create_import_shipment(body: ImportShipmentIn, s=Session):
        db, user = s
        if user["role"] not in IMPORT_ROLES:
            raise HTTPException(403, "إنشاء شحنة استيراد للمشتريات والحسابات")
        who = db.execute("SELECT username FROM app_user WHERE id=%s", [user["id"]]).fetchone()
        sid = db.execute(
            "INSERT INTO import_shipment(shipment_no, supplier_id, currency, fx_rate, ship_date, "
            "  arrival_date, warehouse_id, alloc_basis, incoterm, forwarder_ref, notes, created_by) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id",
            [body.shipment_no.strip(), body.supplier_id, body.currency.upper(), body.fx_rate,
             body.ship_date, body.arrival_date, body.warehouse_id, body.alloc_basis,
             body.incoterm.upper(), clean_text(body.forwarder_ref),
             clean_text(body.notes), who["username"] if who else None]).fetchone()["id"]
        order = 0
        for line in body.lines:
            order += 10
            db.execute(
                "INSERT INTO import_shipment_line(shipment_id, item_code, description, uom, qty, "
                "  unit_price_fx, weight, sell_price, sort_order) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                [sid, line.item_code or None, line.description.strip(), clean_text(line.uom),
                 line.qty, line.unit_price_fx, line.weight, line.sell_price, order])
        order = 0
        for cost in body.costs:
            order += 10
            amount_egp = round(float(cost.amount) * float(cost.fx_rate), 2)
            db.execute(
                "INSERT INTO import_cost(shipment_id, cost_type, description, amount, currency, "
                "  fx_rate, amount_egp, alloc_basis, is_ours, sort_order) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                [sid, cost.cost_type, clean_text(cost.description), cost.amount,
                 cost.currency.upper(), cost.fx_rate, amount_egp, cost.alloc_basis,
                 cost.is_ours, order])
        return {"id": sid}

    @app.post("/api/import-shipments/{sid}/approve")
    def approve_import_shipment(sid: int, s=Session):
        db, user = s
        if user["role"] not in ("admin", "finance_mgr"):
            raise HTTPException(403, "اعتماد الشحنة للمدير المالي أو مدير النظام")
        st = db.execute("SELECT status FROM import_shipment WHERE id=%s", [sid]).fetchone()
        if not st:
            raise HTTPException(404, "الشحنة غير موجودة")
        if st["status"] != "draft":
            raise HTTPException(400, "الشحنة ليست مسودة")
        db.execute("UPDATE import_shipment SET status='approved' WHERE id=%s", [sid])
        return {"status": "approved"}

    @app.post("/api/import-shipments/{sid}/post")
    def post_import_shipment_api(sid: int, s=Session):
        db, user = s
        if user["role"] not in ("admin", "finance_mgr"):
            raise HTTPException(403, "ترحيل الشحنة للمدير المالي أو مدير النظام")
        st = db.execute("SELECT status FROM import_shipment WHERE id=%s", [sid]).fetchone()
        if not st:
            raise HTTPException(404, "الشحنة غير موجودة")
        if st["status"] != "approved":
            raise HTTPException(400, "اعتمد الشحنة أولاً")
        entry = db.execute("SELECT post_import_shipment(%s) AS e", [sid]).fetchone()["e"]
        return {"status": "posted", "entry_id": entry}

    @app.post("/api/import-shipments/{sid}/void")
    def void_import_shipment_api(sid: int, s=Session):
        db, user = s
        if user["role"] not in ("admin", "finance_mgr"):
            raise HTTPException(403, "إلغاء الشحنة للمدير المالي أو مدير النظام")
        entry = db.execute("SELECT void_import_shipment(%s) AS e", [sid]).fetchone()["e"]
        return {"status": "void", "entry_id": entry}

    @app.delete("/api/import-shipments/{sid}")
    def delete_import_shipment(sid: int, s=Session):
        db, user = s
        if user["role"] not in ("admin", "finance_mgr"):
            raise HTTPException(403, "حذف الشحنة للمدير فقط")
        st = db.execute("SELECT status FROM import_shipment WHERE id=%s", [sid]).fetchone()
        if not st:
            raise HTTPException(404, "الشحنة غير موجودة")
        if st["status"] == "posted":
            raise HTTPException(400, "الشحنة مرحّلة — استخدم الإلغاء لعكسها")
        db.execute("DELETE FROM import_shipment WHERE id=%s", [sid])
        return {"ok": True}

    @app.delete("/api/admin/stock/zero-rows")
    def delete_zero_stock_rows(s=Session):
        """حذف سطور أرصدة المخزون الصفرية (بقايا اختبارات) — للمدير فقط."""
        db, user = s
        if user["role"] != "admin":
            raise HTTPException(403, "لمدير النظام فقط")
        rows = db.execute("DELETE FROM stock_balance WHERE qty = 0 AND value = 0 RETURNING item_code, "
                          "warehouse_id").fetchall()
        return {"deleted": len(rows), "rows": rows}

    @app.post("/api/import-cost-types", status_code=201)
    def create_cost_type(body: CostTypeIn, s=Session):
        db, user = s
        if user["role"] not in ("admin", "finance_mgr", "accountant", "procurement"):
            raise HTTPException(403, "غير مصرح")
        db.execute(
            "INSERT INTO import_cost_type(code, name, alloc_basis, sort_order) "
            "VALUES (%s,%s,%s, (SELECT coalesce(max(sort_order),0)+1 FROM import_cost_type)) "
            "ON CONFLICT (code) DO UPDATE SET name=excluded.name, alloc_basis=excluded.alloc_basis",
            [body.code.strip().lower().replace(" ", "_"), body.name.strip(), body.alloc_basis])
        return {"ok": True}
