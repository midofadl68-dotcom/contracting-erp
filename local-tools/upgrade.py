#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ترقية قاعدة قائمة + تجهيز حساب النسخ الاحتياطي erp_backup.

  export DATABASE_URL="postgresql://<owner>:<password>@<host>:5432/<db>"
  python upgrade.py                        # يطبّق ترقيات migrate.py الناقصة ثم يجهّز erp_backup
  python upgrade.py --check                # الحالة فقط: schema_version + الترقيات + erp_backup
  python upgrade.py --baseline <إصدار>     # يسجّل إصدارًا كأنه مطبّق (لقاعدة طُبّق عليها يدويًا)

مصدر الترقيات هو `migrate.py` نفسه الذي يشغّله الدليل، فلا يوجد نظامان:
كل ملف يسجّل إصداره في `schema_version` (عمود version نصي).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import bootstrap as bs  # noqa: E402
import migrate  # noqa: E402


def show(conn) -> None:
    exists = conn.execute("SELECT to_regclass('public.schema_version') IS NOT NULL").fetchone()[0]
    print(f"جدول schema_version: {'موجود' if exists else 'غير موجود'}")
    if exists:
        for row in conn.execute(
                "SELECT version, applied_at FROM schema_version ORDER BY version").fetchall():
            print(f"  {row[0]:<24} {row[1]}")
    print("ترقيات معروفة في migrate.py:")
    for version, filename, label in migrate.MIGRATIONS:
        print(f"  {version:<24} sql/{filename} — {label}")
    role = conn.execute("SELECT 1 FROM pg_roles WHERE rolname = 'erp_backup'").fetchone()
    print(f"حساب erp_backup: {'موجود' if role else 'غير موجود'}")


def main() -> int:
    parser = argparse.ArgumentParser(description="ترقية قاعدة نظام المقاولات")
    parser.add_argument("--check", action="store_true", help="عرض الحالة فقط")
    parser.add_argument("--baseline", help="تسجيل إصدار كأنه مطبّق")
    args = parser.parse_args()

    dsn = bs.env("ADMIN_DATABASE_URL") or bs.env("DATABASE_URL")
    if not dsn:
        print("DATABASE_URL غير مضبوط.", file=sys.stderr)
        return 2

    if args.baseline:
        try:
            with bs.connect(dsn) as conn:
                conn.execute("CREATE TABLE IF NOT EXISTS schema_version ("
                             "version text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now(), "
                             "note text)")
                conn.execute("INSERT INTO schema_version(version, note) VALUES (%s, %s) "
                             "ON CONFLICT (version) DO NOTHING",
                             [args.baseline, "سُجّل يدويًا بواسطة upgrade.py --baseline"])
            print(f"سُجّل الإصدار {args.baseline} كأنه مطبّق.")
        except bs.BootstrapError as exc:
            print(f"[فشل] {exc}", file=sys.stderr)
            return 1
        if args.check:
            with bs.connect(dsn) as conn:
                show(conn)
        return 0

    if args.check:
        try:
            with bs.connect(dsn) as conn:
                show(conn)
        except bs.BootstrapError as exc:
            print(f"[فشل] {exc}", file=sys.stderr)
            return 1
        return 0

    code = migrate.main([])
    if code != 0:
        return code
    try:
        with bs.connect(dsn) as conn:
            backup = bs.ensure_backup_role(conn)
            if backup:
                print(backup)
    except bs.BootstrapError as exc:
        print(f"[تحذير] {exc}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
