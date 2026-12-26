# -*- coding: utf-8 -*-
"""التصنيع — قوائم المكونات وأوامر التشغيل (صرف خامات، تحميل أجور، استلام إنتاج تام).

يُركَّب على app.py في آخر الملف:  import manufacturing_extra; manufacturing_extra.install(app)

المنطق المحاسبي كله في دوال القاعدة الموجودة في sql/manufacturing_posting.sql:
post_issue (ISSUE مع work_order_id) / post_conversion (MFG_CONVERT) / post_production (MFG_RECEIPT).
هذا الملف ينشئ المستندات كمسودات فقط؛ الاعتماد والترحيل يمرّان على نفس المسار المعتاد
(guard_perm: لا يعتمد المنشئ مستنده).
"""
from datetime import date
from decimal import Decimal

from fastapi import HTTPException
from pydantic import BaseModel, Field

MANUFACTURED_ACCOUNT = "12305"   # إنتاج تام


class BomLineIn(BaseModel):
    component_code: str = Field(min_length=1, max_length=40)
    qty_per_unit: Decimal = Field(gt=0)


class BomIn(BaseModel):
    lines: list[BomLineIn] = Field(default_factory=list)
    make_manufactured: bool = True


class WorkOrderIn(BaseModel):
    product_code: str = Field(min_length=1, max_length=40)
    planned_qty: Decimal = Field(gt=0)
    project_id: int | None = None
    wo_no: str | None = Field(default=None, max_length=40)


class IssueIn(BaseModel):
    warehouse_id: int | None = None
    qty: Decimal | None = None          # افتراضيًا: المتبقي من الكمية المخططة


class ConvertIn(BaseModel):
    hours: Decimal = Field(gt=0)
    rate: Decimal = Field(gt=0)
    warehouse_id: int | None = None
    project_id: int | None = None


class ReceiveIn(BaseModel):
    good_qty: Decimal = Field(gt=0)
    abnormal_qty: Decimal = Field(default=Decimal(0), ge=0)
    warehouse_id: int


