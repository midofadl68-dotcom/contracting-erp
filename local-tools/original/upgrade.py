"""يرقي قاعدة موجودة ويجهز حساب النسخ الاحتياطي. آمن لو شُغّل أكثر من مرة."""
import getpass, secrets
from pathlib import Path
import psycopg
from psycopg import sql

here = Path(__file__).parent

def upgrade(admin_pw):
    with psycopg.connect(host="localhost", dbname="contracting", user="postgres", password=admin_pw,
                         client_encoding="utf8", autocommit=True) as db:
        if not db.execute("SELECT to_regclass('schema_version') IS NOT NULL").fetchone()[0]:
            db.execute((here / "upgrade_01.sql").read_text(encoding="utf-8"))
            print("OK upgrade_01")
        cfg = here / "config.env"
        if "BACKUP_PASSWORD=" not in cfg.read_text(encoding="utf-8"):
            pw = secrets.token_hex(16)
            exists = db.execute("SELECT 1 FROM pg_roles WHERE rolname='erp_backup'").fetchone()
            verb = "ALTER" if exists else "CREATE"
            db.execute(sql.SQL(verb + " ROLE erp_backup LOGIN PASSWORD {}").format(sql.Literal(pw)))
            db.execute("GRANT pg_read_all_data TO erp_backup")
            with cfg.open("a", encoding="utf-8") as f:
                f.write(f"BACKUP_PASSWORD={pw}\n")

if __name__ == "__main__":
    upgrade(getpass.getpass("PostgreSQL password: "))
    print("Done")
