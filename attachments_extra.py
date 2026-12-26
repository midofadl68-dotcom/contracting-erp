# -*- coding: utf-8 -*-
"""مرفقات المستندات — مكوّن واحد يخدم كل الأنواع.

كل ملف يُخزَّن في file_blob (bytea داخل Postgres) ويُربط بالكيان المالك عبر
(entity_type, entity_id). لا شيء على القرص، فالمرفقات تبقى بعد أي إعادة نشر.

الأنواع المدعومة:
  document  — أي مستند (قيد يومية، مستخلص، أمر شراء، أمر تغييري، فاتورة مورد، صرف/استلام...)
  contract  — عقد المشروع (entity_id = معرّف المشروع)
  guarantee — خطاب ضمان
  shipment  — شحنة استيراد
  tashwin   — محضر تشوينات

قاعدة الحذف المطبَّقة:
  - مدير النظام يحذف أي مرفق في أي وقت.
  - قبل الترحيل: منشئ المستند/المستخدم الذي رفع الملف يحذف مرفقه.
  - بعد ترحيل المستند: لا حذف إلا لمدير النظام (حتى لا يتغير مستند مرحّل بصمت).
  - الكيانات غير المستندية (عقد/ضمان/شحنة/تشوينات): الرافع أو المدير المالي أو مدير النظام.
"""
from urllib.parse import quote

from fastapi import HTTPException, UploadFile, File as FastFile, Response, Form
from pydantic import BaseModel

MAX_FILE_BYTES = 15 * 1024 * 1024      # 15 ميجابايت للملف الواحد

ENTITY_SQL = {
    "tax_filing": "SELECT 1 FROM tax_filing WHERE id=%s",
    "tech_drawings": "SELECT 1 FROM tech_drawing WHERE id=%s",
    "tech_submittals": "SELECT 1 FROM tech_submittal WHERE id=%s",
    "tech_rfis": "SELECT 1 FROM tech_rfi WHERE id=%s",
    "tech_takeoff": "SELECT 1 FROM tech_takeoff WHERE id=%s",
    "tech_correspondence": "SELECT 1 FROM tech_correspondence WHERE id=%s",
    "tech_material_requests": "SELECT 1 FROM tech_material_request WHERE id=%s",
    "tech_inspections": "SELECT 1 FROM tech_inspection WHERE id=%s",
    "document":  "SELECT 1 FROM document WHERE id=%s",
    "contract":  "SELECT 1 FROM project WHERE id=%s",
    "guarantee": "SELECT 1 FROM guarantee WHERE id=%s",
    "shipment":  "SELECT 1 FROM shipment WHERE id=%s",
    "tashwin":   "SELECT 1 FROM site_store_doc WHERE id=%s",
}
ENTITY_AR = {
    "tax_filing": "إقرار ضريبي",
    "tech_drawings": "اللوحة", "tech_submittals": "الاعتماد", "tech_rfis": "الاستفسار",
    "tech_takeoff": "بند الحصر", "tech_correspondence": "المراسلة",
    "tech_material_requests": "طلب المواد", "tech_inspections": "طلب الفحص",
    "document": "المستند", "contract": "العقد", "guarantee": "خطاب الضمان",
    "shipment": "شحنة الاستيراد", "tashwin": "محضر التشوينات",
}
MAX_PER_ENTITY = 40


class AttachmentIn(BaseModel):
    entity_type: str
    entity_id: int