def install(app):
    from app import Session

    # ---------- أدوات داخلية ----------
    def _wo(db, wo_id: int):
        w = db.execute("SELECT * FROM work_order WHERE id=%s", [wo_id]).fetchone()
        if not w:
            raise HTTPException(404, "أمر التشغيل غير موجود")
        return w

    def _next_no(db, prefix: str, table: str, column: str) -> str:
        n = db.execute(f"SELECT count(*) AS c FROM {table}").fetchone()["c"] + 1
        while True:
            no = f"{prefix}-{date.today():%y%m}-{n:03d}"
            if not db.execute(f"SELECT 1 FROM {table} WHERE {column}=%s", [no]).fetchone():
                return no
            n += 1

    def _new_doc(db, doc_type: str, doc_no: str, project_id, **extra) -> int:
        cols = {"doc_type": doc_type, "doc_no": doc_no, "doc_date": date.today(),
                "project_id": project_id, **extra}
        row = db.execute(
            "INSERT INTO document (" + ",".join(cols) + ") VALUES ("
            + ",".join(["%s"] * len(cols)) + ") RETURNING id", list(cols.values())).fetchone()
        return row["id"]

    def _add_line(db, doc_id: int, item_code: str, qty, warehouse_id, work_order_id,
                  unit_price=0, project_id=None):
        db.execute("INSERT INTO document_line(document_id,item_code,qty,warehouse_id,work_order_id,"
                   "unit_price,project_id) VALUES (%s,%s,%s,%s,%s,%s,%s)",
                   [doc_id, item_code, qty, warehouse_id, work_order_id, unit_price, project_id])

    def _main_wh(db) -> int | None:
        r = db.execute("SELECT id FROM warehouse ORDER BY (project_id IS NOT NULL), id LIMIT 1").fetchone()
        return r["id"] if r else None

    # ================= قوائم المكونات =================
    @app.get("/api/manufacturing/boms")
    def boms(s=Session):
        db, _ = s
        rows = db.execute("""
            SELECT i.code, i.name, i.uom, i.stock_account, count(*) AS components,
                   round(coalesce(sum(b.qty_per_unit * coalesce(c.cost, 0)), 0), 2) AS unit_cost
              FROM bom b
              JOIN item i ON i.code = b.product_code
              LEFT JOIN LATERAL (
                   SELECT CASE WHEN sum(sb.qty) > 0 THEN sum(sb.value) / sum(sb.qty) END AS cost
                     FROM stock_balance sb WHERE sb.item_code = b.component_code) c ON true
             GROUP BY i.code, i.name, i.uom, i.stock_account
             ORDER BY i.name""").fetchall()
        return {"boms": rows}

    @app.get("/api/manufacturing/boms/{code}")
    def bom_detail(code: str, s=Session):
        db, _ = s
        prod = db.execute("SELECT code, name, uom, stock_account FROM item WHERE code=%s",
                          [code]).fetchone()
        if not prod:
            raise HTTPException(404, "الصنف غير موجود")
        lines = db.execute("""
            SELECT b.component_code, i.name, i.uom, b.qty_per_unit,
                   coalesce(c.qty, 0) AS stock_qty,
                   coalesce(c.cost, 0) AS unit_cost,
                   round(b.qty_per_unit * coalesce(c.cost, 0), 2) AS line_cost
              FROM bom b
              JOIN item i ON i.code = b.component_code
              LEFT JOIN LATERAL (
                   SELECT sum(sb.qty) AS qty,
                          CASE WHEN sum(sb.qty) > 0 THEN sum(sb.value) / sum(sb.qty) END AS cost
                     FROM stock_balance sb WHERE sb.item_code = b.component_code) c ON true
             WHERE b.product_code = %s ORDER BY i.name""", [code]).fetchall()
        return {"product": prod, "lines": lines,
                "unit_cost": sum(float(x["line_cost"] or 0) for x in lines)}

    @app.put("/api/manufacturing/boms/{code}")
    def save_bom(code: str, body: BomIn, s=Session):
        db, user = s
        if user["role"] not in ("admin", "finance_mgr", "procurement"):
            raise HTTPException(403, "تعديل قوائم المكونات للمدير أو المشتريات فقط")
        if not db.execute("SELECT 1 FROM item WHERE code=%s", [code]).fetchone():
            raise HTTPException(404, "الصنف غير موجود")
        seen = set()
        for ln in body.lines:
            if ln.component_code == code:
                raise HTTPException(400, "لا يمكن أن يكون المنتج مكوّنًا لنفسه")
            if ln.component_code in seen:
                raise HTTPException(400, f"المكوّن مكرر: {ln.component_code}")
            if not db.execute("SELECT 1 FROM item WHERE code=%s", [ln.component_code]).fetchone():
                raise HTTPException(400, f"مكوّن غير موجود: {ln.component_code}")
            seen.add(ln.component_code)
        db.execute("DELETE FROM bom WHERE product_code=%s", [code])
        for ln in body.lines:
            db.execute("INSERT INTO bom(product_code,component_code,qty_per_unit) VALUES (%s,%s,%s)",
                       [code, ln.component_code, ln.qty_per_unit])
        db.execute("UPDATE item SET stock_account=%s WHERE code=%s",
                   [MANUFACTURED_ACCOUNT if body.make_manufactured else None, code])
        return {"ok": True, "components": len(body.lines)}

    @app.delete("/api/manufacturing/boms/{code}")
    def delete_bom(code: str, s=Session):
        db, user = s
        if user["role"] not in ("admin", "finance_mgr", "procurement"):
            raise HTTPException(403, "حذف قائمة المكونات للمدير أو المشتريات فقط")
        if db.execute("SELECT 1 FROM document_line l JOIN work_order w ON w.id=l.work_order_id "
                      "JOIN document d ON d.id=l.document_id "
                      "WHERE w.product_code=%s AND d.doc_type='ISSUE' AND d.status<>'posted' LIMIT 1",
                      [code]).fetchone():
            raise HTTPException(409, "توجد أوامر تشغيل مفتوحة على هذا المنتج")
        db.execute("DELETE FROM bom WHERE product_code=%s", [code])
        return {"ok": True}

    # ================= أوامر التشغيل =================
    @app.get("/api/manufacturing/work-orders")
    def work_orders(s=Session):
        db, _ = s
        rows = db.execute("""
            SELECT w.id, w.wo_no, w.product_code, i.name AS product, i.uom, w.planned_qty,
                   w.wip_cost, w.is_closed, w.project_id, p.name AS project,
                   coalesce((SELECT sum(l.qty) FROM document_line l JOIN document d ON d.id=l.document_id
                              WHERE l.work_order_id=w.id AND d.doc_type='ISSUE' AND d.status='posted'),0) AS issued_qty,
                   coalesce((SELECT min(l.qty / nullif(b.qty_per_unit,0)) FROM document_line l
                              JOIN document d ON d.id=l.document_id
                              JOIN bom b ON b.product_code=w.product_code AND b.component_code=l.item_code
                              WHERE l.work_order_id=w.id AND d.doc_type='ISSUE' AND d.status='posted'),0) AS issued_units,
                   coalesce((SELECT sum(l.qty) FROM document_line l JOIN document d ON d.id=l.document_id
                              WHERE l.work_order_id=w.id AND d.doc_type='MFG_RECEIPT' AND d.status='posted'),0) AS produced_qty,
                   coalesce((SELECT sum(l.qty*l.unit_price) FROM document_line l JOIN document d ON d.id=l.document_id
                              WHERE l.work_order_id=w.id AND d.doc_type='MFG_CONVERT' AND d.status='posted'),0) AS labor_cost,
                   (SELECT count(*) FROM document_line l JOIN document d ON d.id=l.document_id
                              WHERE l.work_order_id=w.id AND d.status='draft') AS drafts
              FROM work_order w
              LEFT JOIN item i ON i.code=w.product_code
              LEFT JOIN project p ON p.id=w.project_id
             ORDER BY w.is_closed, w.id DESC""").fetchall()
        return {"work_orders": rows}

    @app.post("/api/manufacturing/work-orders", status_code=201)
    def create_wo(body: WorkOrderIn, s=Session):
        db, user = s
        if user["role"] not in ("admin", "finance_mgr", "procurement"):
            raise HTTPException(403, "إنشاء أمر تشغيل للمدير أو المشتريات فقط")
        prod = db.execute("SELECT code, name FROM item WHERE code=%s", [body.product_code]).fetchone()
        if not prod:
            raise HTTPException(404, "الصنف غير موجود")
        if not db.execute("SELECT 1 FROM bom WHERE product_code=%s LIMIT 1", [body.product_code]).fetchone():
            raise HTTPException(400, "الصنف ليس له قائمة مكونات — عرّفها أولًا")
        no = body.wo_no or _next_no(db, "WO", "work_order", "wo_no")
        row = db.execute("INSERT INTO work_order(wo_no,product_code,project_id,planned_qty) "
                         "VALUES (%s,%s,%s,%s) RETURNING id",
                         [no, body.product_code, body.project_id, body.planned_qty]).fetchone()
        return {"id": row["id"], "wo_no": no}

    @app.post("/api/manufacturing/work-orders/{wo_id}/issue", status_code=201)
    def issue_materials(wo_id: int, body: IssueIn, s=Session):
        db, user = s
        w = _wo(db, wo_id)
        if w["is_closed"]:
            raise HTTPException(409, "أمر التشغيل مغلق")
        wh = body.warehouse_id or _main_wh(db)
        if not wh:
            raise HTTPException(400, "لا يوجد مخزن")
        issued = db.execute("""
            SELECT coalesce(min(l.qty / nullif(b.qty_per_unit,0)),0) AS q
              FROM document_line l
              JOIN document d ON d.id=l.document_id
              JOIN bom b ON b.product_code=%s AND b.component_code=l.item_code
             WHERE l.work_order_id=%s AND d.doc_type='ISSUE'
               AND d.status IN ('draft','approved','posted')""",
            [w["product_code"], wo_id]).fetchone()["q"]
        remaining = Decimal(w["planned_qty"]) - Decimal(issued)
        qty = Decimal(body.qty) if body.qty else remaining
        if qty <= 0:
            raise HTTPException(409, "تم صرف كل الكمية المخططة بالفعل")
        if qty > remaining:
            raise HTTPException(400, f"الكمية المطلوبة أكبر من المتبقي ({remaining})")
        lines = db.execute("SELECT component_code, qty_per_unit FROM bom WHERE product_code=%s "
                           "ORDER BY component_code", [w["product_code"]]).fetchall()
        if not lines:
            raise HTTPException(400, "لا توجد قائمة مكونات")
        doc_id = _new_doc(db, "ISSUE", _next_no(db, "ISS", "document", "doc_no"), w["project_id"])
        for ln in lines:
            need = Decimal(ln["qty_per_unit"]) * qty
            bal = db.execute("SELECT qty FROM stock_balance WHERE item_code=%s AND warehouse_id=%s",
                             [ln["component_code"], wh]).fetchone()
            if not bal or Decimal(bal["qty"]) < need:
                raise HTTPException(409, f"رصيد غير كافٍ للمكوّن {ln['component_code']}: "
                                        f"المطلوب {need} والمتاح {bal['qty'] if bal else 0}")
            _add_line(db, doc_id, ln["component_code"], need, wh, wo_id, 0, w["project_id"])
        return {"document_id": doc_id, "qty": qty, "status": "draft"}

    @app.post("/api/manufacturing/work-orders/{wo_id}/convert", status_code=201)
    def load_labor(wo_id: int, body: ConvertIn, s=Session):
        db, user = s
        w = _wo(db, wo_id)
        if w["is_closed"]:
            raise HTTPException(409, "أمر التشغيل مغلق")
        doc_id = _new_doc(db, "MFG_CONVERT", _next_no(db, "MFC", "document", "doc_no"),
                          body.project_id or w["project_id"])
        _add_line(db, doc_id, None, body.hours, body.warehouse_id, wo_id, body.rate,
                  body.project_id or w["project_id"])
        return {"document_id": doc_id, "value": float(body.hours) * float(body.rate), "status": "draft"}

    @app.post("/api/manufacturing/work-orders/{wo_id}/receive", status_code=201)
    def receive_production(wo_id: int, body: ReceiveIn, s=Session):
        db, user = s
        w = _wo(db, wo_id)
        if w["is_closed"]:
            raise HTTPException(409, "أمر التشغيل مغلق")
        if not db.execute("SELECT 1 FROM item WHERE code=%s AND stock_account=%s",
                          [w["product_code"], MANUFACTURED_ACCOUNT]).fetchone():
            raise HTTPException(400, "المنتج غير معرّف كإنتاج تام — احفظ قائمة مكوناته مع خيار «منتج مصنّع»")
        doc_id = _new_doc(db, "MFG_RECEIPT", _next_no(db, "MFR", "document", "doc_no"),
                          w["project_id"], abnormal_qty=body.abnormal_qty)
        _add_line(db, doc_id, w["product_code"], body.good_qty, body.warehouse_id, wo_id, 0,
                  w["project_id"])
        return {"document_id": doc_id, "status": "draft"}

    @app.post("/api/manufacturing/work-orders/{wo_id}/close")
    def close_wo(wo_id: int, s=Session):
        db, user = s
        if user["role"] not in ("admin", "finance_mgr"):
            raise HTTPException(403, "إغلاق أمر التشغيل للمدير فقط")
        w = _wo(db, wo_id)
        if w["is_closed"]:
            return {"ok": True, "is_closed": True}
        if float(w["wip_cost"] or 0) != 0:
            raise HTTPException(409, "ما زال على الأمر تكلفة تحت التشغيل — استلم الإنتاج أولًا")
        db.execute("UPDATE work_order SET is_closed=true WHERE id=%s", [wo_id])
        return {"ok": True, "is_closed": True}
