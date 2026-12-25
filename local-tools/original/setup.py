"""إعداد تجريبي لمرة واحدة: ينشئ القاعدة والمستخدمين وبيانات للتجربة."""
import getpass, secrets, sys
from pathlib import Path
import psycopg

here = Path(__file__).parent
DB = "contracting"

def ask(prompt):
    while True:
        p = getpass.getpass(prompt)
        if len(p) >= 8:
            return p
        print("8 characters minimum")

admin_pw = getpass.getpass("PostgreSQL password (chosen during installation): ")
users_pw = ask("New password for app users fm / acc / eng: ")
base = dict(host="localhost", port=5432, user="postgres", password=admin_pw, client_encoding="utf8")

with psycopg.connect(dbname="postgres", autocommit=True, **base) as db:
    if db.execute("SELECT 1 FROM pg_database WHERE datname=%s", [DB]).fetchone() or \
       db.execute("SELECT 1 FROM pg_roles WHERE rolname='erp_api'").fetchone():
        sys.exit("Already installed. Run start.bat")
    db.execute(f"CREATE DATABASE {DB} ENCODING 'UTF8' TEMPLATE template0")

with psycopg.connect(dbname=DB, autocommit=True, **base) as db:
    for name in ("contracting_erp_core", "manufacturing_posting", "contracts_tashwinat",
                 "purchasing_users", "backend_setup"):
        db.execute((here / f"{name}.sql").read_text(encoding="utf-8"))
        print("OK", name)
    api_pw = secrets.token_hex(16)
    db.execute(psycopg.sql.SQL("ALTER ROLE erp_api PASSWORD {}").format(psycopg.sql.Literal(api_pw)))
    for user, role in (("fm", "finance_mgr"), ("acc", "accountant"), ("eng", "site_eng")):
        db.execute("INSERT INTO app_user(username,password_hash,role) VALUES (%s, crypt(%s, gen_salt('bf',10)), %s)",
                   [user, users_pw, role])
    db.execute("INSERT INTO fiscal_period(start_date,end_date) VALUES ('2026-01-01','2026-12-31'),('2027-01-01','2027-12-31')")
    db.execute("INSERT INTO party(kind,name) VALUES ('client','عميل تجريبي'),('supplier','مورد تجريبي')")
    db.execute("INSERT INTO project(code,name,client_id,contract_value,contract_date,vat_regime) "
               "VALUES ('P001','مشروع تجريبي',1,1000000,'2026-01-01','standard_14')")
    db.execute("INSERT INTO warehouse(name) VALUES ('المخزن الرئيسي')")
    db.execute("INSERT INTO item(code,name,uom) VALUES ('CU22','ماسورة نحاس 22 مم','متر'),('OUT-O2','مخرج أكسجين','عدد')")

(here / "config.env").write_text(
    f"DATABASE_URL=postgresql://erp_api:{api_pw}@localhost:5432/{DB}\nJWT_SECRET={secrets.token_hex(32)}\n",
    encoding="utf-8")
print("Done. Now run start.bat")

from upgrade import upgrade
upgrade(admin_pw)
