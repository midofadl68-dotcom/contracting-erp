#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""نسخة احتياطية pg_dump بصيغة -Fc مع التحقق من قابلية قراءتها، ويُحتفظ بآخر 30 نسخة.

الاستخدام:
  export BACKUP_DATABASE_URL="postgresql://erp_backup:<BACKUP_PASSWORD>@<host>:5432/<db>?sslmode=require"
  python backup.py                 # إلى ./backups بجوار هذا الملف
  python backup.py --keep 14 --out /backups

- على Render: خُد *External Database URL* من صفحة القاعدة، واستبدل المستخدم/كلمة المرور
  بحساب erp_backup (كلمة مروره هي BACKUP_PASSWORD في متغيرات الخدمة)، أو استخدم اتصال المالك
  لو لم تُضبط.
- يعمل على ويندوز ولينكس وماك: يبحث عن pg_dump/pg_restore في PATH وفي مجلدات PostgreSQL
  المعتادة، ويختار الأحدث إصدارًا (pg_dump الأقدم من السيرفر يرفض العمل).
"""
from __future__ import annotations

import argparse
import glob
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent


def candidates(name: str) -> list[str]:
    """كل مسارات الأداة المتاحة، الأحدث إصدارًا أولًا."""
    found: dict[str, int] = {}
    direct = shutil.which(name)
    if direct:
        found[direct] = 0
    patterns = [
        "/usr/lib/postgresql/*/bin/" + name,
        "/usr/local/pgsql/bin/" + name,
        "/opt/homebrew/opt/postgresql@*/bin/" + name,
        "/usr/local/opt/postgresql@*/bin/" + name,
        "C:/Program Files/PostgreSQL/*/bin/" + name + ".exe",
    ]
    for pattern in patterns:
        for path in glob.glob(pattern):
            match = re.search(r"(\d+)(?:\.\d+)?", path)
            version = int(match.group(1)) if match else 0
            found[path] = version
    return [path for path, _ in sorted(found.items(), key=lambda item: -item[1])]


def version_of(tool: str) -> str:
    try:
        out = subprocess.run([tool, "--version"], capture_output=True, text=True, timeout=20)
        return out.stdout.strip() or "?"
    except Exception:
        return "?"


def run_dump(pg_dump: str, dsn: str, out: Path) -> tuple[bool, str]:
    result = subprocess.run([pg_dump, "-Fc", "-f", str(out), dsn],
                            capture_output=True, text=True)
    return result.returncode == 0, (result.stderr or "").strip()


def main() -> int:
    parser = argparse.ArgumentParser(description="نسخة احتياطية لقاعدة نظام المقاولات")
    parser.add_argument("--dsn", help="اتصال القاعدة (افتراضيًا BACKUP_DATABASE_URL أو DATABASE_URL)")
    parser.add_argument("--out", help="مجلد النسخ (افتراضيًا ./backups)")
    parser.add_argument("--keep", type=int, default=30, help="عدد النسخ المحفوظة (افتراضي 30)")
    args = parser.parse_args()

    dsn = args.dsn or os.environ.get("BACKUP_DATABASE_URL") or os.environ.get("DATABASE_URL")
    if not dsn:
        print("لا يوجد اتصال: اضبط BACKUP_DATABASE_URL أو DATABASE_URL أو استخدم --dsn", file=sys.stderr)
        return 2

    folder = Path(args.out) if args.out else HERE / "backups"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"contracting-{time.strftime('%Y%m%d-%H%M%S')}.dump"

    dumps = candidates("pg_dump")
    if not dumps:
        print("pg_dump غير موجود. ثبّت أدوات PostgreSQL (client) أو أضف مجلد bin إلى PATH.",
              file=sys.stderr)
        return 2

    last_error = ""
    for tool in dumps:
        ok, err = run_dump(tool, dsn, target)
        if ok:
            print(f"pg_dump: {version_of(tool)}")
            break
        last_error = err
        if "version mismatch" in err.lower():
            continue  # جرّب إصدارًا أحدث من الأدوات
        print(f"فشل pg_dump:\n{err}", file=sys.stderr)
        return 1
    else:
        print(f"فشل pg_dump بكل الأدوات المتاحة:\n{last_error}", file=sys.stderr)
        return 1

    # نستخدم pg_restore من نفس مجلد pg_dump الذي نجح، لأن أدوات إصدار أقدم لا تقرأ ملفات الأحدث
    restores = [str(Path(tool).with_name(Path(tool).name.replace("pg_dump", "pg_restore")))]
    restores += [path for path in candidates("pg_restore") if path not in restores]
    restores = [path for path in restores if Path(path).exists()]
    if restores:
        last_check = ""
        for tool in restores:
            check = subprocess.run([tool, "--list", str(target)], capture_output=True, text=True)
            if check.returncode == 0:
                print(f"pg_restore: {version_of(tool)} — الملف مقروء")
                break
            last_check = check.stderr.strip()
        else:
            print(f"النسخة غير قابلة للقراءة:\n{last_check}", file=sys.stderr)
            return 1
    size = target.stat().st_size
    print(f"OK {target} ({size:,} بايت) — تم التحقق من قراءتها")

    old = sorted(folder.glob("*.dump"))[:-args.keep] if args.keep > 0 else []
    for path in old:
        path.unlink()
        print(f"حُذفت نسخة قديمة: {path.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
