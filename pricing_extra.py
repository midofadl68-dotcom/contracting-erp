# -*- coding: utf-8 -*-
"""تحليل الأسعار على المقايسة — نفس منطق ملف فاضل (Price_Analysis_BOQ).

المعاملات لكل مشروع، وقابلة للتعديل والإضافة والحذف. لكل معامل «أساس»:
  material        — سعر شراء الخامة
  materials_total — إجمالي الخامات بعد الهالك والإكسسوارات... إلخ
  direct          — إجمالي التكاليف المباشرة
  total           — إجمالي التكاليف قبل هامش الربح

الترتيب: البنود اللي أساسها material تُجمع أولاً في «إجمالي الخامات»، ثم
اللي أساسها materials_total، ثم direct، ثم total — بنفس ترتيب الشيت.
"""
from decimal import Decimal

from fastapi import Body, HTTPException
from pydantic import BaseModel, Field

BUILTIN = [
    ("هالك (% من سعر شراء الخامة)", 3, "material"),
    ("إكسسوارات (أكواع، تيهات، وصلات)", 15, "material"),
    ("مواد لحام (أسياخ فضة + بودرة)", 5, "material"),
    ("غازات (نيتروجين + أكسجين + أستلين)", 5, "material"),
    ("مستلزمات تثبيت (أفيز + تيش)", 5, "material"),
    ("دهانات وستيكرات تمييز", 3, "material"),
    ("مصنعية تركيب ولحام وتثبيت (% من إجمالي الخامات)", 10, "materials_total"),
    ("اختبار الضغط والتسريب (% من إجمالي الخامات)", 5, "materials_total"),
    ("نقل وتشوين وتأمين (% من التكلفة المباشرة)", 5, "direct"),
    ("مصاريف إدارية وموقع ومهندسين", 5, "direct"),
    ("استقطاعات وضرائب", 20, "direct"),
]
BASE_ORDER = ["material", "materials_total", "direct", "total"]
BASE_LABEL = {"material": "سعر شراء الخامة", "materials_total": "إجمالي الخامات",
              "direct": "التكلفة المباشرة", "total": "إجمالي التكاليف"}


class FactorIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    pct: Decimal = Field(ge=0, le=100)
    base: str = Field(default="material")
    sort_order: int | None = None


class FactorEdit(FactorIn):
    id: int


class LineIn(BaseModel):
    boq_line_id: int
    material_cost: Decimal | None = Field(default=None, ge=0)


class MarginIn(BaseModel):
    margin_pct: Decimal = Field(ge=0, le=1000)


def _num(v):
    return Decimal(str(v or 0))


def compute(lines, factors, margin_pct):
    """يحسب كل بند بنفس ترتيب الشيت، ويرجع الصفوف والإجماليات والمعامل."""
    facs = sorted(factors, key=lambda f: (BASE_ORDER.index(f["base"]), f["sort_order"], f["id"]))
    rows = []
    totals = {"contract": Decimal(0), "cost": Decimal(0), "after": Decimal(0), "losses": 0}
    for ln in lines:
        mat = _num(ln.get("material_cost"))
        qty = _num(ln.get("contract_qty"))
        price = _num(ln.get("unit_price"))
        vals = {}
        materials_total = mat
        for f in facs:
            if f["base"] != "material":
                continue
            v = mat * _num(f["pct"]) / 100
            vals[f["id"]] = v
            materials_total += v
        # المعامل الإجمالي = سعر الوحدة بعد التحليل ÷ سعر شراء الخامة
        direct = materials_total
        for f in facs:
            if f["base"] != "materials_total":
                continue
            v = materials_total * _num(f["pct"]) / 100
            vals[f["id"]] = v
            direct += v
        total_cost = direct
        for f in facs:
            if f["base"] != "direct":
                continue
            v = direct * _num(f["pct"]) / 100
            vals[f["id"]] = v
            total_cost += v
        for f in facs:
            if f["base"] != "total":
                continue
            v = total_cost * _num(f["pct"]) / 100
            vals[f["id"]] = v
            total_cost += v
        margin = total_cost * _num(margin_pct) / 100
        unit_after = total_cost + margin
        contract_total = qty * price
        after_total = qty * unit_after
        coefficient = (unit_after / mat) if mat else None
        loss = bool(price and unit_after > price)
        if loss:
            totals["losses"] += 1
        totals["contract"] += contract_total
        totals["cost"] += qty * total_cost
        totals["after"] += after_total
        rows.append({**ln, "values": vals, "materials_total": materials_total,
                     "direct_cost": direct, "total_cost": total_cost, "margin": margin,
                     "unit_after": unit_after, "after_total": after_total,
                     "contract_total": contract_total, "coefficient": coefficient,
                     "increase_pct": ((unit_after / price - 1) * 100) if price else None,
                     "loss": loss})
    # المعامل الإجمالي = مجموع سعر الوحدة بعد التحليل ÷ مجموع سعر شراء الخامة (نفس تعريف الشيت)
    unit_sum = sum(r["unit_after"] for r in rows if r.get("material_cost"))
    mat_sum = sum(_num(r.get("material_cost")) for r in rows if r.get("material_cost"))
    overall = (unit_sum / mat_sum) if mat_sum else None
    profit = totals["contract"] - totals["after"]
    return {"rows": rows, "totals": {**{k: str(v) for k, v in totals.items()},
                                     "profit": str(profit),
                                     "profit_pct": str((profit / totals["contract"] * 100)
                                                       if totals["contract"] else 0),
                                     "coefficient": str(overall) if overall else None}}


