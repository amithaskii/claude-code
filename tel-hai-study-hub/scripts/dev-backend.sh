#!/usr/bin/env bash
# Start the local API on http://127.0.0.1:8000 (macOS and Linux).
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT/backend"

if [ ! -d .venv ]; then
  python3 -m venv .venv
  .venv/bin/pip install -e ".[dev]"
fi

exec .venv/bin/uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000 --reload
