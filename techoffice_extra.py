# -*- coding: utf-8 -*-
"""المكتب الفني — سجلات اللوحات والاعتمادات والاستفسارات وحصر الكميات والمراسلات وطلبات المواد والفحص.

كل سجل مربوط بمشروع، ولكل سجل مرفقات عبر مكوّن المرفقات العام
(entity_type = tech_<kind>، entity_id = معرّف السجل).

طلبات المواد تُغذّي المستندات الموجودة بدل تكرارها:
  POST /api/tech/material_requests/{id}/to-pr     → طلب شراء (PR) مسودة
  POST /api/tech/material_requests/{id}/to-issue  → إذن صرف مخزني (ISSUE) مسودة
"""
from datetime import date
from decimal import Decimal

from fastapi import Body, HTTPException
from pydantic import BaseModel, Field

# نوع الحقل: text / int / num / date
REGISTERS = {
    "drawings": {
        "table": "tech_drawing", "label": "لوحة",
        "cols": {"drawing_no": "text", "title": "text", "project_id": "int", "discipline": "text",
                 "revision": "text", "status": "text", "drawing_date": "date"},
    },
    "submittals": {
        "table": "tech_submittal", "label": "اعتماد",
        "cols": {"title": "text", "project_id": "int", "spec_ref": "text", "submitted_on": "date",
                 "approved_on": "date", "status": "text", "notes": "text"},
    },
    "rfis": {
        "table": "tech_rfi", "label": "استفسار",
        "cols": {"rfi_no": "text", "project_id": "int", "subject": "text", "to_party": "text",
                 "sent_on": "date", "reply_due": "date", "reply_on": "date", "status": "text",
                 "notes": "text"},
    },
    "takeoff": {
        "table": "tech_takeoff", "label": "بند حصر",
        "cols": {"project_id": "int", "description": "text", "qty": "num", "uom": "text",
                 "boq_line_id": "int", "notes": "text"},
    },
    "correspondence": {
        "table": "tech_correspondence", "label": "مراسلة",
        "cols": {"project_id": "int", "direction": "text", "ref_no": "text", "letter_date": "date",
                 "party": "text", "subject": "text", "notes": "text"},
    },
    "material_requests": {
        "table": "tech_material_request", "label": "طلب مواد",
        "cols": {"mr_no": "text", "project_id": "int", "requested_on": "date", "status": "text",
                 "notes": "text"},
    },
    "inspections": {
        "table": "tech_inspection", "label": "طلب فحص",
        "cols": {"ir_no": "text", "project_id": "int", "activity": "text", "inspection_date": "date",
                 "party": "text", "result": "text", "notes": "text"},
    },
}

# أنواع المرفقات في مكوّن المرفقات العام
ATTACHMENT_TYPES = {f"tech_{k}": f"مرفقات {v['label']}" for k, v in REGISTERS.items()}


class TransmitIn(BaseModel):
    transmittal_no: str = Field(min_length=1, max_length=60)
    transmittal_date: date
    notes: str | None = None


class ResultIn(BaseModel):
    status: str | None = None
    approval_date: date | None = None
    notes: str | None = None


class MrIssueIn(BaseModel):
    warehouse_id: int | None = None


def _cast(kind: str, v):
    if v is None or v == "":
        return None
    if kind == "int":
        try:
            return int(v)
        except (TypeError, ValueError):
            raise HTTPException(400, "قيمة رقمية غير صحيحة")
    if kind == "num":
        try:
            return Decimal(str(v))
        except Exception:
            raise HTTPException(400, "قيمة رقمية غير صحيحة")
    if kind == "date":
        return v            # psycopg يقبل نص ISO للتاريخ
    return str(v).strip() or None


