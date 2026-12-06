#!/usr/bin/env bash
# Read-only environment diagnostics. Safe to run anytime.
set -uo pipefail
source "$(dirname "$0")/common.sh"

echo "VBI Quick Access — Doctor"
echo "========================="
PASS=0; WARN=0; FAIL=0
check() { # check <label> <0|1> [warn-only]
  if [ "$2" -eq 0 ]; then ok "$1"; PASS=$((PASS+1));
  elif [ "${3:-}" = "warn" ]; then warn "$1"; WARN=$((WARN+1));
  else fail "$1"; FAIL=$((FAIL+1)); fi
}

# --- Hardware / OS ---
macos_v="$(sw_vers -productVersion 2>/dev/null || echo 0)"
arch="$(uname -m)"
[ "$arch" = "arm64" ]; check "Apple Silicon ($arch)" $?
/usr/bin/python3 -c "import platform;exit(0 if tuple(map(int,platform.mac_ver()[0].split('.')[:2]))>=(13,0) else 1)" 2>/dev/null
check "macOS >= 13 (have $macos_v)" $?
ram_gb=$(( $(sysctl -n hw.memsize 2>/dev/null || echo 0) / 1073741824 ))
[ "$ram_gb" -ge 16 ]; check "RAM >= 16 GB (have ${ram_gb} GB)" $? warn
free_gb=$(( $(df -g "$HOME" | awk 'NR==2{print $4}') ))
[ "$free_gb" -ge 20 ]; check "Free disk >= 20 GB (have ${free_gb} GB)" $? warn

# --- Toolchain ---
need_cmd swift; check "Swift toolchain (Xcode CLT)" $?
need_cmd swiftc; check "swiftc compiler" $?
need_cmd git; check "git" $?
need_cmd curl; check "curl" $?

# --- Python (backend only) ---
if need_cmd python3; then
  py_v="$(python3 -c 'import sys;print(f"{sys.version_info.major}.{sys.version_info.minor}")')"
  [ "$(printf '%s\n3.11\n' "$py_v" | sort -V | head -1)" = "3.11" ] || true
  check "python3 $py_v (backend needs 3.11+)" $?
else
  check "python3 (required by VBI backend)" 1
fi

# --- Inference runtime ---
if need_cmd ollama; then
  check "Ollama CLI installed ($(ollama --version 2>/dev/null | head -1))" 0
  ollama_up; check "Ollama server reachable at $OLLAMA_URL" $?
  if ollama_up; then
    MODELS="$(ollama list 2>/dev/null || true)"
    grep -q "$BASE_MODEL" <<<"$MODELS"; check "Base model '$BASE_MODEL' pulled" $?
    grep -q "$VBI_MODEL" <<<"$MODELS"; check "VBI model '$VBI_MODEL' created" $?
  fi
else
  check "Ollama CLI installed" 1
fi

# --- VBI backend ---
if VBI_REPO="$(find_vbi_repo)"; then
  ok "VBI backend repo found: $VBI_REPO"
  URL="$(backend_url)"
  api_ping "$URL"; check "Backend healthy at $URL/api/ping" $?
else
  warn "VBI backend repo not found — set VBI_REPO or clone it (see docs/INSTALLATION.md)"
fi

# --- Quick Access app ---
if [ -d "$QA_ROOT/VBIQuickAccess.app" ]; then
  ok "VBIQuickAccess.app bundle present"
else
  warn "App bundle not built yet — run scripts/setup.sh"
fi
pgrep -f "VBIQuickAccess.app/Contents/MacOS" >/dev/null 2>&1
check "Quick Access companion running" $? warn

echo "========================="
echo "Passed: $PASS   Warnings: $WARN   Failed: $FAIL"
[ "$FAIL" -eq 0 ]
