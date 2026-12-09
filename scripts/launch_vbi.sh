#!/usr/bin/env bash
# VBI — launch the whole platform: backend + Ollama + Quick Access companion.
# Portable: derives repo dir from script location (no hardcoded paths).
set -euo pipefail
REPO_DIR="$(cd "$(dirname "$0")/.." && pwd)"
URL="http://127.0.0.1:8001"
APP="$REPO_DIR/macos/VBIQuickAccess/VBIQuickAccess.app"

# `vbi stop` — tear down backend, companion app, and loaded Ollama models.
if [ "${1:-}" = "stop" ]; then
  "$REPO_DIR/scripts/stop.sh"
  if [ -d "$APP" ]; then
    osascript -e 'quit app "VBIQuickAccess"' >/dev/null 2>&1 || pkill -f "VBIQuickAccess.app/Contents/MacOS" 2>/dev/null || true
  fi
  echo "VBI stopped. Run \`vbi\` to start everything again."
  exit 0
fi

# 1) Backend (daemonized, idempotent)
"$REPO_DIR/scripts/start_backend.sh"

# 2) Ollama runtime
if ! curl -fsS --max-time 3 http://127.0.0.1:11434/api/tags >/dev/null 2>&1; then
  (ollama serve > /tmp/ollama_serve.log 2>&1 &) || true
fi

# 3) Quick Access companion (invisible menu-bar app — no window opens)
if [ -d "$APP" ]; then
  open "$APP" && echo "Quick Access companion launched (blue dot in menu bar)"
else
  echo "Note: companion not built — cd macos/VBIQuickAccess && ./scripts/setup.sh"
fi

# 4) Web UI
if command -v open >/dev/null 2>&1; then
  open "$URL"
else
  echo "Open $URL in your browser."
fi

echo "V Business Intelligence is running at $URL"
