#!/usr/bin/env bash
# تشغيل محلي سريع: يهيّئ القاعدة ثم يشغّل التطبيق على http://localhost:8000
# الاستخدام: DATABASE_URL=postgresql://... ADMIN_PASSWORD=... ./start.sh
set -euo pipefail
cd "$(dirname "$0")"
export PORT="${PORT:-8000}"
exec python3 serve.py
