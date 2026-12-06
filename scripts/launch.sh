#!/usr/bin/env bash
# VBI — start the backend (foreground) and the Quick Access companion.
#
#   ./scripts/launch.sh            # companion + backend in foreground
#   ./scripts/launch.sh --backend-only   # backend only, no companion
#
# For the fully daemonized launcher (backend + companion + browser), use
# ./scripts/launch_vbi.sh instead.
set -euo pipefail
cd "$(dirname "$0")/.."

BACKEND_ONLY=0
for arg in "$@"; do
  case "$arg" in
    --backend-only|--no-companion) BACKEND_ONLY=1 ;;
    *) echo "Unknown flag: $arg" >&2; exit 2 ;;
  esac
done

# If the backend is already running, don't double-bind the port.
if curl -fsS --max-time 3 http://127.0.0.1:8001/api/ping >/dev/null 2>&1; then
  echo "Backend already running on :8001 — launching companion only."
  if [ "$BACKEND_ONLY" -eq 0 ] && [ -d macos/VBIQuickAccess/VBIQuickAccess.app ]; then
    open macos/VBIQuickAccess/VBIQuickAccess.app
  fi
  exit 0
fi

# Launch the invisible companion first (it needs no window).
if [ "$BACKEND_ONLY" -eq 0 ] && [ -d macos/VBIQuickAccess/VBIQuickAccess.app ]; then
  open macos/VBIQuickAccess/VBIQuickAccess.app && echo "Quick Access companion launched"
fi

export VBI_OFFLINE_MODE=true
export VBI_ALLOW_EXTERNAL_NETWORK=false
export HF_HUB_OFFLINE=1
export TRANSFORMERS_OFFLINE=1
export HF_DATASETS_OFFLINE=1
export ANONYMIZED_TELEMETRY=False
export CHROMA_TELEMETRY=False
export OLLAMA_FLASH_ATTENTION=1
export OLLAMA_KV_CACHE_TYPE=q8_0
export OLLAMA_KEEP_ALIVE=5m

# Verify SQLite integrity before launch
if [ -f "database/vbi.db" ]; then
  .venv/bin/python -c "import sqlite3; c=sqlite3.connect('database/vbi.db'); assert c.execute('PRAGMA integrity_check').fetchone()[0]=='ok'"
fi

echo "Starting V Business Intelligence on http://127.0.0.1:8001 (100% Offline AirLLM Mode)..."
exec .venv/bin/uvicorn app.server:app --host 127.0.0.1 --port 8001
