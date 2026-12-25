#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""نقطة تشغيل الإنتاج: تهيئة القاعدة ثم تشغيل uvicorn.

Render يشغّل هذا الملف (startCommand في render.yaml).
  - يهيّئ القاعدة عبر bootstrap.py أولًا (آمن التكرار، ويعيد المحاولة لو القاعدة لم تجهز).
  - يضبط DATABASE_URL على اتصال حساب التطبيق المقيّد erp_api قبل تحميل app.py.
  - BOOTSTRAP_SKIP=1 يتخطى التهيئة (للطوارئ لو أردت تشغيل التطبيق بدونها).
"""
from __future__ import annotations

import os
import time


def prepare_database() -> None:
    if str(os.environ.get("BOOTSTRAP_SKIP", "0")).lower() in ("1", "true", "yes", "on"):
        print("[serve] BOOTSTRAP_SKIP=1 — تخطي تهيئة القاعدة", flush=True)
        return
    import bootstrap

    attempts = int(os.environ.get("BOOTSTRAP_ATTEMPTS", "6"))
    delay = float(os.environ.get("BOOTSTRAP_RETRY_DELAY", "10"))
    for attempt in range(1, attempts + 1):
        try:
            dsn = bootstrap.run_bootstrap()
        except Exception as exc:  # نطبع أي سبب ثم نعيد المحاولة
            print(f"[serve] محاولة التهيئة {attempt}/{attempts} فشلت: {exc}", flush=True)
            if attempt == attempts:
                print("[serve] التهيئة فشلت نهائيًا — التطبيق لن يبدأ. "
                      "راجع السجل أعلاه، أو شغّل بـ BOOTSTRAP_SKIP=1 مؤقتًا.", flush=True)
                raise SystemExit(1)
            time.sleep(delay)
            continue
        os.environ["DATABASE_URL"] = dsn
        print("[serve] التهيئة تمت — تشغيل التطبيق", flush=True)
        return


def main() -> None:
    prepare_database()
    import uvicorn

    port = int(os.environ.get("PORT", "8000"))
    workers = int(os.environ.get("WEB_CONCURRENCY", "1"))
    if workers > 1:
        print("[serve] تنبيه: أكثر من عامل واحد على الخطة المجانية (512MB) قد يستنزف الذاكرة", flush=True)
    uvicorn.run(
        "app:app",
        host="0.0.0.0",
        port=port,
        workers=workers,
        proxy_headers=True,
        forwarded_allow_ips="*",
        log_level=os.environ.get("LOG_LEVEL", "info"),
    )


if __name__ == "__main__":
    main()
