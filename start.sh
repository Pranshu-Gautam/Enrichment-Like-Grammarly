#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PYTHON="$ROOT/.venv/bin/python"

if [[ ! -x "$PYTHON" ]]; then
  echo "[error] Missing $PYTHON"
  echo "[hint] Run: python3 -m venv .venv"
  echo "[hint] Run: .venv/bin/python -m pip install -r backend/requirements.txt"
  exit 1
fi

exec "$PYTHON" "$ROOT/scripts/dev.py" "$@"
