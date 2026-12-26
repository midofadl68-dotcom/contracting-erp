# -*- coding: utf-8 -*-
"""المساعد الذكي داخل النظام — طبقة قراءة فقط + فحص النظام.

قواعد صارمة:
  - لا كتابة ولا ترحيل ولا إرسال. كل الأدوات SELECT فقط.
  - مفتاح الـAPI يُقرأ من متغير البيئة (ANTHROPIC_API_KEY أو OPENAI_API_KEY)،
    ولا يُحفظ في الريبو ولا يُعرض في الواجهة ولا يُعاد في أي رد.
  - بناء النداء للموديل يتوقف حتى يوجد المفتاح: الواجهة تعمل وتقول «غير مفعّل».
"""
from __future__ import annotations

import os
from datetime import date, timedelta

from fastapi import HTTPException
from pydantic import BaseModel, Field

class AskIn(BaseModel):
    """سؤال المستخدم للمساعد (قراءة فقط)."""
    question: str = Field(min_length=2, max_length=1000)
    thread_id: int | None = None


PROVIDERS = (("ANTHROPIC_API_KEY", "anthropic"), ("OPENAI_API_KEY", "openai"))
MODEL_DEFAULT = {"anthropic": "claude-sonnet-4-5", "openai": "gpt-4.1"}


def _provider():
    for env, name in PROVIDERS:
        if os.environ.get(env):
            return name
    return None


