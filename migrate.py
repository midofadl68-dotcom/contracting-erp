#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ترقية قاعدة قائمة إلى المرحلة 1 (الأساس المحاسبي) — آمنة التكرار وبلا فقد بيانات.

  DATABASE_URL=...            اتصال حساب مالك القاعدة (Render يوفره).
  ADMIN_DATABASE_URL=...      بديل اختياري.
  python migrate.py --dry-run يعرض ما سيُنفَّذ دون تنفيذ.

كل ترقية ملف SQL مستقل داخل معاملة واحدة، ويُسجَّل في schema_version.
إعادة التشغيل على قاعدة مطبّقة لا تغيّر شيئاً (كل الأوامر IF NOT EXISTS / OR REPLACE).
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import psycopg

HERE = Path(__file__).resolve().parent
SQL_DIR = HERE / "sql"
LOCK_KEY = 4400231002  # قفل استشاري: يمنع ترقيتين متزامنتين

MIGRATIONS = [
    ("2026.12.25-phase1", "phase1_accounting.sql",
     "قيود يدوية وسندات قبض/صرف، فاتورة مورد محلية، حماية الترحيل، تقارير الميزان والقوائم"),
]


def error_text(exc: Exception) -> str:
    diag = getattr(exc, "diag", None)
    primary = getattr(diag, "message_primary", None)
    return primary or str(exc).strip().splitlines()[0]


def applied_versions(conn: psycopg.Connection) -> set[str]:
    if not conn.execute("SELECT to_regclass('public.schema_version') IS NOT NULL").fetchone()[0]:
        return set()
    return {row[0] for row in conn.execute("SELECT version FROM schema_version").fetchall()}


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    dry = "--dry-run" in args
    dsn = os.environ.get("ADMIN_DATABASE_URL") or os.environ.get("DATABASE_URL")
    if not dsn:
        print("[فشل] DATABASE_URL غير مضبوط (اتصال حساب مالك القاعدة).")
        return 1
    if dry:
        for version, filename, label in MIGRATIONS:
            print(f"[dry-run] {version} ← sql/{filename} — {label}")
        return 0

    try:
        conn = psycopg.connect(dsn, autocommit=True, connect_timeout=15)
    except psycopg.Error as exc:
        print(f"[فشل] تعذّر الاتصال: {error_text(exc)}")
        return 1

    with conn:
        conn.execute("SELECT pg_advisory_lock(%s)", [LOCK_KEY])
        try:
            before = applied_versions(conn)
            for version, filename, label in MIGRATIONS:
                path = SQL_DIR / filename
                if not path.exists():
                    print(f"[فشل] ملف الترقية مفقود: {path}")
                    return 1
                print(f"[migrate] {version} — {label}")
                if version in before:
                    print("[migrate] مسجّلة مسبقاً في schema_version — إعادة تحقق فقط (idempotent)")
                try:
                    conn.execute(path.read_text(encoding="utf-8"))
                except psycopg.Error as exc:
                    try:
                        conn.execute("ROLLBACK")
                    except psycopg.Error:
                        pass
                    print(f"[فشل] {filename}: {error_text(exc)}")
                    print("[فشل] لم تُسجَّل الترقية في schema_version. القاعدة كما كانت قبل الملف.")
                    return 1
            after = applied_versions(conn)
            row = conn.execute(
                "SELECT count(*) FROM document").fetchone()[0]
            lines = conn.execute("SELECT count(*) FROM journal_line").fetchone()[0]
            print("")
            print("================ ملخص الترقية ================")
            print(f"إصدارات مسجّلة : {', '.join(sorted(after)) or 'لا شيء'}")
            print(f"جديد هذه المرة : {', '.join(sorted(after - before)) or 'لا شيء (كلها مطبقة)'}")
            print(f"المستندات      : {row}")
            print(f"سطور القيود    : {lines}")
            print("=============================================")
            return 0
        finally:
            try:
                conn.execute("SELECT pg_advisory_unlock(%s)", [LOCK_KEY])
            except psycopg.Error:
                pass


if __name__ == "__main__":
    raise SystemExit(main())
