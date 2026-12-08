#!/usr/bin/env bash
# Shared helpers for VBI Quick Access installer scripts.
# shellcheck disable=SC2034

QA_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CONFIG_DIR="${HOME}/.config/vbi-quick-access"
CONFIG_FILE="${CONFIG_DIR}/config.json"
BACKEND_FILE="${CONFIG_DIR}/backend.json"
INSTALL_STATE="${CONFIG_DIR}/installation.json"
APP_NAME="VBIQuickAccess"
BUNDLE_ID="com.vbi.quickaccess"
DEFAULT_BACKEND_URL="http://127.0.0.1:8001"
OLLAMA_URL="http://127.0.0.1:11434"

# Model identifiers — must match the working VBI backend configuration.
BASE_MODEL="${VBI_BASE_MODEL:-gemma4:12b}"
VBI_MODEL="${VBI_MODEL:-vbi-coach-gemma:latest}"

info()  { printf '\033[1;34m==>\033[0m %s\n' "$*"; }
ok()    { printf '\033[1;32m  ✓\033[0m %s\n' "$*"; }
warn()  { printf '\033[1;33m  !\033[0m %s\n' "$*"; }
fail()  { printf '\033[1;31m  ✗\033[0m %s\n' "$*" >&2; }
die()   { fail "$*"; exit 1; }

need_cmd() { command -v "$1" >/dev/null 2>&1; }

ensure_config_dir() { mkdir -p "$CONFIG_DIR"; }

read_config() {
  # read_config <key> — prints value or empty
  [ -f "$CONFIG_FILE" ] || return 0
  /usr/bin/python3 -c "import json,sys;print(json.load(open('$CONFIG_FILE')).get('$1',''))" 2>/dev/null || true
}

write_json() { # write_json <file> <python-dict-literal>
  /usr/bin/python3 - "$1" "$2" <<'PY'
import json, sys, os
path, lit = sys.argv[1], sys.argv[2]
data = eval(lit)  # installer-controlled literals only
os.makedirs(os.path.dirname(path), exist_ok=True)
json.dump(data, open(path, "w"), indent=2)
PY
}

backend_url() {
  local u
  u="$(read_config backend_url)"
  echo "${u:-$DEFAULT_BACKEND_URL}"
}

# Locate an existing VBI backend repository (never vendored into this repo).
# Quick Access lives inside the VBI repo at macos/VBIQuickAccess — when it does,
# the repo root is three levels up from this script.
find_vbi_repo() {
  if [ -n "${VBI_REPO:-}" ] && [ -f "${VBI_REPO}/app/server.py" ]; then
    echo "$VBI_REPO"; return 0
  fi
  local ancestor
  ancestor="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." 2>/dev/null && pwd || true)"
  if [ -n "$ancestor" ] && [ -f "$ancestor/app/server.py" ]; then
    echo "$ancestor"; return 0
  fi
  local candidates=(
    "$HOME/Desktop/NECCC/V-Business-Intelligence"
    "$HOME/V-Business-Intelligence"
    "$HOME/repos/V-Business-Intelligence"
    "$HOME/Developer/V-Business-Intelligence"
  )
  local c
  for c in "${candidates[@]}"; do
    [ -f "$c/app/server.py" ] && { echo "$c"; return 0; }
  done
  return 1
}

api_ping() { # api_ping <url> — 0 if /api/ping healthy
  local url="${1%/}"
  curl -fsS --max-time 5 "$url/api/ping" >/dev/null 2>&1
}

ollama_up() { curl -fsS --max-time 3 "$OLLAMA_URL/api/tags" >/dev/null 2>&1; }

ollama_ensure_server() {
  ollama_up && return 0
  info "Starting Ollama server..."
  if need_cmd brew && brew services list 2>/dev/null | grep -q '^ollama'; then
    brew services start ollama >/dev/null 2>&1 || true
  else
    (ollama serve >/tmp/vbi-ollama.log 2>&1 &) 
  fi
  for _ in $(seq 1 20); do ollama_up && return 0; sleep 1; done
  die "Ollama did not become reachable at $OLLAMA_URL"
}
