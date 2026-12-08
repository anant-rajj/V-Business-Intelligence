#!/usr/bin/env bash
# Install (or remove) the VBI backend as a per-user launchd agent.
#
# The agent runs uvicorn directly — no app window, no Dock icon, nothing
# visible. It starts at login and restarts automatically if it crashes.
# Quick Access / the web GUI at http://127.0.0.1:8001 keep working.
#
#   ./scripts/install_backend_service.sh           # install + start now
#   ./scripts/install_backend_service.sh --remove  # uninstall
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
LABEL="ai.vbi.backend"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
UID_NUM="$(id -u)"
DOMAIN="gui/$UID_NUM"

if [ "${1:-}" = "--remove" ]; then
  launchctl bootout "$DOMAIN/$LABEL" 2>/dev/null || true
  rm -f "$PLIST"
  echo "Removed $LABEL — backend will no longer auto-start."
  exit 0
fi

[ -x "$ROOT/.venv/bin/uvicorn" ] || { echo "Missing $ROOT/.venv — run ./scripts/install.sh first." >&2; exit 1; }
mkdir -p "$HOME/Library/LaunchAgents" "$ROOT/logs"

cat > "$PLIST" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key>
  <array>
    <string>$ROOT/.venv/bin/python</string>
    <string>$ROOT/.venv/bin/uvicorn</string>
    <string>app.server:app</string>
    <string>--host</string><string>127.0.0.1</string>
    <string>--port</string><string>8001</string>
  </array>
  <key>WorkingDirectory</key><string>$ROOT</string>
  <key>EnvironmentVariables</key>
  <dict>
    <key>VBI_OFFLINE_MODE</key><string>true</string>
    <key>VBI_ALLOW_EXTERNAL_NETWORK</key><string>false</string>
    <key>HF_HUB_OFFLINE</key><string>1</string>
    <key>TRANSFORMERS_OFFLINE</key><string>1</string>
    <key>HF_DATASETS_OFFLINE</key><string>1</string>
    <key>ANONYMIZED_TELEMETRY</key><string>False</string>
    <key>CHROMA_TELEMETRY</key><string>False</string>
    <key>OLLAMA_FLASH_ATTENTION</key><string>1</string>
    <key>OLLAMA_KV_CACHE_TYPE</key><string>q8_0</string>
    <key>OLLAMA_KEEP_ALIVE</key><string>30m</string>
  </dict>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>ThrottleInterval</key><integer>10</integer>
  <key>StandardOutPath</key><string>$ROOT/logs/backend-launchd.log</string>
  <key>StandardErrorPath</key><string>$ROOT/logs/backend-launchd.log</string>
</dict>
</plist>
PLIST

# Stop any manually-started backend first so the agent owns port 8001.
if curl -fsS --max-time 3 "http://127.0.0.1:8001/api/ping" >/dev/null 2>&1; then
  echo "Existing backend detected — stopping it so launchd takes over..."
  pkill -f "uvicorn app.server:app" 2>/dev/null || true
  sleep 2
fi

launchctl bootout "$DOMAIN/$LABEL" 2>/dev/null || true
launchctl bootstrap "$DOMAIN" "$PLIST"
launchctl enable "$DOMAIN/$LABEL" 2>/dev/null || true

for i in $(seq 1 60); do
  curl -fsS --max-time 3 "http://127.0.0.1:8001/api/ping" >/dev/null 2>&1 \
    && { echo "Headless backend running at http://127.0.0.1:8001 (launchd: $LABEL)"; exit 0; }
  sleep 1
done
echo "Backend did not come up — check $ROOT/logs/backend-launchd.log" >&2
exit 1
