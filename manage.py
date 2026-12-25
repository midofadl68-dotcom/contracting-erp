#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""إدارة مستخدمي النظام من سطر الأوامر (محليًا، أو على خطة Render المدفوعة التي بها Shell).

  python manage.py list-users
  python manage.py add-user --username acc --role accountant
  python manage.py set-password --username admin

يقرأ DATABASE_URL (اتصال حساب المالك) من البيئة، ويكتب hash بـ crypt/gen_salt (pgcrypto).
"""
from __future__ import annotations

import argparse
import getpass
import os
import sys

import psycopg

ROLES = ("admin", "finance_mgr", "accountant", "site_eng",
         "procurement", "storekeeper", "legal", "tax")


def connect() -> psycopg.Connection:
    dsn = os.environ.get("ADMIN_DATABASE_URL") or os.environ.get("DATABASE_URL")
    if not dsn:
        sys.exit("DATABASE_URL غير مضبوط.")
    return psycopg.connect(dsn, autocommit=True)


def ask_password(username: str) -> str:
    first = getpass.getpass(f"كلمة مرور {username}: ")
    if len(first) < 8:
        sys.exit("كلمة المرور أقل من 8 أحرف.")
    if first != getpass.getpass("أعد كتابتها: "):
        sys.exit("الكلمتان غير متطابقتين.")
    return first


def main() -> int:
    parser = argparse.ArgumentParser(description="إدارة مستخدمي نظام المقاولات")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("list-users", help="عرض المستخدمين")

    add = sub.add_parser("add-user", help="إضافة مستخدم")
    add.add_argument("--username", required=True)
    add.add_argument("--role", required=True, choices=ROLES)
    add.add_argument("--password", help="بدون هذا الخيار تُطلب كلمة المرور تفاعليًا")

    setpw = sub.add_parser("set-password", help="تغيير كلمة مرور مستخدم")
    setpw.add_argument("--username", required=True)
    setpw.add_argument("--password", help="بدون هذا الخيار تُطلب كلمة المرور تفاعليًا")

    args = parser.parse_args()
    with connect() as db:
        if args.command == "list-users":
            rows = db.execute(
                "SELECT id, username, role, is_active FROM app_user ORDER BY id").fetchall()
            if not rows:
                print("لا يوجد مستخدمون.")
            for row in rows:
                print(f"{row[0]:>4}  {row[1]:<20} {row[2]:<14} {'نشط' if row[3] else 'موقوف'}")
            return 0

        if args.command == "add-user":
            password = args.password or ask_password(args.username)
            try:
                db.execute(
                    "INSERT INTO app_user(username, password_hash, role) "
                    "VALUES (%s, crypt(%s, gen_salt('bf', 12)), %s)",
                    [args.username, password, args.role])
            except psycopg.errors.UniqueViolation:
                sys.exit(f"المستخدم «{args.username}» موجود بالفعل.")
            print(f"أُضيف المستخدم «{args.username}» بدور {args.role}.")
            return 0

        if args.command == "set-password":
            password = args.password or ask_password(args.username)
            row = db.execute(
                "UPDATE app_user SET password_hash = crypt(%s, gen_salt('bf', 12)), is_active = true "
                "WHERE username = %s RETURNING id",
                [password, args.username]).fetchone()
            if not row:
                sys.exit(f"لا يوجد مستخدم باسم «{args.username}».")
            print(f"تم تغيير كلمة مرور «{args.username}».")
            return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
