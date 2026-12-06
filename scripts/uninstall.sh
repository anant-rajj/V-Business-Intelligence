#!/usr/bin/env bash
# VBI — Uninstall / data removal.
#
# Three separated operations. User data (RAG database, models dir, outputs,
# uploads, Apple Notes, research docs) is NEVER removed by the default paths.
#
#   ./scripts/uninstall.sh --companion   remove ONLY the Quick Access app
#   ./scripts/uninstall.sh --app         remove VBI backend + companion install
#                                        (venvs, app bundle, agents, configs)
#                                        — preserves all data & weights
#   ./scripts/uninstall.sh --purge       everything in --app PLUS per-item
#                                        opt-in removal of model weights,
#                                        embeddings, databases, outputs
#
#   ./scripts/uninstall.sh               interactive menu
#
# The cloned source tree itself is never deleted — remove it manually if you
# want the code gone too (see docs at the end).
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
QA_UNINSTALL="$ROOT/macos/VBIQuickAccess/scripts/uninstall.sh"
BUNDLE_ID="com.vbi.quickaccess"
BACKEND_PORT=8001

info() { printf '\033[1;34m==>\033[0m %s\n' "$*"; }
ok()   { printf '\033[1;32m  ✓\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m  !\033[0m %s\n' "$*"; }
fail() { printf '\033[1;31m  ✗\033[0m %s\n' "$*" >&2; }
die()  { fail "$*"; exit 1; }

confirm() { # confirm <prompt> — requires typing "yes"
  local ans
  printf '\033[1m%s [type "yes" to continue]: \033[0m' "$1"
  read -r ans
  [ "$ans" = "yes" ]
}

show_paths() { # show_paths <label> <path>...
  printf '\033[1m%s\033[0m\n' "$1"
  shift
  local p
  for p in "$@"; do
    if [ -e "$p" ]; then
      local sz=""
      [ -d "$p" ] && sz=" ($(du -sh "$p" 2>/dev/null | cut -f1))"
      printf '    %s%s\n' "$p" "$sz"
    else
      printf '    %s  (not present)\n' "$p"
    fi
  done
}

