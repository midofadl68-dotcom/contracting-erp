#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""اختبار شامل لنظام المقاولات عبر HTTP.

وضعان:

1) محلي/كامل (يحتاج قاعدة فاضية + اتصال حساب المالك):
     DATABASE_URL=postgresql://... ADMIN_PASSWORD=... python serve.py &
     pip install httpx && python smoke_test.py
   يهيّئ بيانات أساسية، ينشئ مستخدمي كل دور، يمرّر مراجعة العقد واعتماده،
   ثم دورة مستخلص IPC ودورة شراء PO ← GRN ← ترحيل، ويتحقق من القيود في القاعدة.

2) ضد خدمة منشورة (بدون أي وصول للقاعدة):
     python smoke_test.py --base-url https://xxxx.onrender.com --admin-password '...' --remote
   يشترط وجود مشروع معتمد على الخدمة (فعّل SEED_DEMO=1 أول مرة، أو استخدم مشروعًا معتمدًا لديك)،
   وينشئ مستخدمين وأرقام مستندات فريدة في كل تشغيل فلا يتعارض مع تشغيل سابق.

كلمة مرور المدير الافتراضية AdminPass123! (يمكن تغييرها بـ --admin-password).
"""
from __future__ import annotations

import argparse
import os
import sys
import time

import httpx

STATUS = {"ok": 0, "fail": 0}
BASE = "http://127.0.0.1:8123"
SUFFIX = time.strftime("%H%M%S")


def check(name: str, cond: bool, extra: str = "") -> bool:
    if cond:
        STATUS["ok"] += 1
        print(f"  PASS  {name} {extra}")
    else:
        STATUS["fail"] += 1
        print(f"  FAIL  {name} {extra}")
    return bool(cond)


def api(method: str, path: str, token: str | None = None, **kw):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    return httpx.request(method, BASE + path, headers=headers, timeout=60, **kw)


def login(user: str, password: str) -> str:
    r = api("POST", "/login", json={"username": user, "password": password})
    assert r.status_code == 200, (user, r.status_code, r.text)
    return r.json()["token"]


def section(title: str) -> None:
    print(f"== {title}")


def run_public_checks() -> None:
    section("1) endpoints عامة")
    r = api("GET", "/healthz")
    check("/healthz", r.status_code == 200 and r.json().get("ok"))
    r = api("GET", "/healthz/db")
    check("/healthz/db", r.status_code == 200 and r.json().get("db"), f"({r.status_code})")
    r = api("GET", "/docs")
    check("/docs", r.status_code == 200)
    r = api("GET", "/")
    check("الصفحة الرئيسية", r.status_code == 200 and "login" in r.text)
    r = api("GET", "/api/pending")
    check("API بدون توكن مرفوض", r.status_code in (401, 403), f"({r.status_code})")


def run_remote(args) -> int:
    run_public_checks()

    section("2) دخول المدير + مشروع موجود")
    admin = login(args.admin_username, args.admin_password)
    check("دخول المدير", bool(admin))
    users = [("acc", "accountant"), ("fm", "finance_mgr")]
    tokens: dict[str, str] = {}
    for role_short, role in users:
        username = f"sm{SUFFIX}{role_short}"
        r = api("POST", "/admin/users", admin,
                json={"username": username, "password": "Smoke!Pass1", "role": role})
        check(f"إضافة {username} ({role})", r.status_code in (201, 400),
              f"({r.status_code} {r.text[:80]})")
        tokens[role_short] = login(username, "Smoke!Pass1")

    r = api("GET", "/api/lookups", tokens["acc"])
    check("/api/lookups", r.status_code == 200, f"({r.status_code})")
    projects = r.json().get("projects", []) if r.status_code == 200 else []
    approved = [p for p in projects if p.get("contract_status") == "approved"]
    if not approved:
        print("\n  لا يوجد مشروع معتمد على هذه القاعدة. فعّل SEED_DEMO=1 مرة واحدة (README القسم ٥)،")
        print("  أو اعتمد عقد مشروع، ثم أعد تشغيل الاختبار.")
        return 1
    project_id = approved[0]["id"]

    section("3) دورة مستخلص IPC على المشروع القائم")
    r = api("POST", "/documents", tokens["acc"], json={
        "doc_type": "IPC", "doc_no": f"IPC-SMOKE-{SUFFIX}", "doc_date": time.strftime("%Y-%m-%d"),
        "project_id": project_id,
        "lines": [{"qty": "2", "unit_price": "1500", "project_id": project_id}]})
    ok = check("إنشاء المستخلص", r.status_code == 201, f"({r.status_code} {r.text[:160]})")
    if not ok:
        return 1
    doc_id = r.json()["id"]
    r = api("POST", f"/documents/{doc_id}/approve", tokens["acc"])
    check("المنشئ لا يعتمد مستنده", r.status_code in (400, 403), f"({r.status_code})")
    r = api("POST", f"/documents/{doc_id}/approve", tokens["fm"])
    check("اعتماد المستخلص (finance_mgr)", r.status_code == 200, f"({r.status_code} {r.text[:120]})")
    r = api("POST", f"/documents/{doc_id}/post", tokens["acc"])
    check("ترحيل المستخلص (accountant)", r.status_code == 200, f"({r.status_code} {r.text[:160]})")

    section("4) التقارير")
    r = api("GET", "/reports/pnl", tokens["fm"])
    check("/reports/pnl", r.status_code == 200, f"({r.status_code})")
    rows = r.json() if r.status_code == 200 else []
    check("تقرير الأرباح يعرض المشروع", any(row.get("project_code") for row in rows))
    r = api("GET", "/reports/pnl", tokens["acc"])
    check("/reports/pnl للمحاسب", r.status_code == 200)

    run_jv_flow(tokens, SUFFIX)
    run_master_data(tokens, SUFFIX)
    return 0 if STATUS["fail"] == 0 else 1


def run_local(args, psycopg) -> int:
    run_public_checks()

    section("2) دخول المدير وإضافة المستخدمين")
    admin = login(args.admin_username, args.admin_password)
    check("دخول المدير", bool(admin))
    r = api("GET", "/admin/users", admin)
    check("عرض المستخدمين", r.status_code == 200 and len(r.json()) >= 1)
    roles = [("fm", "finance_mgr"), ("acc", "accountant"), ("eng", "site_eng"),
             ("leg", "legal"), ("tax", "tax"), ("proc", "procurement"), ("store", "storekeeper")]
    for name, role in roles:
        r = api("POST", "/admin/users", admin,
                json={"username": name, "password": f"Passw0rd!{name}", "role": role})
        check(f"إضافة {name} ({role})", r.status_code == 201, f"({r.status_code} {r.text[:80]})")
    r = api("POST", "/admin/users", admin,
            json={"username": "fm", "password": "Passw0rd!fm", "role": "accountant"})
    check("رفض اسم مستخدم مكرر", r.status_code == 400, f"({r.status_code} {r.text[:60]})")
    r = api("POST", "/admin/users", admin,
            json={"username": "x", "password": "Passw0rd!x", "role": "accountant"})
    check("رفض اسم مستخدم قصير جدًا", r.status_code == 422, f"({r.status_code})")
    acc_token = login("acc", "Passw0rd!acc")
    r = api("POST", "/admin/users", acc_token,
            json={"username": "xx1", "password": "Passw0rd!x", "role": "accountant"})
    check("المحاسب لا يضيف مستخدمين (403)", r.status_code == 403, f"({r.status_code})")

    section("3) بيانات أساسية (عميل + مورد + مشروع + بند تكلفة)")
    with psycopg.connect(args.db, autocommit=True) as db:
        if db.execute("SELECT 1 FROM project WHERE code='P001'").fetchone():
            print("  القاعدة فيها مشروع P001 بالفعل — استخدم قاعدة فاضية بدون SEED_DEMO.")
            return 1
        client_id = db.execute("INSERT INTO party(kind,name) VALUES ('client','عميل تجريبي') RETURNING id").fetchone()[0]
        supplier_id = db.execute("INSERT INTO party(kind,name) VALUES ('supplier','مورد تجريبي') RETURNING id").fetchone()[0]
        project_id = db.execute(
            "INSERT INTO project(code,name,client_id,contract_value,contract_date,vat_regime,tashwin_pct) "
            "VALUES ('P001','مشروع تجريبي',%s,1000000,'2026-01-01','standard_14',10) RETURNING id",
            [client_id]).fetchone()[0]
        db.execute("INSERT INTO cost_code(project_id,code,name,budget) VALUES (%s,'C01','خامات',200000)",
                   [project_id])
        warehouse_id = db.execute("INSERT INTO warehouse(name) VALUES ('المخزن الرئيسي') RETURNING id").fetchone()[0]
        db.execute("INSERT INTO item(code,name,uom) VALUES ('CU22','ماسورة نحاس 22 مم','متر'),"
                   "('OUT-O2','مخرج أكسجين','عدد')")
    check("المشروع أُنشئ", bool(project_id))

    section("4) مراجعة العقد ثم اعتماده")
    checklist = {"F1": "fm", "F2": "fm", "F3": "fm", "F4": "fm", "F5": "fm",
                 "T1": "eng", "T2": "eng", "T3": "eng", "L1": "leg", "L2": "leg", "L3": "leg", "X1": "tax"}
    tokens = {u: login(u, f"Passw0rd!{u}") for u, _ in roles}
    r = api("POST", f"/projects/{project_id}/approve-contract", tokens["fm"])
    check("رفض اعتماد العقد قبل المراجعة", r.status_code == 400, f"({r.status_code})")
    r = api("PUT", f"/projects/{project_id}/review", tokens["acc"],
            json={"item_code": "F1", "result": "accepted", "risk": "low"})
    check("رفض مراجعة بند خارج اختصاص المحاسب", r.status_code == 400, f"({r.status_code})")
    for code, who in checklist.items():
        r = api("PUT", f"/projects/{project_id}/review", tokens[who],
                json={"item_code": code, "result": "accepted", "risk": "low"})
        if r.status_code != 200:
            check(f"مراجعة {code}", False, f"({r.status_code} {r.text[:120]})")
    check("مراجعة 12 بندًا", True)
    r = api("POST", f"/projects/{project_id}/approve-contract", tokens["acc"])
    check("المحاسب لا يعتمد العقد", r.status_code in (400, 403), f"({r.status_code})")
    r = api("POST", f"/projects/{project_id}/approve-contract", tokens["fm"])
    check("اعتماد العقد بالمدير المالي", r.status_code == 200, f"({r.status_code} {r.text[:120]})")

    section("5) دورة مستخلص IPC: إنشاء ← اعتماد ← ترحيل")
    r = api("POST", "/documents", tokens["acc"], json={
        "doc_type": "IPC", "doc_no": f"IPC-{SUFFIX}", "doc_date": "2026-12-20", "project_id": project_id,
        "lines": [{"qty": "100", "unit_price": "500", "project_id": project_id, "cost_code": "C01"}]})
    ok = check("إنشاء المستخلص (accountant)", r.status_code == 201, f"({r.status_code} {r.text[:160]})")
    if not ok:
        return 1
    ipc_id = r.json()["id"]
    r = api("POST", f"/documents/{ipc_id}/approve", tokens["acc"])
    check("المنشئ لا يعتمد مستنده", r.status_code in (400, 403), f"({r.status_code})")
    r = api("POST", f"/documents/{ipc_id}/post", tokens["acc"])
    check("لا ترحيل قبل الاعتماد", r.status_code in (400, 409), f"({r.status_code})")
    r = api("POST", f"/documents/{ipc_id}/approve", tokens["fm"])
    check("اعتماد المستخلص (finance_mgr)", r.status_code == 200, f"({r.status_code} {r.text[:120]})")
    r = api("POST", f"/documents/{ipc_id}/post", tokens["acc"])
    check("ترحيل المستخلص (accountant)", r.status_code == 200, f"({r.status_code} {r.text[:200]})")

    section("6) دورة شراء محلية: PO ← اعتماد ← GRN ← ترحيل")
    r = api("POST", "/documents", tokens["proc"], json={
        "doc_type": "PO", "doc_no": f"PO-{SUFFIX}", "doc_date": "2026-12-21", "party_id": supplier_id,
        "lines": [{"qty": "10", "unit_price": "100", "item_code": "CU22"}]})
    ok = check("إنشاء أمر شراء (procurement)", r.status_code == 201, f"({r.status_code} {r.text[:160]})")
    po_id = r.json()["id"] if ok else None
    if ok:
        r = api("POST", f"/documents/{po_id}/approve", tokens["fm"])
        check("اعتماد أمر الشراء", r.status_code == 200, f"({r.status_code} {r.text[:120]})")
        with psycopg.connect(args.db) as db:
            po_line = db.execute("SELECT id FROM document_line WHERE document_id=%s", [po_id]).fetchone()[0]
        r = api("POST", "/documents", tokens["store"], json={
            "doc_type": "GRN", "doc_no": f"GRN-{SUFFIX}", "doc_date": "2026-12-22",
            "party_id": supplier_id,
            "lines": [{"qty": "10", "unit_price": "100", "item_code": "CU22",
                       "warehouse_id": warehouse_id, "destination": "stock", "source_line": po_line}]})
        ok = check("إنشاء إذن استلام (storekeeper)", r.status_code == 201, f"({r.status_code} {r.text[:160]})")
        if ok:
            grn_id = r.json()["id"]
            r = api("POST", f"/documents/{grn_id}/approve", tokens["fm"])
            check("اعتماد الاستلام", r.status_code == 200, f"({r.status_code} {r.text[:120]})")
            r = api("POST", f"/documents/{grn_id}/post", tokens["acc"])
            check("ترحيل الاستلام (accountant)", r.status_code == 200, f"({r.status_code} {r.text[:200]})")

    section("7) النتائج في القاعدة")
    with psycopg.connect(args.db) as db:
        ipc_entry = db.execute("SELECT id FROM journal_entry WHERE document_id=%s", [ipc_id]).fetchone()
        rows = db.execute("SELECT account_code, debit, credit FROM journal_line WHERE entry_id=%s ORDER BY id",
                          [ipc_entry[0]]).fetchall() if ipc_entry else []
        entry = db.execute("SELECT status, posted_by FROM journal_entry WHERE id=%s",
                           [ipc_entry[0]]).fetchone() if ipc_entry else None
        doc = db.execute("SELECT status, approved_by, posted_by FROM document WHERE id=%s", [ipc_id]).fetchone()
        pnl = db.execute("SELECT * FROM vw_project_pnl").fetchall()
        stock = db.execute("SELECT qty, value FROM stock_balance WHERE item_code='CU22' AND warehouse_id=%s",
                           [warehouse_id]).fetchone()
    check("قيد المستخلص = 4 سطور", len(rows) == 4, str(rows))
    check("القيد مرحّل ومنسوب لمستخدم البرنامج",
          bool(entry) and entry[0] == "posted" and entry[1] == "acc", str(entry))
    check("المستند مرحّل وموقّع بالاسمين",
          doc[0] == "posted" and doc[1] == "fm" and doc[2] == "acc", str(doc))
    check("تقرير الأرباح يعمل", len(pnl) == 1, str(pnl))
    total_debit = sum(float(r[1]) for r in rows)
    total_credit = sum(float(r[2]) for r in rows)
    check("القيد متوازن", abs(total_debit - total_credit) < 0.01, f"({total_debit} / {total_credit})")
    check("رصيد المخزن بعد الاستلام", stock == (10, 1000), str(stock))

    run_jv_flow(tokens, SUFFIX)
    run_master_data(tokens, SUFFIX)

    section("8) مسارات التطبيق")
    r = api("GET", "/api/lookups", tokens["acc"])
    check("/api/lookups", r.status_code == 200 and r.json()["role"] == "accountant", f"({r.status_code})")
    r = api("GET", "/api/pending", tokens["acc"])
    check("/api/pending", r.status_code == 200, f"({r.status_code})")
    r = api("GET", "/reports/pnl", tokens["eng"])
    check("رفض /reports/pnl لغير المالي", r.status_code == 403, f"({r.status_code})")
    r = api("GET", "/healthz/db")
    check("/healthz/db بعد الاستخدام", r.status_code == 200)
    return 0


def run_master_data(tokens: dict, suffix: str) -> None:
    """إضافة وتعديل لكل نوع من البيانات الأساسية + الصلاحيات + رسائل التحقق."""
    section("البيانات الأساسية: إضافة وتعديل وصلاحيات")
    fm, acc = tokens["fm"], tokens["acc"]

    r = api("GET", "/parties", acc)
    check("المحاسب يقرأ العملاء", r.status_code == 200, f"({r.status_code})")

    payload = {"kind": "client", "name": f"عميل اختبار {suffix}", "tax_id": "100-200-300",
               "phone": "01000000000", "email": "client@example.com", "address": "القاهرة"}
    r = api("POST", "/parties", fm, json=payload)
    ok = check("إضافة عميل", r.status_code == 201, f"({r.status_code} {r.text[:120]})")
    client_id = r.json().get("id") if ok else None
    if ok:
        r = api("PUT", f"/parties/{client_id}", fm, json={**payload, "phone": "01111111111"})
        check("تعديل بيانات العميل", r.status_code == 200 and r.json()["phone"] == "01111111111",
              f"({r.status_code})")
        r = api("GET", "/parties", fm, params={"q": "عميل اختبار"})
        check("البحث في العملاء", r.status_code == 200 and any(x["id"] == client_id for x in r.json()))

    r = api("POST", "/parties", acc, json={"kind": "supplier", "name": "مورد ممنوع"})
    check("المحاسب لا يضيف عملاء (403)", r.status_code == 403, f"({r.status_code})")
    r = api("POST", "/parties", fm, json={"kind": "client", "name": "x"})
    check("رفض اسم قصير برسالة عربية",
          r.status_code == 422 and "بيانات غير صحيحة" in str(r.json().get("detail", "")),
          f"({r.status_code} {r.text[:80]})")
    r = api("POST", "/parties", fm, json={"kind": "nope", "name": "نوع خاطئ"})
    check("رفض نوع طرف غير مسموح", r.status_code == 422, f"({r.status_code})")

    project_payload = {"code": f"P{suffix}", "name": "مشروع اختبار", "client_id": client_id,
                       "contract_value": "250000", "contract_date": "2026-06-01",
                       "vat_regime": "standard_14", "retention_pct": "5",
                       "tashwin_pct": "0", "site_location": "التجمع الخامس"}
    r = api("POST", "/projects", fm, json=project_payload)
    ok = check("إضافة مشروع", r.status_code == 201, f"({r.status_code} {r.text[:160]})")
    project_id = r.json().get("id") if ok else None
    if ok:
        r = api("PUT", f"/projects/{project_id}", fm, json={**project_payload, "site_location": "العاصمة الإدارية"})
        check("تعديل المشروع", r.status_code == 200 and r.json()["site_location"] == "العاصمة الإدارية",
              f"({r.status_code})")
        r = api("POST", "/projects", fm, json={**project_payload, "code": f"PX{suffix}", "client_id": 999999})
        check("رفض مشروع بعميل غير موجود", r.status_code == 400, f"({r.status_code})")
        r = api("POST", "/projects", fm, json={**project_payload, "code": f"PY{suffix}", "vat_regime": "wrong"})
        check("رفض نظام ضريبي غير مسموح", r.status_code == 422, f"({r.status_code})")

    item_payload = {"code": f"IT{suffix}", "name": "صنف اختبار", "uom": "متر",
                    "category": "اختبار", "stock_account": "12301"}
    r = api("POST", "/items", fm, json=item_payload)
    ok = check("إضافة صنف", r.status_code == 201, f"({r.status_code} {r.text[:160]})")
    if ok:
        r = api("PUT", f"/items/{item_payload['code']}", fm, json={**item_payload, "uom": "عدد"})
        check("تعديل الصنف", r.status_code == 200 and r.json()["uom"] == "عدد", f"({r.status_code})")
        r = api("POST", "/items", fm, json=item_payload)
        check("رفض كود صنف مكرر (409)", r.status_code == 409, f"({r.status_code} {r.text[:80]})")
        r = api("POST", "/items", fm, json={**item_payload, "code": f"IX{suffix}", "stock_account": "99999"})
        check("رفض حساب مخزون غير موجود", r.status_code == 400, f"({r.status_code})")

    warehouse_payload = {"name": f"مخزن اختبار {suffix}", "project_id": project_id}
    r = api("POST", "/warehouses", fm, json=warehouse_payload)
    ok = check("إضافة مخزن", r.status_code == 201, f"({r.status_code} {r.text[:160]})")
    if ok:
        warehouse_id = r.json()["id"]
        r = api("PUT", f"/warehouses/{warehouse_id}", fm, json={"name": f"مخزن معدل {suffix}", "project_id": None})
        check("تعديل المخزن", r.status_code == 200 and r.json()["project_id"] is None, f"({r.status_code})")
    r = api("POST", "/warehouses", acc, json={"name": "مخزن ممنوع"})
    check("المحاسب لا يضيف مخازن (403)", r.status_code == 403, f"({r.status_code})")

    r = api("GET", "/api/lookups", fm)
    body = r.json() if r.status_code == 200 else {}
    check("lookups ترجع can_edit_master", body.get("can_edit_master") is True)
    check("lookups ترجع حسابات المخزون", isinstance(body.get("inventory_accounts"), list) and len(body["inventory_accounts"]) > 0)
    r = api("GET", "/api/lookups", acc)
    check("lookups: المحاسب لا يعدل البيانات الأساسية", r.json().get("can_edit_master") is False)


def run_jv_flow(tokens: dict, suffix: str) -> None:
    """قيد يومية يدوي (المرحلة 1): إنشاء محاسب ← اعتماد وترحيل مدير مالي."""
    section("قيد يومية يدوي (المرحلة 1)")
    r = api("POST", "/documents", tokens["acc"], json={
        "doc_type": "JV", "doc_no": f"JV-{suffix}", "doc_date": time.strftime("%Y-%m-%d"),
        "lines": [{"account_code": "12101", "debit": "500"},
                  {"account_code": "31101", "credit": "500"}]})
    ok = check("إنشاء قيد يدوي (accountant)", r.status_code == 201, f"({r.status_code} {r.text[:160]})")
    if not ok:
        return
    jv_id = r.json()["id"]
    r = api("POST", f"/documents/{jv_id}/approve", tokens["fm"])
    check("اعتماد القيد (finance_mgr)", r.status_code == 200, f"({r.status_code} {r.text[:120]})")
    r = api("POST", f"/documents/{jv_id}/post", tokens["fm"])
    check("ترحيل القيد (finance_mgr)", r.status_code == 200, f"({r.status_code} {r.text[:160]})")
    r = api("POST", f"/documents/{jv_id}/post", tokens["fm"])
    check("لا ترحيل مرتين", r.status_code in (400, 409), f"({r.status_code})")
    r = api("POST", "/documents", tokens["acc"], json={
        "doc_type": "JV", "doc_no": f"JV-BAD-{suffix}", "doc_date": time.strftime("%Y-%m-%d"),
        "lines": [{"account_code": "12101", "debit": "500"},
                  {"account_code": "31101", "credit": "400"}]})
    bad_ok = check("إنشاء قيد غير متوازن كمسودة", r.status_code == 201, f"({r.status_code})")
    if bad_ok:
        bad_id = r.json()["id"]
        api("POST", f"/documents/{bad_id}/approve", tokens["fm"])
        r = api("POST", f"/documents/{bad_id}/post", tokens["fm"])
        check("رفض ترحيل قيد غير متوازن", r.status_code in (400, 409), f"({r.status_code})")


def main() -> int:
    global BASE
    parser = argparse.ArgumentParser(description="اختبار شامل لنظام المقاولات")
    parser.add_argument("--base-url", default="http://127.0.0.1:8123")
    parser.add_argument("--admin-username", default="admin")
    parser.add_argument("--admin-password", default=os.environ.get("ADMIN_PASSWORD", "AdminPass123!"))
    parser.add_argument("--remote", action="store_true",
                        help="ضد خدمة منشورة: بدون وصول للقاعدة، ويشترط مشروعًا معتمدًا")
    parser.add_argument("--db", default=os.environ.get("DATABASE_URL"),
                        help="اتصال حساب المالك (للاختبار المحلي فقط)")
    args = parser.parse_args()
    BASE = args.base_url.rstrip("/")

    print(f"الهدف: {BASE} — الوضع: {'بعيد (remote)' if args.remote else 'محلي/كامل'}")
    if args.remote:
        code = run_remote(args)
    else:
        if not args.db:
            print("الاختبار المحلي يحتاج DATABASE_URL (أو --db) للتحقق من القيود. "
                  "استخدم --remote للاختبار ضد خدمة منشورة.", file=sys.stderr)
            return 2
        import psycopg
        code = run_local(args, psycopg)

    print(f"\nالنتيجة: {STATUS['ok']} ناجح، {STATUS['fail']} فاشل")
    return 1 if STATUS["fail"] or code else 0


if __name__ == "__main__":
    sys.exit(main())
