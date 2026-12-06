#!/usr/bin/env bash
# Remove Quick Access only. Never touches model weights, the shared Ollama
# runtime, user documents, Apple Notes, or the parent VBI installation.
# Pass --purge-models to ALSO remove VBI model weights (explicit opt-in).
# Pass --yes to skip the confirmation prompt (scripting).
set -uo pipefail
source "$(dirname "$0")/common.sh"

PURGE=0
ASSUME_YES=0
for arg in "$@"; do
  case "$arg" in
    --purge-models) PURGE=1 ;;
    --yes|-y)       ASSUME_YES=1 ;;
  esac
done

echo "VBI Quick Access — Uninstall"
echo "============================="
echo
echo "Will be REMOVED:"
for p in \
  "$HOME/Library/LaunchAgents/com.vbi.quickaccess.plist" \
  "$QA_ROOT/VBIQuickAccess.app" \
  "$CONFIG_DIR" \
  "$QA_ROOT/.build"; do
  if [ -e "$p" ]; then
    sz=""; [ -d "$p" ] && sz=" ($(du -sh "$p" 2>/dev/null | cut -f1))"
    printf '    %s%s\n' "$p" "$sz"
  else
    printf '    %s  (not present)\n' "$p"
  fi
done
echo
echo "Will be PRESERVED: backend, Ollama runtime + model weights,"
echo "Apple Notes, ~/Documents/VBI outputs, all VBI source code."
echo

if [ "$ASSUME_YES" -ne 1 ]; then
  printf 'Type "yes" to remove Quick Access: '
  read -r ans
  [ "$ans" = "yes" ] || { warn "Aborted — nothing removed."; exit 0; }
fi

# 1) Stop + unregister the companion.
pkill -f "VBIQuickAccess.app/Contents/MacOS" 2>/dev/null && ok "Companion stopped" || warn "Companion not running"
UID_NUM="$(id -u)"
launchctl bootout "gui/$UID_NUM/$BUNDLE_ID" 2>/dev/null && ok "LaunchAgent removed" || true
rm -f "$HOME/Library/LaunchAgents/com.vbi.quickaccess.plist"
defaults delete "$BUNDLE_ID" 2>/dev/null || true

# 2) Remove the app bundle.
[ -d "$QA_ROOT/VBIQuickAccess.app" ] && rm -rf "$QA_ROOT/VBIQuickAccess.app" \
  && ok "App bundle removed" || warn "App bundle not found"

# 3) Local config.
[ -d "$CONFIG_DIR" ] && rm -rf "$CONFIG_DIR" \
  && ok "Config removed: $CONFIG_DIR"

# 3b) Build artifacts only — Swift source is kept.
[ -d "$QA_ROOT/.build" ] && rm -rf "$QA_ROOT/.build" \
  && ok "Build cache removed"

# 4) Optional: model weights (shared with VBI backend — explicit confirmation).
if [ "$PURGE" -eq 1 ]; then
  echo
  printf 'Also delete Ollama models %s and %s? Frees ~8 GB; backend needs re-download. [y/N] ' "$VBI_MODEL" "$BASE_MODEL"
  read -r ans
  if [ "$ans" = "y" ] || [ "$ans" = "Y" ]; then
    ollama rm "$VBI_MODEL" 2>/dev/null || true
    ollama rm "$BASE_MODEL" 2>/dev/null || true
    ok "Model weights removed."
  else
    warn "Model weights kept."
  fi
else
  warn "Model weights and Ollama runtime kept (shared with VBI backend)."
  echo "    To remove them too: ./scripts/uninstall.sh --purge-models"
fi

ok "Uninstall complete. Backend, documents and Notes untouched."