# Safe delete: path must be non-empty, absolute, and under an allowed root.
safe_rm() { # safe_rm <allowed-root-prefix> <path>
  local root="$1" path="$2"
  [ -n "$path" ] && [ -d "$path" ] || return 0
  case "$path" in
    "$root"/*|"$root") rm -rf -- "$path" && ok "Removed: $path" ;;
    *) warn "Refusing to delete unexpected path: $path" ;;
  esac
}

stop_services() {
  info "Stopping services"
  pkill -f "uvicorn app.server:app" 2>/dev/null && ok "Backend stopped" || warn "Backend not running"
  pkill -f "VBIQuickAccess.app/Contents/MacOS" 2>/dev/null && ok "Companion stopped" || true
  "$ROOT/scripts/stop.sh" >/dev/null 2>&1 || true
}

remove_companion_install() {
  info "Removing Quick Access companion"
  pkill -f "VBIQuickAccess.app/Contents/MacOS" 2>/dev/null || true
  launchctl bootout "gui/$(id -u)/$BUNDLE_ID" 2>/dev/null || true
  rm -f "$HOME/Library/LaunchAgents/com.vbi.quickaccess.plist"
  defaults delete "$BUNDLE_ID" >/dev/null 2>&1 || true
  safe_rm "$ROOT" "$ROOT/macos/VBIQuickAccess/VBIQuickAccess.app"
  safe_rm "$HOME/.config" "$HOME/.config/vbi-quick-access"
  # Companion build artifacts only — never the Swift source.
  safe_rm "$ROOT/macos/VBIQuickAccess" "$ROOT/macos/VBIQuickAccess/.build"
  warn "Swift source kept: $ROOT/macos/VBIQuickAccess/Sources"
}

# ── Mode 1: companion only ────────────────────────────────────────────────
mode_companion() {
  [ -x "$QA_UNINSTALL" ] || die "Companion uninstaller not found: $QA_UNINSTALL"
  info "Mode 1 — Quick Access only (backend, weights, data untouched)"
  "$QA_UNINSTALL"
}

# ── Mode 2: VBI app + backend, preserve ALL user data ─────────────────────
mode_app() {
  info "Mode 2 — VBI application and backend (user data preserved)"
  echo
  show_paths "Will be REMOVED:" \
    "$ROOT/.venv" "$ROOT/.venv_ppt_mcp" "$ROOT/macos/VBIQuickAccess/VBIQuickAccess.app" \
    "$HOME/.config/vbi-quick-access" "$HOME/Library/LaunchAgents/com.vbi.quickaccess.plist" \
    "$HOME/Library/Caches/com.vbi.quickaccess"
  echo
  show_paths "Will be PRESERVED (models, RAG DB, outputs, Notes):" \
    "$ROOT/database" "$ROOT/models" "$ROOT/outputs" "$ROOT/uploads" \
    "$ROOT/knowledge_library" "$HOME/Documents/VBI" "$HOME/.ollama"
  echo
  warn "Apple Notes, ~/Documents and ~/.ollama are never touched."
  echo
  confirm "Remove VBI application and backend components?" || { warn "Aborted."; exit 0; }
  stop_services
  remove_companion_install
  safe_rm "$ROOT" "$ROOT/.venv"
  safe_rm "$ROOT" "$ROOT/.venv_ppt_mcp"
  ok "Done. Source tree, database/, models/, outputs/ and model weights preserved."
  echo "    Re-run ./scripts/install.sh to reinstall."
}

# ── Mode 3: purge — everything, per-item opt-in for weights/data ──────────
mode_purge() {
  info "Mode 3 — Complete cleanup (destructive, per-item confirmation)"
  echo
  show_paths "Always removed (installed components):" \
    "$ROOT/.venv" "$ROOT/.venv_ppt_mcp" "$ROOT/macos/VBIQuickAccess/VBIQuickAccess.app" \
    "$HOME/.config/vbi-quick-access" "$HOME/Library/LaunchAgents/com.vbi.quickaccess.plist"
  show_paths "Offered individually next:" \
    "$ROOT/database" "$ROOT/models" "$ROOT/outputs" "$ROOT/uploads" \
    "$ROOT/logs" "$HOME/Documents/VBI" "$HOME/.ollama/models"
  echo
  warn "Apple Notes are NEVER deleted by this script."
  echo
  confirm "Proceed with complete cleanup?" || { warn "Aborted."; exit 0; }
  stop_services
  remove_companion_install
  safe_rm "$ROOT" "$ROOT/.venv"
  safe_rm "$ROOT" "$ROOT/.venv_ppt_mcp"

  # Each data item requires its own typed confirmation.
  purge_item() { # purge_item <label> <path> [ollama-model ...]
    local label="$1" path="$2"; shift 2
    [ -e "$path" ] || return 0
    echo
    show_paths "Optional — $label:" "$path"
    if confirm "Also delete $label?"; then
      safe_rm "$HOME" "$path"
      for m in "$@"; do
        command -v ollama >/dev/null 2>&1 && ollama rm "$m" >/dev/null 2>&1 \
          && ok "Model removed: $m" || true
      done
    else
      warn "Kept: $label"
    fi
  }

  purge_item "RAG database + conversation history" "$ROOT/database"
  purge_item "Embedding models (bge-small-en-v1.5, ~100 MB)" "$ROOT/models/embeddings"
  purge_item "Generated outputs (presentations, QA renders)" "$ROOT/outputs"
  purge_item "Uploaded documents" "$ROOT/uploads"
  purge_item "Log files" "$ROOT/logs"
  purge_item "Quick Access output folder (markdown/HTML/notes copies)" "$HOME/Documents/VBI"

  # Ollama weights: removed per-model via `ollama rm` — never rm -rf ~/.ollama,
  # which could contain unrelated models or a shared runtime.
  echo
  printf 'Optional — Ollama VBI model weights (~8 GB): %s, %s\n' \
    "vbi-coach-gemma:latest" "gemma4:12b"
  if command -v ollama >/dev/null 2>&1 \
     && confirm "Delete VBI Ollama models? (other Ollama models are kept)"; then
    ollama rm "vbi-coach-gemma:latest" >/dev/null 2>&1 \
      && ok "Removed: vbi-coach-gemma:latest"
    ollama rm "gemma4:12b" >/dev/null 2>&1 \
      && ok "Removed: gemma4:12b"
    warn "Ollama runtime itself kept — remove via: brew uninstall ollama"
  else
    warn "Kept: Ollama model weights"
  fi

  ok "Cleanup finished."
  echo
  echo "Remaining (intentionally kept):"
  echo "  • Ollama app/runtime itself — remove via: brew uninstall ollama"
  echo "  • Source checkout — delete manually if unwanted:"
  echo "      rm -rf \"$ROOT\"   # only if you no longer need the code"
  echo "  • Apple Notes — managed in the Notes app, never touched here."
}

main() {
  case "${1:-}" in
    --companion|-c)   mode_companion ;;
    --app|-a)         mode_app ;;
    --purge|-p)       mode_purge ;;
    -h|--help)
      sed -n '2,20p' "$0"; exit 0 ;;
    "")
      echo "VBI Uninstall — choose an operation:"
      echo "  1) Quick Access companion only"
      echo "  2) VBI application + backend (preserves all data & weights)"
      echo "  3) Complete cleanup (per-item confirmation for weights/data)"
      printf "Choice [1-3]: "
      read -r c
      case "$c" in
        1) mode_companion ;;
        2) mode_app ;;
        3) mode_purge ;;
        *) die "Invalid choice." ;;
      esac ;;
    *) die "Unknown option: $1 (try --help)" ;;
  esac
}

main "$@"