def install(app):
    from app import Session

    def _ensure(db, pid: int):
        if not db.execute("SELECT 1 FROM project WHERE id=%s", [pid]).fetchone():
            raise HTTPException(404, "المشروع غير موجود")
        n = db.execute("SELECT count(*) AS n FROM price_factor WHERE project_id=%s", [pid]).fetchone()["n"]
        if not n:
            for i, (name, pct, base) in enumerate(BUILTIN):
                db.execute("INSERT INTO price_factor(project_id,name,pct,base,sort_order,is_builtin) "
                           "VALUES (%s,%s,%s,%s,%s,true) ON CONFLICT DO NOTHING",
                           [pid, name, pct, base, (i + 1) * 10])
        db.execute("INSERT INTO price_setting(project_id) VALUES (%s) ON CONFLICT DO NOTHING", [pid])

    def _load(db, pid: int):
        _ensure(db, pid)
        factors = db.execute("SELECT * FROM price_factor WHERE project_id=%s "
                             "ORDER BY sort_order, id", [pid]).fetchall()
        margin = db.execute("SELECT margin_pct FROM price_setting WHERE project_id=%s",
                            [pid]).fetchone()["margin_pct"]
        lines = db.execute(
            "SELECT b.id AS boq_line_id, b.line_no, b.description, b.uom, b.contract_qty, b.unit_price, "
            "  pl.material_cost FROM boq_line b "
            "LEFT JOIN price_line pl ON pl.boq_line_id=b.id AND pl.project_id=b.project_id "
            "WHERE b.project_id=%s ORDER BY b.sort_order, b.id", [pid]).fetchall()
        return factors, margin, lines

    @app.get("/api/price/{pid}")
    def price_table(pid: int, s=Session):
        db, _ = s
        factors, margin, lines = _load(db, pid)
        res = compute(lines, factors, margin)
        return {"factors": factors, "margin_pct": margin, "bases": BASE_LABEL,
                **res, "project": db.execute("SELECT code, name FROM project WHERE id=%s",
                                             [pid]).fetchone()}

    @app.put("/api/price/{pid}/margin")
    def set_margin(pid: int, body: MarginIn, s=Session):
        db, _ = s
        _ensure(db, pid)
        db.execute("UPDATE price_setting SET margin_pct=%s WHERE project_id=%s", [body.margin_pct, pid])
        return {"ok": True}

    @app.post("/api/price/{pid}/factors", status_code=201)
    def add_factor(pid: int, body: FactorIn, s=Session):
        db, user = s
        if body.base not in BASE_LABEL:
            raise HTTPException(400, "أساس غير معروف")
        _ensure(db, pid)
        so = body.sort_order or db.execute(
            "SELECT coalesce(max(sort_order),0)+10 AS s FROM price_factor WHERE project_id=%s",
            [pid]).fetchone()["s"]
        row = db.execute("INSERT INTO price_factor(project_id,name,pct,base,sort_order) "
                         "VALUES (%s,%s,%s,%s,%s) RETURNING id",
                         [pid, body.name, body.pct, body.base, so]).fetchone()
        return {"id": row["id"]}

    @app.put("/api/price/{pid}/factors/{fid}")
    def edit_factor(pid: int, fid: int, body: FactorIn, s=Session):
        db, _ = s
        if body.base not in BASE_LABEL:
            raise HTTPException(400, "أساس غير معروف")
        db.execute("UPDATE price_factor SET name=%s, pct=%s, base=%s, "
                   "sort_order=coalesce(%s, sort_order) WHERE id=%s AND project_id=%s",
                   [body.name, body.pct, body.base, body.sort_order, fid, pid])
        return {"ok": True}

    @app.delete("/api/price/{pid}/factors/{fid}")
    def delete_factor(pid: int, fid: int, s=Session):
        db, _ = s
        row = db.execute("SELECT is_builtin FROM price_factor WHERE id=%s AND project_id=%s",
                         [fid, pid]).fetchone()
        if not row:
            raise HTTPException(404, "المعامل غير موجود")
        if row["is_builtin"]:
            raise HTTPException(409, "المعاملات الأساسية لا تُحذف — عدّل نسبتها أو صفّرها")
        db.execute("DELETE FROM price_factor WHERE id=%s", [fid])
        return {"ok": True}

    @app.put("/api/price/{pid}/line")
    def set_line(pid: int, body: LineIn, s=Session):
        db, _ = s
        db.execute("INSERT INTO price_line(project_id,boq_line_id,material_cost) VALUES (%s,%s,%s) "
                   "ON CONFLICT (project_id,boq_line_id) DO UPDATE SET material_cost=excluded.material_cost",
                   [pid, body.boq_line_id, body.material_cost])
        return {"ok": True}

    # ===== تصدير Excel بنفس ترتيب أعمدة الشيت =====
    @app.get("/api/price/{pid}/export.xlsx")
    def export_price(pid: int, s=Session):
        db, _ = s
        from io import BytesIO
        from urllib.parse import quote
        from fastapi import Response
        try:
            from openpyxl import Workbook
        except ImportError:
            raise HTTPException(500, "مكتبة Excel غير مثبتة على السيرفر")
        factors, margin, lines = _load(db, pid)
        res = compute(lines, factors, margin)
        proj = db.execute("SELECT code, name FROM project WHERE id=%s", [pid]).fetchone()
        wb = Workbook()
        ws = wb.active
        ws.title = "تحليل الأسعار"
        head = ["م", "البند", "الوصف", "الوحدة", "الكمية", "سعر الوحدة بالتعاقد", "سعر شراء الخامة"]
        head += [f["name"] for f in sorted(factors, key=lambda f: (BASE_ORDER.index(f["base"]), f["sort_order"], f["id"]))]
        head += ["إجمالي الخامات", "التكلفة المباشرة", "إجمالي التكاليف", f"هامش الربح {margin}%",
                 "سعر الوحدة بعد التحليل", "إجمالي التعاقد بعد التحليل", "إجمالي التعاقد", "نسبة الزيادة عن التعاقد"]
        ws.append([f"تحليل سعر كل بند — {proj['name']}"])
        ws.append(head)
        facs = sorted(factors, key=lambda f: (BASE_ORDER.index(f["base"]), f["sort_order"], f["id"]))
        for i, r in enumerate(res["rows"], start=1):
            row = [i, r["description"], "", r["uom"], float(r["contract_qty"] or 0),
                   float(r["unit_price"] or 0), float(r["material_cost"] or 0)]
            row += [float(r["values"].get(f["id"], 0)) for f in facs]
            row += [float(r["materials_total"]), float(r["direct_cost"]), float(r["total_cost"]),
                    float(r["margin"]), float(r["unit_after"]), float(r["after_total"]),
                    float(r["contract_total"]),
                    float(r["increase_pct"]) if r["increase_pct"] is not None else None]
            ws.append(row)
        ws2 = wb.create_sheet("المعاملات")
        ws2.append(["اسم المعامل", "النسبة %", "الأساس"])
        for f in facs:
            ws2.append([f["name"], float(f["pct"]), BASE_LABEL[f["base"]]])
        ws2.append(["هامش الربح", float(margin), ""])
        buf = BytesIO()
        wb.save(buf)
        name = f"price-analysis-{proj['code']}.xlsx"
        return Response(content=buf.getvalue(),
                        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        headers={"Content-Disposition": f"attachment; filename={name}; filename*=UTF-8''{quote(name)}"})
