# -*- coding: utf-8 -*-
"""المتانة: نسخ احتياطية كاملة داخل قاعدة البيانات + مرفقات تُحفظ كـ bytea.

Render بلا قرص دائم، فأي ملف على القرص يضيع مع كل نشر أو إعادة تشغيل.
لذلك: النسخ الاحتياطية والمرفقات تُخزَّن في Postgres وتُنزَّل من الـAPI.
"""
from __future__ import annotations

import io
import json
from datetime import date, datetime, timedelta
from decimal import Decimal

from fastapi import HTTPException, Response, UploadFile, File as FastFile
from pydantic import BaseModel, Field

class BackupIn(BaseModel):
    note: str | None = Field(default=None, max_length=200)


KEEP_BACKUPS = 10          # آخر 10 نسخ فقط
NIGHTLY_EVERY_HOURS = 22   # نسخة تلقائية عند أول زيارة بعد انقضاء المدة
MAX_FILE_BYTES = 15 * 1024 * 1024


def _lit(v) -> str:
    """قيمة SQL حرفية آمنة."""
    if v is None:
        return "NULL"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, Decimal):
        return format(v, "f")
    if isinstance(v, (int, float)):
        return repr(v)
    if isinstance(v, datetime):
        return "'" + v.isoformat() + "'"
    if isinstance(v, date):
        return "'" + v.isoformat() + "'"
    if isinstance(v, (bytes, bytearray, memoryview)):
        return "'\\x" + bytes(v).hex() + "'"
    if isinstance(v, (list, tuple)):
        if not v:
            return "'{}'"
        return "ARRAY[" + ", ".join(_lit(x) for x in v) + "]"
    if isinstance(v, dict):
        return _lit(json.dumps(v, ensure_ascii=False))
    return "'" + str(v).replace("'", "''") + "'"