def install(app):
    from app import Session

    def _who(db, user):
        r = db.execute("SELECT username FROM app_user WHERE id=%s", [user["id"]]).fetchone()
        return r["username"] if r else None

    def _reg(kind: str):
        r = REGISTERS.get(kind)
        if not r:
            raise HTTPException(404, "سجل غير معروف")
        return r

    def _clean_body(reg, body: dict) -> dict:
        out = {}
        for col, kind in reg["cols"].items():
            if col in body:
                out[col] = _cast(kind, body[col])
        return out

    # ================= المؤشرات =================
    @app.get("/api/tech/summary")
    def tech_summary(s=Session):
        db, _ = s
        r = db.execute("""
            SELECT (SELECT count(*) FROM tech_drawing WHERE status IN ('approved','approved_notes')) AS drawings_approved,
                   (SELECT count(*) FROM tech_submittal WHERE status='pending') AS submittals_pending,
                   (SELECT count(*) FROM tech_rfi WHERE status='open') AS rfis_open,
                   (SELECT count(*) FROM tech_correspondence
                      WHERE coalesce(letter_date, created_at::date) >= current_date - 30) AS corr_30d,
                   (SELECT count(*) FROM tech_drawing) AS drawings_all,
                   (SELECT count(*) FROM tech_material_request WHERE status='pending') AS mr_pending,
                   (SELECT count(*) FROM tech_inspection WHERE result<>'approved') AS ir_open""").fetchone()
        return r

    # ================= قائمة =================
    @app.get("/api/tech/{kind}")
    def tech_list(kind: str, project_id: int | None = None, s=Session):
        db, _ = s
        reg = _reg(kind)
        t = reg["table"]
        params, where = [], ""
        if project_id:
            where = "WHERE t.project_id=%s"
            params.append(project_id)
        rows = db.execute(
            f"SELECT t.*, p.name AS project_name, "
            f"  (SELECT count(*) FROM file_blob f WHERE f.entity_type=%s AND f.entity_id=t.id) AS attachments "
            f"FROM {t} t LEFT JOIN project p ON p.id=t.project_id {where} ORDER BY t.id DESC LIMIT 300",
            [f"tech_{kind}"] + params).fetchall()
        extra = {}
        if kind == "material_requests":
            lines = db.execute(
                "SELECT l.id, l.mr_id, l.item_code, i.name AS item_name, l.qty, i.uom, l.notes "
                "FROM tech_mr_line l LEFT JOIN item i ON i.code=l.item_code ORDER BY l.id").fetchall()
            extra["lines"] = lines
        return {"rows": rows, **extra}

    # ================= إضافة / تعديل / حذف =================
    @app.post("/api/tech/{kind}", status_code=201)
    def tech_create(kind: str, body: dict = Body(...), s=Session):
        db, user = s
        reg = _reg(kind)
        data = _clean_body(reg, body)
        if not data:
            raise HTTPException(400, "لا توجد بيانات")
        data["created_by"] = _who(db, user)
        cols = list(data)
        row = db.execute(
            f"INSERT INTO {reg['table']} ({','.join(cols)}) VALUES ({','.join(['%s'] * len(cols))}) RETURNING id",
            [data[c] for c in cols]).fetchone()
        rid = row["id"]
        if kind == "material_requests":
            for ln in (body.get("lines") or []):
                if not ln.get("item_code") or not ln.get("qty"):
                    continue
                db.execute("INSERT INTO tech_mr_line(mr_id,item_code,qty,notes) VALUES (%s,%s,%s,%s)",
                           [rid, ln["item_code"], ln["qty"], ln.get("notes")])
        return {"id": rid}

    @app.put("/api/tech/{kind}/{rid}")
    def tech_update(kind: str, rid: int, body: dict = Body(...), s=Session):
        db, user = s
        reg = _reg(kind)
        data = _clean_body(reg, body)
        if data:
            sets = ", ".join(f"{c}=%s" for c in data)
            db.execute(f"UPDATE {reg['table']} SET {sets} WHERE id=%s", list(data.values()) + [rid])
        if kind == "material_requests" and "lines" in body:
            db.execute("DELETE FROM tech_mr_line WHERE mr_id=%s", [rid])
            for ln in (body.get("lines") or []):
                if not ln.get("item_code") or not ln.get("qty"):
                    continue
                db.execute("INSERT INTO tech_mr_line(mr_id,item_code,qty,notes) VALUES (%s,%s,%s,%s)",
                           [rid, ln["item_code"], ln["qty"], ln.get("notes")])
        return {"ok": True}

    @app.delete("/api/tech/{kind}/{rid}")
    def tech_delete(kind: str, rid: int, s=Session):
        db, user = s
        reg = _reg(kind)
        if user["role"] not in ("admin", "finance_mgr", "site_eng"):
            raise HTTPException(403, "الحذف لمدير النظام أو مدير المشروع")
        db.execute(f"DELETE FROM {reg['table']} WHERE id=%s", [rid])
        return {"ok": True}

    # ================= اعتماد اللوحات (إرسال للاعتماد وتتبع النتيجة) =================
    @app.post("/api/tech/drawings/{rid}/transmit")
    def drawing_transmit(rid: int, body: TransmitIn, s=Session):
        db, _ = s
        if not db.execute("SELECT 1 FROM tech_drawing WHERE id=%s", [rid]).fetchone():
            raise HTTPException(404, "اللوحة غير موجودة")
        db.execute("UPDATE tech_drawing SET transmittal_no=%s, transmittal_date=%s, status='submitted', "
                   "approval_notes=coalesce(%s, approval_notes) WHERE id=%s",
                   [body.transmittal_no, body.transmittal_date, body.notes, rid])
        return {"ok": True}

    @app.post("/api/tech/drawings/{rid}/result")
    def drawing_result(rid: int, body: ResultIn, s=Session):
        db, _ = s
        if body.status not in ("approved", "approved_notes", "rejected", "reference"):
            raise HTTPException(400, "حالة غير صحيحة")
        db.execute("UPDATE tech_drawing SET status=%s, approval_date=coalesce(%s, current_date), "
                   "approval_notes=coalesce(%s, approval_notes) WHERE id=%s",
                   [body.status, body.approval_date, body.notes, rid])
        return {"ok": True}

    # ================= طلبات المواد: اعتماد ثم تغذية المشتريات/الصرف =================
    @app.post("/api/tech/material_requests/{rid}/approve")
    def mr_approve(rid: int, s=Session):
        db, _ = s
        db.execute("UPDATE tech_material_request SET status='approved' WHERE id=%s AND status='pending'", [rid])
        return {"ok": True}

    def _mr_lines(db, rid):
        return db.execute("SELECT item_code, qty FROM tech_mr_line WHERE mr_id=%s ORDER BY id", [rid]).fetchall()

    @app.post("/api/tech/material_requests/{rid}/to-pr", status_code=201)
    def mr_to_pr(rid: int, s=Session):
        db, user = s
        mr = db.execute("SELECT * FROM tech_material_request WHERE id=%s", [rid]).fetchone()
        if not mr:
            raise HTTPException(404, "طلب المواد غير موجود")
        lines = _mr_lines(db, rid)
        if not lines:
            raise HTTPException(400, "لا توجد أصناف في الطلب")
        no = f"PR-MR-{rid}"
        doc = db.execute("INSERT INTO document(doc_type,doc_no,doc_date,project_id) "
                         "VALUES ('PR',%s,current_date,%s) RETURNING id", [no, mr["project_id"]]).fetchone()
        for ln in lines:
            db.execute("INSERT INTO document_line(document_id,item_code,qty,unit_price,project_id) "
                       "VALUES (%s,%s,%s,0,%s)", [doc["id"], ln["item_code"], ln["qty"], mr["project_id"]])
        db.execute("UPDATE tech_material_request SET pr_doc_id=%s WHERE id=%s", [doc["id"], rid])
        return {"document_id": doc["id"], "doc_no": no}

    @app.post("/api/tech/material_requests/{rid}/to-issue", status_code=201)
    def mr_to_issue(rid: int, body: MrIssueIn | None = None, s=Session):
        db, user = s
        mr = db.execute("SELECT * FROM tech_material_request WHERE id=%s", [rid]).fetchone()
        if not mr:
            raise HTTPException(404, "طلب المواد غير موجود")
        if mr["status"] == "pending":
            raise HTTPException(409, "اعتمد طلب المواد أولًا")
        lines = _mr_lines(db, rid)
        if not lines:
            raise HTTPException(400, "لا توجد أصناف في الطلب")
        wh = (body.warehouse_id if body else None) or db.execute(
            "SELECT id FROM warehouse ORDER BY (project_id IS NOT NULL), id LIMIT 1").fetchone()["id"]
        no = f"ISS-MR-{rid}"
        doc = db.execute("INSERT INTO document(doc_type,doc_no,doc_date,project_id) "
                         "VALUES ('ISSUE',%s,current_date,%s) RETURNING id", [no, mr["project_id"]]).fetchone()
        for ln in lines:
            db.execute("INSERT INTO document_line(document_id,item_code,qty,unit_price,warehouse_id,"
                       "project_id,destination) VALUES (%s,%s,%s,0,%s,%s,'site_direct')",
                       [doc["id"], ln["item_code"], ln["qty"], wh, mr["project_id"]])
        db.execute("UPDATE tech_material_request SET issue_doc_id=%s, status='issued' WHERE id=%s",
                   [doc["id"], rid])
        return {"document_id": doc["id"], "doc_no": no}