def install(app):
    from app import Session

    def _who(db, user) -> str | None:
        r = db.execute("SELECT username FROM app_user WHERE id=%s", [user["id"]]).fetchone()
        return r["username"] if r else None

    def _check_entity(db, entity_type: str, entity_id: int) -> None:
        sql = ENTITY_SQL.get(entity_type)
        if not sql:
            raise HTTPException(400, "نوع الكيان غير مدعوم")
        if not db.execute(sql, [entity_id]).fetchone():
            raise HTTPException(404, f"{ENTITY_AR[entity_type]} غير موجود")

    def _doc_posted(db, entity_type: str, entity_id: int) -> bool:
        if entity_type != "document":
            return False
        r = db.execute("SELECT status FROM document WHERE id=%s", [entity_id]).fetchone()
        return bool(r and r["status"] == "posted")

    # ===== قائمة مرفقات كيان =====
    @app.get("/api/attachments")
    def list_attachments(entity_type: str, entity_id: int, s=Session):
        db, _ = s
        rows = db.execute(
            "SELECT id, filename, mime_type, size_bytes, uploaded_at, uploaded_by "
            "FROM file_blob WHERE entity_type=%s AND entity_id=%s ORDER BY uploaded_at DESC",
            [entity_type, entity_id]).fetchall()
        return {"attachments": rows, "count": len(rows), "max": MAX_PER_ENTITY}

    # ===== عدّاد لكل مستند (لقائمة المستندات) =====
    @app.get("/api/attachments/counts")
    def attachment_counts(entity_type: str = "document", ids: str = "", s=Session):
        db, _ = s
        parsed = [int(x) for x in ids.split(",") if x.strip().isdigit()][:300]
        if not parsed:
            return {"counts": {}}
        rows = db.execute(
            "SELECT entity_id, count(*) AS n FROM file_blob "
            "WHERE entity_type=%s AND entity_id = ANY(%s) GROUP BY entity_id",
            [entity_type, parsed]).fetchall()
        return {"counts": {str(r["entity_id"]): r["n"] for r in rows}}

    # ===== رفع ملف (واحد أو أكثر من نفس الواجهة) =====
    @app.post("/api/attachments", status_code=201)
    async def upload_attachment(entity_type: str = Form(...), entity_id: int = Form(...),
                                file: UploadFile = FastFile(...), s=Session):
        db, user = s
        _check_entity(db, entity_type, entity_id)
        n = db.execute("SELECT count(*) AS n FROM file_blob WHERE entity_type=%s AND entity_id=%s",
                       [entity_type, entity_id]).fetchone()["n"]
        if n >= MAX_PER_ENTITY:
            raise HTTPException(400, f"الحد الأقصى {MAX_PER_ENTITY} مرفقًا لـ{ENTITY_AR[entity_type]}")
        data = await file.read()
        if not data:
            raise HTTPException(400, "الملف فارغ")
        if len(data) > MAX_FILE_BYTES:
            raise HTTPException(400, "حجم الملف أكبر من 15 ميجابايت")
        row = db.execute(
            "INSERT INTO file_blob(filename, mime_type, size_bytes, uploaded_by, content, entity_type, entity_id) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING id, uploaded_at",
            [file.filename or "file", file.content_type, len(data), _who(db, user), data,
             entity_type, entity_id]).fetchone()
        return {"id": row["id"], "filename": file.filename, "size_bytes": len(data),
                "uploaded_at": row["uploaded_at"]}

    # ===== تنزيل أو معاينة داخل المتصفح =====
    @app.get("/api/attachments/{aid}/file")
    def attachment_file(aid: int, inline: int = 0, s=Session):
        db, _ = s
        row = db.execute("SELECT filename, mime_type, content FROM file_blob WHERE id=%s AND entity_type IS NOT NULL",
                         [aid]).fetchone()
        if not row:
            raise HTTPException(404, "المرفق غير موجود")
        disp = "inline" if inline else "attachment"
        name = (row["filename"] or "file").replace('"', "").replace("\n", " ")
        ascii_name = name.encode("ascii", "ignore").decode().strip() or "file"
        # أسماء الملفات العربية تحتاج ترميز RFC 5987 وإلا يرفضها السيرفر
        header = f"{disp}; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(name)}"
        return Response(content=bytes(row["content"]),
                        media_type=row["mime_type"] or "application/octet-stream",
                        headers={"Content-Disposition": header})

    # ===== حذف (بالقاعدة الموضحة أعلى الملف) =====
    @app.delete("/api/attachments/{aid}")
    def delete_attachment(aid: int, s=Session):
        db, user = s
        row = db.execute("SELECT id, entity_type, entity_id, uploaded_by FROM file_blob "
                         "WHERE id=%s AND entity_type IS NOT NULL", [aid]).fetchone()
        if not row:
            raise HTTPException(404, "المرفق غير موجود")
        if user["role"] != "admin":
            if _doc_posted(db, row["entity_type"], row["entity_id"]):
                raise HTTPException(403, "المستند مرحّل — حذف المرفقات بعد الترحيل لمدير النظام فقط")
            who = _who(db, user)
            if row["uploaded_by"] != who and user["role"] != "finance_mgr":
                raise HTTPException(403, "تحذف مرفقاتك فقط — أو راجع مدير النظام")
        db.execute("DELETE FROM file_blob WHERE id=%s", [aid])
        return {"ok": True}
