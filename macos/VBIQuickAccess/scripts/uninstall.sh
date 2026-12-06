#!/usr/bin/env bash
# Remove Quick Access only. Never touches model weights, the shared Ollama
# runtime, user documents, Apple Notes, or the parent VBI installation.
# Pass --purge-models to ALSO remove VBI model weights (explicit opt-in).
set -uo pipefail
source "$(dirname "$0")/common.sh"

PURGE=0
[ "${1:-}" = "--purge-models" ] && PURGE=1

echo "VBI Quick Access — Uninstall"
echo "============================="

# 1) Stop + unregister the companion.
pkill -f "VBIQuickAccess.app/Contents/MacOS" 2>/dev/null && ok "Companion stopped" || warn "Companion not running"
UID_NUM="$(id -u)"
launchctl bootout "gui/$UID_NUM/$BUNDLE_ID" 2>/dev/null && ok "LaunchAgent removed" || true
rm -f "$HOME/Library/LaunchAgents/com.vbi.quickaccess.plist"
defaults delete "$BUNDLE_ID" 2>/dev/null || true

# 2) Remove the app bundle.
rm -rf "$QA_ROOT/VBIQuickAccess.app" && ok "App bundle removed" || warn "App bundle not found"

# 3) Local config.
rm -rf "$CONFIG_DIR" && ok "Config removed: $CONFIG_DIR"

# 4) Optional: model weights (shared with VBI backend — explicit confirmation).
if [ "$PURGE" -eq 1 ]; then
  echo
  read -r -p "Also delete Ollama model '$VBI_MODEL' and base '$BASE_MODEL'? This frees ~8 GB but the VBI backend will need them re-downloaded. [y/N] " ans
  if [ "$ans" = "y" ] || [ "$ans" = "Y" ]; then
    ollama rm "$VBI_MODEL" 2>/dev/null || true
    ollama rm "$BASE_MODEL" 2>/dev/null || true
    ok "Model weights removed."
  else
    warn "Model weights kept."
  fi
else
  warn "Model weights and Ollama runtime kept (shared with VBI backend)."
  echo "    To remove them too, re-run: ./scripts/uninstall.sh --purge-models"
fi

ok "Uninstall complete. Backend, documents and Notes untouched."
