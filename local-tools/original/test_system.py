import os
from pathlib import Path
import psycopg
for line in Path("config.env").read_text().splitlines():
    k, v = line.split("=", 1); os.environ[k] = v
from fastapi.testclient import TestClient
from app import app
c = TestClient(app)
db = psycopg.connect("host=localhost dbname=contracting user=postgres password=testpass1", autocommit=True)
q = lambda s, *a: db.execute(s, a or None)
for u, r in (("proc", "procurement"), ("store", "storekeeper"), ("law", "legal"), ("tax", "tax")):
    q("INSERT INTO app_user(username,password_hash,role) VALUES (%s,crypt('testpass2',gen_salt('bf')),%s)", u, r)
for code, dept in q("SELECT code,dept FROM contract_checklist").fetchall():
    who = {"financial": "fm", "technical": "eng", "legal": "law", "tax": "tax"}[dept]
    q("SELECT set_config('app.user_id',(SELECT id::text FROM app_user WHERE username=%s),false)", who)
    q("INSERT INTO contract_review(project_id,item_code,result,risk) VALUES (1,%s,'accepted','low')", code)
q("SELECT set_config('app.user_id',(SELECT id::text FROM app_user WHERE username='fm'),false)")
q("UPDATE project SET contract_status='approved'")
H = {u: {"Authorization": "Bearer " + c.post("/login", json={"username": u, "password": "testpass2"}).json()["token"]}
     for u in ("fm", "acc", "eng", "proc", "store")}
n = 0
def call(user, url, body=None, expect=200):
    global n
    r = c.post(url, headers=H[user], json=body)
    assert r.status_code == expect, (user, url, r.status_code, r.text)
    n += 1
    return r.json()
def doc(user, t, no, lines, **kw):
    return call(user, "/documents", {"doc_type": t, "doc_no": no, "doc_date": "2026-05-01", "lines": lines, **kw}, 201)["id"]
def line_of(d): return q("SELECT id FROM document_line WHERE document_id=%s", d).fetchone()[0]
# شراء محلي
po = doc("proc", "PO", "PO1", [{"qty": 10, "unit_price": 100, "item_code": "CU22"}], party_id=2)
call("fm", f"/documents/{po}/approve")
grn = doc("store", "GRN", "G1", [{"qty": 10, "unit_price": 100, "item_code": "CU22", "warehouse_id": 1,
          "destination": "stock", "source_line": line_of(po)}], party_id=2)
call("fm", f"/documents/{grn}/approve"); call("acc", f"/documents/{grn}/post")
inv = lambda no, qty: doc("acc", "SUP_INV", no, [{"qty": qty, "unit_price": 100, "item_code": "CU22",
          "source_line": line_of(grn)}], party_id=2, vat_amount=qty * 14)
i1 = inv("S1", 10); call("fm", f"/documents/{i1}/approve"); call("acc", f"/documents/{i1}/post")
i2 = inv("S2", 1); call("fm", f"/documents/{i2}/approve"); call("acc", f"/documents/{i2}/post", expect=400)
# قيد يدوي وعكسه
jv = lambda no, cr: call("acc", "/journal", {"doc_no": no, "doc_date": "2026-05-02", "lines": [
          {"account_code": "12101", "debit": 500}, {"account_code": "31101", "credit": cr}]}, 201)["id"]
j = jv("J1", 500); call("fm", f"/documents/{j}/approve"); call("fm", f"/documents/{j}/post")
bad = jv("J2", 400); call("fm", f"/documents/{bad}/approve"); call("fm", f"/documents/{bad}/post", expect=400)
rev = {"on": "2026-05-03", "reason": "خطأ"}
call("acc", f"/documents/{j}/reverse", rev, 400); call("fm", f"/documents/{j}/reverse", rev)
call("fm", f"/documents/{j}/reverse", rev, 400)
# مرحل بلا قيد
try:
    q("UPDATE document SET status='posted' WHERE id=%s", bad); raise SystemExit("FAIL: posted without entry")
except psycopg.errors.RaiseException:
    n += 1
# سقف العقد ثم العكس يفتح السقف
def ipc(no, v):
    d = doc("acc", "IPC", no, [{"qty": 1, "unit_price": v}], project_id=1, party_id=1)
    call("fm", f"/documents/{d}/approve"); return d
a = ipc("I1", 900000); call("acc", f"/documents/{a}/post")
b = ipc("I2", 200000); call("acc", f"/documents/{b}/post", expect=400)
call("fm", f"/documents/{a}/reverse", rev); call("acc", f"/documents/{b}/post")
tb = c.get("/reports/trial-balance?date_from=2026-01-01&date_to=2026-12-31", headers=H["acc"]).json()
assert abs(sum(r["closing"] for r in tb)) < 0.001 and tb; n += 1
codes = [c.post("/login", json={"username": "store", "password": "x"}).status_code for _ in range(6)]
assert codes == [401] * 5 + [429], codes; n += 1
print("ALL PASSED:", n, "checks")
