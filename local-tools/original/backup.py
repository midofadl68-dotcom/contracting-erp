"""نسخة احتياطية مع التأكد من قابلية قراءتها. يُحتفظ بآخر 30 نسخة."""
import os, shutil, subprocess, sys, time
from pathlib import Path

here = Path(__file__).parent
cfg = dict(l.split("=", 1) for l in (here / "config.env").read_text(encoding="utf-8").splitlines() if l)

def tool(name):
    found = shutil.which(name) or next(iter(sorted(Path("C:/Program Files/PostgreSQL").glob(f"*/bin/{name}.exe"), reverse=True)), None)
    if not found:
        sys.exit(f"{name} not found")
    return str(found)

folder = here / "backups"
folder.mkdir(exist_ok=True)
out = folder / f"contracting-{time.strftime('%Y%m%d-%H%M%S')}.dump"
env = {**os.environ, "PGPASSWORD": cfg["BACKUP_PASSWORD"]}
subprocess.run([tool("pg_dump"), "-h", "localhost", "-U", "erp_backup", "-Fc", "-f", str(out), "contracting"], env=env, check=True)
subprocess.run([tool("pg_restore"), "--list", str(out)], check=True, stdout=subprocess.DEVNULL)
for old in sorted(folder.glob("*.dump"))[:-30]:
    old.unlink()
print("OK", out)
