#!/usr/bin/env bash
# Verify every component required for local inference end-to-end.
set -uo pipefail
source "$(dirname "$0")/common.sh"

PASS=0; FAIL=0
check() { if [ "$2" -eq 0 ]; then ok "$1"; PASS=$((PASS+1)); else fail "$1"; FAIL=$((FAIL+1)); fi; }

echo "VBI Quick Access — Installation Verification"
echo "=========================================="

# 1 macOS environment
sw_vers >/dev/null 2>&1; check "macOS environment detected" $?
[ "$(uname -m)" = "arm64" ]; check "Apple Silicon architecture" $?

# 2 Hardware
[ "$(( $(sysctl -n hw.memsize) / 1073741824 ))" -ge 16 ]; check "RAM >= 16 GB" $?
[ "$(df -g "$HOME" | awk 'NR==2{print $4}')" -ge 20 ]; check "Disk >= 20 GB free" $?

# 3 Inference runtime
need_cmd ollama; check "Ollama runtime available" $?
ollama_up; check "Ollama server reachable" $?

# 4 Model
if ollama_up; then
  MODELS="$(ollama list 2>/dev/null || true)"
  grep -q "$VBI_MODEL" <<<"$MODELS"; check "Model '$VBI_MODEL' downloaded" $?
fi

# 5 Backend running
URL="$(backend_url)"
api_ping "$URL"; check "VBI backend running ($URL)" $?

# 6 API reachable
curl -fsS --max-time 5 "$URL/api/ping" 2>/dev/null | grep -q .; check "VBI API reachable" $?

# 7 Inference router / quick-access endpoint shape
code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 5 -X POST "$URL/api/v1/quick-access/run" -H 'Content-Type: application/json' -d '{"prompt":"ping","mode":"chat"}' 2>/dev/null || echo 000)
[ "$code" != "000" ] && [ "$code" != "404" ]; check "Quick Access API endpoint present (HTTP $code)" $?

# 8 Markdown output dir writable
OUT="$(read_config output_dir)"; OUT="${OUT:-$HOME/Documents/VBI/QuickAccess}"
mkdir -p "$OUT" 2>/dev/null && touch "$OUT/.wtest" 2>/dev/null && rm -f "$OUT/.wtest"
check "Markdown output directory writable ($OUT)" $?

# 9 Apple Notes availability
osascript -e 'tell application "System Events" to (name of processes) contains "Notes"' >/dev/null 2>&1 \
  || pgrep -x Notes >/dev/null 2>&1 || osascript -e 'tell application "Notes" to count accounts' >/dev/null 2>&1
check "Apple Notes integration available" $?

# 10 Companion app
[ -d "$QA_ROOT/VBIQuickAccess.app" ]; check "Quick Access .app bundle built" $?
pgrep -f "VBIQuickAccess.app/Contents/MacOS" >/dev/null 2>&1; check "Hidden input companion running" $?

echo "=========================================="
echo "Passed: $PASS   Failed: $FAIL"
[ "$FAIL" -eq 0 ] && echo "INSTALLATION VERIFIED — local inference ready." || echo "NOT READY — fix failures above."
exit $([ "$FAIL" -eq 0 ] && echo 0 || echo 1)
