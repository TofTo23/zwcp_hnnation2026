#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

PORT="${PORT:-8000}"
HOST="${HOST:-127.0.0.1}"

echo "============================================================"
echo " HydroPlon - Wersja Testowa dla Jury (HackNation 2026 KOWR)"
echo " Wersja Rolnika : http://${HOST}:${PORT}/"
echo " Wersja Jury    : http://${HOST}:${PORT}/jury"
echo "============================================================"

if [ -x ".venv/bin/uvicorn" ]; then
  exec .venv/bin/uvicorn app.main:app --app-dir backend --host "$HOST" --port "$PORT"
else
  exec uvicorn app.main:app --app-dir backend --host "$HOST" --port "$PORT"
fi