def build_dump(db) -> tuple[bytes, int, int]:
    """SQL كامل للبيانات: DELETE ثم INSERT لكل جدول بترتيب يمنع مشاكل المفاتيح."""
    tables = [r["tablename"] for r in db.execute(
        "SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY tablename").fetchall()]
    # رسم المفاتيح الأجنبية من pg_constraint (information_schema لا يُرجع كل الصفوف لحساب التطبيق)
    fks = db.execute(
        "SELECT c.conrelid::regclass::text AS child, c.confrelid::regclass::text AS parent "
        "FROM pg_constraint c WHERE c.contype = 'f' "
        "  AND c.connamespace = 'public'::regnamespace").fetchall()
    parents = {t: set() for t in tables}
    for f in fks:
        if f["child"] in parents and f["parent"] in parents and f["child"] != f["parent"]:
            parents[f["child"]].add(f["parent"])
    ordered, done = [], set()
    while len(ordered) < len(tables):
        progressed = False
        for t in tables:
            if t in done:
                continue
            if parents[t] <= done:
                ordered.append(t)
                done.add(t)
                progressed = True
        if not progressed:                       # دورة مراجع: أضف الباقي كما هو
            ordered.extend([t for t in tables if t not in done])
            break

    # أعمدة تشير إلى نفس الجدول (مثل account.parent_code): تُدخل NULL ثم تُحدَّث بعد الإدخال
    self_fks: dict[str, list[tuple[str, str]]] = {}
    for r in db.execute(
        "SELECT c.conrelid::regclass::text AS tbl, a.attname AS col, af.attname AS ref_col "
        "FROM pg_constraint c "
        "JOIN LATERAL unnest(c.conkey) WITH ORDINALITY k(attnum, ord) ON true "
        "JOIN LATERAL unnest(c.confkey) WITH ORDINALITY f(attnum, ord) ON f.ord = k.ord "
        "JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = k.attnum "
        "JOIN pg_attribute af ON af.attrelid = c.confrelid AND af.attnum = f.attnum "
        "WHERE c.contype = 'f' AND c.conrelid = c.confrelid "
        "  AND c.connamespace = 'public'::regnamespace").fetchall():
        self_fks.setdefault(r["tbl"], []).append((r["col"], r["ref_col"]))
    pks: dict[str, str] = {}
    for r in db.execute(
        "SELECT c.relname AS tbl, a.attname AS col FROM pg_index i "
        "JOIN pg_class c ON c.oid = i.indrelid "
        "JOIN pg_attribute a ON a.attrelid = c.oid AND a.attnum = i.indkey[0] "
        "WHERE i.indisprimary AND c.relnamespace = 'public'::regnamespace").fetchall():
        pks.setdefault(r["tbl"], r["col"])

    identity_cols: dict[str, set[str]] = {}
    for r in db.execute(
        "SELECT table_name AS tbl, column_name AS col FROM information_schema.columns "
        "WHERE table_schema='public' AND is_identity='YES'").fetchall():
        identity_cols.setdefault(r["tbl"], set()).add(r["col"])

    out = io.StringIO()
    out.write("-- ALFAGR ERP — نسخة احتياطية للبيانات\n")
    out.write(f"-- تاريخ الإنشاء: {datetime.now().isoformat(timespec='seconds')}\n")
    out.write("-- الاستعادة: شغّل bootstrap (لإنشاء الجداول) ثم نفّذ هذا الملف.\n")
    out.write("-- ملاحظة: جدول backup مستثنى، والمرفقات (file_blob) مشمولة بمحتواها.\n")
    out.write("-- تعطيل المشغلات أثناء الاستعادة (المستخدم المستعيد يجب أن يكون مالك القاعدة)\n")
    out.write("SET session_replication_role = replica;\n")
    out.write("BEGIN;\n")
    # الحذف بالترتيب العكسي (الأبناء قبل الآباء) حتى لا تصطدم المفاتيح الأجنبية
    # بقاعدة فيها بيانات أصلية مثل جدول deduction_type المرتبط بشجرة الحسابات.
    out.write("\n-- حذف البيانات الحالية (الأبناء قبل الآباء)\n")
    for t in reversed(ordered):
        if t == "backup":
            continue
        out.write(f'DELETE FROM "{t}";\n')
    out.write("\n-- إعادة الإدخال (الآباء قبل الأبناء)\n")
    row_total = 0
    for t in ordered:
        if t == "backup":       # لا نُخزّن النسخ داخل النسخ (تكبر أضعافاً)
            out.write("\n-- backup: مستثنى من النسخة (النسخ لا تُنسخ داخل نفسها)\n")
            continue
        cols = [c["column_name"] for c in db.execute(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_schema='public' AND table_name=%s ORDER BY ordinal_position", [t]).fetchall()]
        if not cols:
            continue
        rows = db.execute(f'SELECT * FROM "{t}"').fetchall()
        out.write(f'\n-- {t}: {len(rows)} صف\n')
        self_cols = {c for c, _ in self_fks.get(t, [])}
        fixes = []
        for row in rows:
            vals = ", ".join("NULL" if c in self_cols else _lit(row.get(c)) for c in cols)
            override = " OVERRIDING SYSTEM VALUE" if identity_cols.get(t) else ""
            out.write(f'INSERT INTO "{t}" ({", ".join(cols)}){override} VALUES ({vals});\n')
            if self_cols:
                pk = pks.get(t) or cols[0]
                for c in self_cols:
                    if row.get(c) is not None:
                        fixes.append(f'UPDATE "{t}" SET "{c}" = {_lit(row.get(c))} '
                                     f'WHERE "{pk}" = {_lit(row.get(pk))};\n')
        for f in fixes:
            out.write(f)
        row_total += len(rows)
        if "id" in cols:
            out.write(f"SELECT setval(pg_get_serial_sequence('{t}','id'), "
                      f'coalesce((SELECT max(id) FROM "{t}"), 1));\n')
    out.write("\nCOMMIT;\n")
    out.write("SET session_replication_role = origin;\n")
    data = out.getvalue().encode("utf-8")
    return data, len(ordered), row_total


def install(app):
    from app import Session

    def _make_backup(db, kind: str, who: str | None, note: str | None = None):
        data, table_count, row_count = build_dump(db)
        row = db.execute(
            "INSERT INTO backup(kind, created_by, size_bytes, table_count, row_count, note, content) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING id, created_at",
            [kind, who, len(data), table_count, row_count, note, data]).fetchone()
        db.execute(
            "DELETE FROM backup WHERE id NOT IN "
            "(SELECT id FROM backup ORDER BY created_at DESC LIMIT %s)", [KEEP_BACKUPS])
        return {"id": row["id"], "created_at": row["created_at"], "size_bytes": len(data),
                "table_count": table_count, "row_count": row_count, "kind": kind}

    def _who(db, user):
        r = db.execute("SELECT username FROM app_user WHERE id=%s", [user["id"]]).fetchone()
        return r["username"] if r else None

    @app.post("/api/backup", status_code=201)
    def create_backup(body: BackupIn | None = None, s=Session):
        db, user = s
        if user["role"] not in ("admin", "finance_mgr"):
            raise HTTPException(403, "النسخ الاحتياطي للمدير المالي أو مدير النظام")
        return _make_backup(db, "manual", _who(db, user), (body.note if body else None))

    @app.get("/api/backups")
    def list_backups(s=Session):
        db, user = s
        if user["role"] not in ("admin", "finance_mgr", "accountant"):
            raise HTTPException(403, "النسخ الاحتياطي للمحاسب والمدير المالي")
        last = db.execute("SELECT max(created_at) AS t FROM backup").fetchone()["t"]
        made = None
        if last is None or (datetime.now(last.tzinfo) - last) > timedelta(hours=NIGHTLY_EVERY_HOURS):
            try:
                made = _make_backup(db, "nightly", "system:daily", "نسخة تلقائية")
            except Exception:                    # لا نُفشل الشاشة بسبب نسخة تلقائية
                made = None
        rows = db.execute(
            "SELECT id, kind, created_at, created_by, size_bytes, table_count, row_count, note "
            "FROM backup ORDER BY created_at DESC LIMIT 50").fetchall()
        return {"backups": rows, "auto_created": made, "keep": KEEP_BACKUPS,
                "storage": "داخل قاعدة البيانات (جدول backup) — تبقى بعد إعادة النشر",
                "files": db.execute("SELECT count(*) AS n, coalesce(sum(size_bytes),0) AS bytes "
                                    "FROM file_blob").fetchone()}

    @app.get("/api/backups/{bid}/download")
    def download_backup(bid: int, s=Session):
        db, user = s
        if user["role"] not in ("admin", "finance_mgr", "accountant"):
            raise HTTPException(403, "غير مصرح")
        row = db.execute("SELECT content, created_at FROM backup WHERE id=%s", [bid]).fetchone()
        if not row:
            raise HTTPException(404, "النسخة غير موجودة")
        name = "alfagr-backup-" + row["created_at"].strftime("%Y%m%d-%H%M") + ".sql"
        return Response(content=bytes(row["content"]), media_type="application/sql",
                        headers={"Content-Disposition": f'attachment; filename="{name}"'})

    @app.delete("/api/backups/{bid}")
    def delete_backup(bid: int, s=Session):
        db, user = s
        if user["role"] != "admin":
            raise HTTPException(403, "الحذف لمدير النظام")
        db.execute("DELETE FROM backup WHERE id=%s", [bid])
        return {"ok": True}

    # ===== المرفقات: في القاعدة لا على القرص =====
    @app.post("/api/files", status_code=201)
    async def upload_file(file: UploadFile = FastFile(...), s=Session):
        db, user = s
        data = await file.read()
        if len(data) > MAX_FILE_BYTES:
            raise HTTPException(400, "حجم الملف أكبر من 15 ميجابايت")
        row = db.execute(
            "INSERT INTO file_blob(filename, mime_type, size_bytes, uploaded_by, content) "
            "VALUES (%s,%s,%s,%s,%s) RETURNING id",
            [file.filename or "file", file.content_type, len(data), _who(db, user), data]).fetchone()
        return {"id": row["id"], "filename": file.filename, "size_bytes": len(data)}

    @app.get("/api/files")
    def list_files(s=Session):
        db, user = s
        return {"files": db.execute(
            "SELECT id, filename, mime_type, size_bytes, uploaded_at, uploaded_by "
            "FROM file_blob ORDER BY uploaded_at DESC LIMIT 200").fetchall()}

    @app.get("/api/files/{fid}/download")
    def download_file(fid: int, s=Session):
        db, user = s
        row = db.execute("SELECT filename, mime_type, content FROM file_blob WHERE id=%s", [fid]).fetchone()
        if not row:
            raise HTTPException(404, "الملف غير موجود")
        return Response(content=bytes(row["content"]),
                        media_type=row["mime_type"] or "application/octet-stream",
                        headers={"Content-Disposition": f'attachment; filename="{row["filename"]}"'})

    @app.delete("/api/files/{fid}")
    def delete_file(fid: int, s=Session):
        db, user = s
        if user["role"] not in ("admin", "finance_mgr"):
            raise HTTPException(403, "غير مصرح")
        db.execute("DELETE FROM file_blob WHERE id=%s", [fid])
        return {"ok": True}
