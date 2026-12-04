#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
if [ -f .env ]; then
  set -a
  source .env
  set +a
fi
task_python=python
if [ -x .venv/bin/python ]; then task_python=.venv/bin/python; fi
exec "$task_python" -m uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-${APP_PORT:-3000}}" --no-access-log
