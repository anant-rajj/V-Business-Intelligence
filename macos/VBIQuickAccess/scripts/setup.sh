#!/usr/bin/env bash
# Full first-time setup: environment → runtime → model → backend → app → verify.
set -euo pipefail
QA_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$QA_DIR"
source scripts/common.sh

echo "=============================================="
echo " VBI Quick Access — First-time Setup"
echo "=============================================="

step() { printf '\n\033[1m[%s]\033[0m %s\n' "$1" "$2"; }

step A "Environment check"
./scripts/doctor.sh || warn "Doctor reported issues — continuing where possible."

step B "Inference runtime (Ollama)"
./scripts/install_runtime.sh

step C "Model weights"
./scripts/install_model.sh

step D "VBI backend"
./scripts/install_backend.sh || true   # may print manual steps
./scripts/start_backend.sh || warn "Backend not started — Quick Access will report unreachable until it is."

step E "Configuration"
ensure_config_dir
write_json "$CONFIG_FILE" "{'backend_url': '$(backend_url)', 'default_mode': 'chat', 'output_dir': '$(echo "$HOME" | sed "s/'/\\\\'/g")/Documents/VBI/QuickAccess', 'notes_folder': 'VBI'}"
write_json "$BACKEND_FILE" "{'url': '$(backend_url)', 'health': '$(backend_url)/api/ping', 'inference': '$(backend_url)/api/v1/quick-access/run'}"
write_json "$INSTALL_STATE" "{'installed_at': '$(date -u +%Y-%m-%dT%H:%M:%SZ)', 'base_model': '$BASE_MODEL', 'vbi_model': '$VBI_MODEL', 'ollama_url': '$OLLAMA_URL'}"
ok "Config written to $CONFIG_DIR"
# Point the app at the backend URL via its UserDefaults key.
defaults write "$BUNDLE_ID" vbi.backendURL "$(backend_url)" 2>/dev/null || true
# Repo path lets the app find repair.sh / setup_powerpoint_mcp.sh for fixes.
VBI_REPO_PATH="$(find_vbi_repo || true)"
[ -n "$VBI_REPO_PATH" ] && defaults write "$BUNDLE_ID" vbi.repoPath "$VBI_REPO_PATH" 2>/dev/null || true

step "E2" "PowerPoint MCP bridge"
if [ -n "$VBI_REPO_PATH" ] && [ -f "$VBI_REPO_PATH/scripts/setup_powerpoint_mcp.sh" ]; then
  "$VBI_REPO_PATH/scripts/setup_powerpoint_mcp.sh" \
    || warn "ppt-mcp install unverified — live PowerPoint editing needs PowerPoint.app + one-time macOS permissions."
else
  warn "VBI repo not found yet — ppt-mcp bridge skipped (re-run install_backend.sh first)."
fi

step F "Build Quick Access app"
if need_cmd swift; then
  swift build -c release 2>/dev/null || swift build
  APP_DIR="$QA_DIR/VBIQuickAccess.app"
  mkdir -p "$APP_DIR/Contents/MacOS"
  cp .build/debug/VBIQuickAccess "$APP_DIR/Contents/MacOS/" 2>/dev/null \
    || cp .build/release/VBIQuickAccess "$APP_DIR/Contents/MacOS/"
  cat > "$APP_DIR/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleExecutable</key><string>VBIQuickAccess</string>
<key>CFBundleIdentifier</key><string>$BUNDLE_ID</string>
<key>CFBundleName</key><string>VBI Quick Access</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>LSUIElement</key><true/>
<key>LSMinimumSystemVersion</key><string>13.0</string>
</dict></plist>
PLIST
  ok "App bundle ready: $APP_DIR"
else
  die "Swift toolchain missing — install Xcode CLT: xcode-select --install"
fi

step G "Verification"
./scripts/verify_installation.sh

echo
echo "=============================================="
echo " Setup complete. Press ⌘⇧K to use Quick Access."
echo "=============================================="