def install(app):
    from app import Session, require_finance

    # ---------- طبقة الأدوات: استعلامات ثابتة للقراءة فقط ----------
    TOOLS = {}

    def tool(name, title, sql):
        TOOLS[name] = {"name": name, "title": title, "sql": sql}
        return name

    tool("receivables", "أرصدة العملاء والمحتجزات", """
        SELECT p.name AS client,
               round(coalesce(sum(CASE WHEN l.account_code='12201' THEN l.debit-l.credit END),0),2) AS receivable,
               round(coalesce(sum(CASE WHEN l.account_code='12202' THEN l.debit-l.credit END),0),2) AS retention
        FROM party p
        LEFT JOIN journal_line l ON l.party_id=p.id
        LEFT JOIN journal_entry e ON e.id=l.entry_id AND e.status='posted'
        WHERE p.kind='client' AND NOT EXISTS (SELECT 1 FROM void_record v WHERE v.kind='party' AND v.ref_id=p.id)
        GROUP BY p.id, p.name ORDER BY receivable DESC""")

    tool("payables", "أرصدة الموردين ومقاولي الباطن", """
        SELECT p.name AS party, p.kind,
               round(coalesce(sum(l.credit-l.debit),0),2) AS payable
        FROM party p
        LEFT JOIN journal_line l ON l.party_id=p.id AND l.account_code LIKE '211%'
        LEFT JOIN journal_entry e ON e.id=l.entry_id AND e.status='posted'
        WHERE p.kind IN ('supplier','subcontractor')
        GROUP BY p.id, p.name, p.kind HAVING coalesce(sum(l.credit-l.debit),0) <> 0
        ORDER BY payable DESC""")

    tool("project_costs", "تكاليف وإيراد المشروعات", """
        SELECT pr.name AS project,
               round(coalesce(sum(CASE WHEN a.code LIKE '4%' THEN l.credit-l.debit END),0),2) AS revenue,
               round(coalesce(sum(CASE WHEN a.code LIKE '5%' OR a.code LIKE '6%' THEN l.debit-l.credit END),0),2) AS cost
        FROM project pr
        LEFT JOIN journal_line l ON l.project_id=pr.id
        LEFT JOIN journal_entry e ON e.id=l.entry_id AND e.status='posted'
        LEFT JOIN account a ON a.code=l.account_code
        WHERE NOT EXISTS (SELECT 1 FROM void_record v WHERE v.kind='project' AND v.ref_id=pr.id)
        GROUP BY pr.id, pr.name ORDER BY revenue DESC""")

    tool("ipcs", "المستخلصات", """
        SELECT d.doc_no, d.doc_date, d.status, pr.name AS project,
               round((SELECT coalesce(sum(qty*unit_price),0) FROM document_line WHERE document_id=d.id),2) AS gross,
               round((SELECT coalesce(sum(cur_amount),0) FROM document_deduction WHERE document_id=d.id),2) AS deductions
        FROM document d LEFT JOIN project pr ON pr.id=d.project_id
        WHERE d.doc_type IN ('IPC','FINAL_IPC')
          AND NOT EXISTS (SELECT 1 FROM void_record v WHERE v.kind='document' AND v.ref_id=d.id)
        ORDER BY d.doc_date DESC LIMIT 50""")

    tool("cheques_due", "شيكات مستحقة قريبًا", """
        SELECT direction, cheque_no, due_date, amount, status,
               (due_date - current_date) AS days_left
        FROM cheque WHERE status IN ('under_collection','issued')
          AND due_date <= current_date + 30 ORDER BY due_date""")

    tool("tax_periods", "حركة حسابات الضرائب", """
        SELECT a.code, a.name,
               round(coalesce(sum(l.credit-l.debit),0),2) AS balance
        FROM account a
        LEFT JOIN journal_line l ON l.account_code=a.code
        LEFT JOIN journal_entry e ON e.id=l.entry_id AND e.status='posted'
        WHERE a.code IN ('21301','21302','21303','21304','21305','21306','12501','12502')
        GROUP BY a.code, a.name ORDER BY a.code""")

    tool("stock", "أرصدة المخزون", """
        SELECT i.name AS item, b.qty, round(b.value,2) AS value, w.name AS warehouse
        FROM stock_balance b LEFT JOIN item i ON i.code=b.item_code
        LEFT JOIN warehouse w ON w.id=b.warehouse_id
        WHERE b.qty <> 0 OR b.value <> 0 ORDER BY b.value DESC LIMIT 100""")

    tool("budget_vs_actual", "الموازنة مقابل الفعلي", """
        SELECT pr.name AS project, b.account_code, a.name AS account,
               round(sum(b.amount),2) AS budget
        FROM budget_line b JOIN project pr ON pr.id=b.project_id
        LEFT JOIN account a ON a.code=b.account_code
        GROUP BY pr.name, b.account_code, a.name ORDER BY budget DESC LIMIT 100""")

    # ---------- فحص النظام ----------
    def run_checks(db):
        today = date.today()
        out = []

        def add(key, title, severity, rows, amount_key=None, hint=""):
            amount = sum(float(r[amount_key]) for r in rows) if amount_key and rows else None
            out.append({"key": key, "title": title, "severity": severity, "count": len(rows),
                        "amount": amount, "items": rows[:5], "hint": hint})

        add("unbalanced", "قيود غير متوازنة", "high",
            db.execute("SELECT e.id, e.entry_date, "
                       " round(coalesce(sum(l.debit),0)-coalesce(sum(l.credit),0),2) AS diff "
                       "FROM journal_entry e LEFT JOIN journal_line l ON l.entry_id=e.id "
                       "WHERE e.status='posted' GROUP BY e.id, e.entry_date "
                       "HAVING coalesce(sum(l.debit),0) <> coalesce(sum(l.credit),0)").fetchall(),
            hint="قيد مرحّل مدينه لا يساوي دائنه — يحتاج مراجعة فورية")

        add("unposted", "مستندات معتمدة لم تُرحّل", "medium",
            db.execute("SELECT id, doc_no, doc_type, doc_date FROM document "
                       "WHERE status='approved' AND NOT EXISTS "
                       "  (SELECT 1 FROM void_record v WHERE v.kind='document' AND v.ref_id=document.id) "
                       "ORDER BY doc_date").fetchall(),
            hint="مستند معتمد لم يدخل الدفاتر بعد")

        add("tax_due", "إقرارات ضريبية متأخرة أو مستحقة خلال ١٤ يوم", "high",
            db.execute(
                "WITH periods AS ("
                "  SELECT r.tax_key, r.name, r.period_type, r.due_days_after, r.month_offset, r.due_day, "
                "    f.filed_on, f.paid_on "
                "  FROM tax_due_rule r LEFT JOIN tax_filing f ON f.tax_key=r.tax_key "
                "    AND f.period_start = date_trunc('month', current_date)::date - interval '1 month') "
                "SELECT tax_key, name, "
                "  coalesce(due_days_after, 15) AS due_in_days, "
                "  (current_date - (date_trunc('month', current_date)::date - interval '1 month')::date) AS elapsed "
                "FROM periods WHERE paid_on IS NULL").fetchall(),
            hint="راجع شاشة الضرائب — إقرار لم يُقدَّم أو لم يُسدَّد")

        add("drafts", "مسودات قديمة (أكثر من 7 أيام)", "low",
            db.execute("SELECT id, doc_no, doc_type, doc_date FROM document "
                       "WHERE status='draft' AND doc_date < current_date - 7 AND NOT EXISTS "
                       "  (SELECT 1 FROM void_record v WHERE v.kind='document' AND v.ref_id=document.id) "
                       "ORDER BY doc_date").fetchall(),
            hint="مسودات راكدة — أكمِلها أو ألغِها")

        add("overdue_ar", "مستخلصات غير محصّلة (أقدم من 30 يومًا)", "high",
            db.execute("SELECT d.id, d.doc_no, d.doc_date, pr.name AS project, "
                       " round((SELECT coalesce(sum(qty*unit_price),0) FROM document_line WHERE document_id=d.id),2) AS amount "
                       "FROM document d LEFT JOIN project pr ON pr.id=d.project_id "
                       "WHERE d.doc_type IN ('IPC','FINAL_IPC') AND d.status='posted' "
                       "  AND d.doc_date < current_date - 30 AND NOT EXISTS "
                       "  (SELECT 1 FROM void_record v WHERE v.kind='document' AND v.ref_id=d.id) "
                       "ORDER BY d.doc_date").fetchall(), "amount",
            hint="مستخلص مرحّل بقاله أكثر من شهر — راجع التحصيل")

        add("cheques_soon", "شيكات تستحق خلال 14 يومًا", "medium",
            db.execute("SELECT direction, cheque_no, due_date, amount, status FROM cheque "
                       "WHERE status IN ('under_collection','issued') "
                       "  AND due_date BETWEEN current_date AND current_date + 14 "
                       "ORDER BY due_date").fetchall(), "amount",
            hint="جهّز التحصيل أو السداد")

        add("cheques_overdue", "شيكات صادرة متأخرة", "high",
            db.execute("SELECT cheque_no, due_date, amount FROM cheque "
                       "WHERE direction='out' AND status='issued' AND due_date < current_date "
                       "ORDER BY due_date").fetchall(), "amount",
            hint="شيك صادر فات ميعاده ولم يُسجّل سداده")

        add("periods_open", "فترات مالية منتهية وما زالت مفتوحة", "medium",
            db.execute("SELECT id, start_date, end_date FROM fiscal_period "
                       "WHERE is_open AND end_date < current_date ORDER BY end_date").fetchall(),
            hint="أقفل الفترة بعد التأكد من ترحيل كل قيودها")

        add("boq_missing", "مشروعات معتمدة بلا مقايسة", "medium",
            db.execute("SELECT pr.id, pr.name FROM project pr "
                       "WHERE pr.contract_status='approved' "
                       "  AND NOT EXISTS (SELECT 1 FROM boq_line b WHERE b.project_id=pr.id) "
                       "  AND NOT EXISTS (SELECT 1 FROM void_record v WHERE v.kind='project' AND v.ref_id=pr.id) "
                       "ORDER BY pr.name").fetchall(),
            hint="أدخل المقايسة لتقدر تعمل مستخلصات بنِسَب وكميات")

        add("tax_due", "ضرائب مستحقة أو متأخرة", "high",
            db.execute("SELECT a.code, a.name, round(coalesce(sum(l.credit-l.debit),0),2) AS amount "
                       "FROM account a JOIN journal_line l ON l.account_code=a.code "
                       "JOIN journal_entry e ON e.id=l.entry_id AND e.status='posted' "
                       "WHERE a.code IN ('21301','21302','21303','21304','21305','21306') "
                       "GROUP BY a.code, a.name HAVING coalesce(sum(l.credit-l.debit),0) > 0").fetchall(),
            "amount", hint="راجع شاشة الضرائب لمواعيد الإقرارات")

        add("negative_stock", "أرصدة مخزون سالبة", "high",
            db.execute("SELECT b.item_code, i.name, b.qty FROM stock_balance b "
                       "LEFT JOIN item i ON i.code=b.item_code WHERE b.qty < 0").fetchall(),
            hint="صرف أكثر من الرصيد — راجع حركات المخزن")

        add("import_pending", "شحنات استيراد معتمدة لم تُرحّل", "medium",
            db.execute("SELECT id, shipment_no, arrival_date FROM import_shipment "
                       "WHERE status='approved' ORDER BY arrival_date").fetchall(),
            hint="ترحيل الشحنة يرفع المخزون بالتكلفة النهائية")

        return {"today": today, "checks": out,
                "findings": sum(1 for c in out if c["count"] > 0),
                "high": sum(1 for c in out if c["count"] > 0 and c["severity"] == "high")}

    @app.get("/api/assistant/status")
    def assistant_status(s=Session):
        db, user = s
        provider = _provider()
        return {"enabled": provider is not None, "provider": provider,
                "model": MODEL_DEFAULT.get(provider) if provider else None,
                "read_only": True,
                "tools": [{"name": t["name"], "title": t["title"]} for t in TOOLS.values()],
                "note": "القراءة فقط — المساعد لا يقيّد ولا يرسل ولا يعدّل أي مستند."}

    @app.get("/api/assistant/checks")
    def assistant_checks(s=Session):
        db, user = s
        require_finance(user)
        return run_checks(db)

    @app.get("/api/assistant/tool/{name}")
    def assistant_tool(name: str, s=Session):
        db, user = s
        require_finance(user)
        t = TOOLS.get(name)
        if not t:
            raise HTTPException(404, "أداة غير معروفة")
        return {"name": name, "title": t["title"], "rows": db.execute(t["sql"]).fetchall()}

    @app.post("/api/assistant/ask")
    def assistant_ask(body: AskIn, s=Session):
        db, user = s
        require_finance(user)
        provider = _provider()
        who = db.execute("SELECT username FROM app_user WHERE id=%s", [user["id"]]).fetchone()
        tid = body.thread_id
        if not tid:
            tid = db.execute("INSERT INTO assistant_thread(title, created_by) VALUES (%s,%s) RETURNING id",
                             [body.question[:60], who["username"] if who else None]).fetchone()["id"]
        db.execute("INSERT INTO assistant_message(thread_id, role, body) VALUES (%s,'user',%s)",
                   [tid, body.question])
        if not provider:
            raise HTTPException(503, "المساعد غير مفعّل بعد: مفتاح الـAPI لم يُضبط على السيرفر. "
                                     "تقدر تستخدم «فحص النظام» والأدوات الجاهزة من غير مفتاح.")
        raise HTTPException(501, "نداء الموديل لم يُبنَ بعد — جاهز للتفعيل عند وصول المفتاح.")

    @app.get("/api/assistant/threads")
    def assistant_threads(s=Session):
        db, user = s
        require_finance(user)
        return {"threads": db.execute(
            "SELECT t.id, t.title, t.created_at, "
            "  (SELECT count(*) FROM assistant_message m WHERE m.thread_id=t.id) AS messages "
            "FROM assistant_thread t ORDER BY t.created_at DESC LIMIT 30").fetchall()}
