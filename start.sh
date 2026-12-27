#!/usr/bin/env bash
# Sets everything up and runs the live coach at http://localhost:8001
set -e
cd "$(dirname "$0")"
[ -f .env ] || { cp .env.example .env; echo "Created .env. Add your Sarvam key there. Until then the browser's own voice is used."; }
[ -d .venv-live ] || python3 -m venv .venv-live
.venv-live/bin/pip install -q -r requirements-live.txt
echo "Open http://localhost:8001"
exec .venv-live/bin/uvicorn live.server:app --port "${PORT:-8001}" --no-access-log --log-level warning --ws-max-size 8192
