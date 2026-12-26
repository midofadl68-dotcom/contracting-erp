# -*- coding: utf-8 -*-
"""التخطيط: أنشطة المشروع (WBS) + مدة وتواريخ وتبعية ونسبة إنجاز + خط أساس للمقارنة.

الخط الأساسي (Baseline) لقطة تُحفظ مرة: تنسخ تواريخ كل نشاط ومدته إلى أعمدة baseline_*،
فيبقى المخطط الأصلي للمقارنة مع الواقع (تأخير/تقدم).
"""
from datetime import date, timedelta
from decimal import Decimal

from fastapi import Body, HTTPException
from pydantic import BaseModel, Field


class ActivityIn(BaseModel):
    project_id: int
    code: str | None = Field(default=None, max_length=40)
    name: str = Field(min_length=1, max_length=300)
    duration_days: int = Field(default=1, ge=1, le=3650)
    start_date: date | None = None
    end_date: date | None = None
    predecessor_id: int | None = None
    progress: Decimal = Field(default=Decimal(0), ge=0, le=100)
    owner: str | None = Field(default=None, max_length=120)
    boq_line_id: int | None = None
    sort_order: int | None = None


def install(app):
    from app import Session

    def _who(db, user):
        r = db.execute("SELECT username FROM app_user WHERE id=%s", [user["id"]]).fetchone()
        return r["username"] if r else None

    def _end(start: date | None, days: int) -> date | None:
        return start + timedelta(days=days - 1) if start else None

    # ===== قائمة الأنشطة + المؤشرات =====
    @app.get("/api/plan/activities")
    def list_activities(project_id: int, s=Session):
        db, _ = s
        rows = db.execute(
            "SELECT a.*, p.name AS project_name, b.line_no AS boq_line_no, b.description AS boq_desc, "
            "  pr.name AS predecessor_name, "
            "  (a.end_date - current_date) AS days_to_end "
            "FROM plan_activity a LEFT JOIN project p ON p.id=a.project_id "
            "LEFT JOIN boq_line b ON b.id=a.boq_line_id "
            "LEFT JOIN plan_activity pr ON pr.id=a.predecessor_id "
            "WHERE a.project_id=%s ORDER BY coalesce(a.sort_order, 100000), a.start_date, a.id",
            [project_id]).fetchall()
        return {"activities": rows, "summary": _summary(rows)}

    def _summary(rows):
        if not rows:
            return {"count": 0, "progress": 0, "late": 0, "planned_end": None, "forecast_end": None,
                    "baseline_end": None, "delay_days": None, "has_baseline": False}
        total_days = sum(int(r["duration_days"] or 1) for r in rows)
        weighted = sum(float(r["progress"] or 0) * int(r["duration_days"] or 1) for r in rows)
        late = [r for r in rows if r["end_date"] and r["end_date"] < date.today() and float(r["progress"] or 0) < 100]
        ends = [r["end_date"] for r in rows if r["end_date"]]
        planned = max(ends) if ends else None
        # النهاية المتوقعة: النشاط المتأخر يُسحب بتأخيره على أساس نسبة الإنجاز
        forecast = planned
        if planned:
            delays = []
            for r in rows:
                if r["end_date"] and float(r["progress"] or 0) < 100 and r["end_date"] < date.today():
                    delays.append((date.today() - r["end_date"]).days)
            if delays:
                forecast = planned + timedelta(days=max(delays))
        bl = [r["baseline_end"] for r in rows if r["baseline_end"]]
        baseline_end = max(bl) if bl else None
        return {
            "count": len(rows),
            "progress": round(weighted / total_days, 2) if total_days else 0,
            "late": len(late),
            "planned_end": planned,
            "forecast_end": forecast,
            "baseline_end": baseline_end,
            "delay_days": (planned - baseline_end).days if (planned and baseline_end) else None,
            "has_baseline": bool(bl),
        }

    # ===== إضافة نشاط =====
    @app.post("/api/plan/activities", status_code=201)
    def create_activity(body: ActivityIn, s=Session):
        db, user = s
        if not db.execute("SELECT 1 FROM project WHERE id=%s", [body.project_id]).fetchone():
            raise HTTPException(404, "المشروع غير موجود")
        end = body.end_date or _end(body.start_date, body.duration_days)
        so = body.sort_order if body.sort_order is not None else db.execute(
            "SELECT coalesce(max(sort_order), 0) + 10 AS s FROM plan_activity WHERE project_id=%s",
            [body.project_id]).fetchone()["s"]
        row = db.execute(
            "INSERT INTO plan_activity(project_id,code,name,duration_days,start_date,end_date,predecessor_id,"
            "progress,owner,boq_line_id,sort_order,created_by) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id",
            [body.project_id, body.code, body.name, body.duration_days, body.start_date, end,
             body.predecessor_id, body.progress, body.owner, body.boq_line_id, so,
             _who(db, user)]).fetchone()
        return {"id": row["id"], "end_date": end}

    # ===== تعديل نشاط =====
    @app.put("/api/plan/activities/{aid}")
    def update_activity(aid: int, body: ActivityIn, s=Session):
        db, _ = s
        end = body.end_date or _end(body.start_date, body.duration_days)
        db.execute(
            "UPDATE plan_activity SET code=%s, name=%s, duration_days=%s, start_date=%s, end_date=%s, "
            "predecessor_id=%s, progress=%s, owner=%s, boq_line_id=%s WHERE id=%s",
            [body.code, body.name, body.duration_days, body.start_date, end, body.predecessor_id,
             body.progress, body.owner, body.boq_line_id, aid])
        return {"ok": True, "end_date": end}

    @app.delete("/api/plan/activities/{aid}")
    def delete_activity(aid: int, s=Session):
        db, user = s
        if user["role"] not in ("admin", "finance_mgr", "site_eng"):
            raise HTTPException(403, "الحذف لمدير النظام أو مدير المشروع")
        db.execute("UPDATE plan_activity SET predecessor_id=NULL WHERE predecessor_id=%s", [aid])
        db.execute("DELETE FROM plan_activity WHERE id=%s", [aid])
        return {"ok": True}

    # ===== حفظ الخط الأساسي =====
    @app.post("/api/plan/{project_id}/baseline")
    def save_baseline(project_id: int, s=Session):
        db, user = s
        if user["role"] not in ("admin", "finance_mgr", "site_eng"):
            raise HTTPException(403, "حفظ الخط الأساسي لمدير النظام أو مدير المشروع")
        n = db.execute(
            "UPDATE plan_activity SET baseline_start=start_date, baseline_end=end_date, "
            "baseline_days=duration_days WHERE project_id=%s RETURNING id", [project_id]).fetchall()
        if not n:
            raise HTTPException(400, "لا توجد أنشطة لحفظ خط أساس لها")
        return {"ok": True, "activities": len(n)}

    # ===== مشروعات لها خطة =====
    @app.get("/api/plan/projects")
    def plan_projects(s=Session):
        db, _ = s
        return {"projects": db.execute(
            "SELECT p.id, p.code, p.name, count(a.id) AS activities, "
            "  round(coalesce(avg(a.progress), 0), 1) AS progress "
            "FROM project p LEFT JOIN plan_activity a ON a.project_id=p.id "
            "WHERE NOT EXISTS (SELECT 1 FROM void_record v WHERE v.kind='project' AND v.ref_id=p.id) "
            "GROUP BY p.id, p.code, p.name ORDER BY p.code").fetchall()}
