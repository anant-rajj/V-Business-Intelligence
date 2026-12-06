#!/usr/bin/env bash
# VBI platform doctor — read-only diagnostics across all components.
set -uo pipefail
cd "$(dirname "$0")/.."
ROOT="$(pwd)"
QA_DIR="$ROOT/macos/VBIQuickAccess"
PASS=0; WARN=0; FAIL=0
ok()   { printf '\033[1;32m  ✓\033[0m %s\n' "$*"; PASS=$((PASS+1)); }
warn() { printf '\033[1;33m  !\033[0m %s\n' "$*"; WARN=$((WARN+1)); }
fail() { printf '\033[1;31m  ✗\033[0m %s\n' "$*"; FAIL=$((FAIL+1)); }
chk()  { if [ "$2" -eq 0 ]; then ok "$1"; else fail "$1"; fi; }

echo "VBI Platform — Doctor"
echo "====================="

# Hardware / OS
[ "$(uname -m)" = "arm64" ]; chk "Apple Silicon" $?
/usr/bin/python3 -c "import platform;exit(0 if tuple(map(int,platform.mac_ver()[0].split('.')[:2]))>=(13,0) else 1)" 2>/dev/null
chk "macOS >= 13" $?
[ "$(( $(sysctl -n hw.memsize) / 1073741824 ))" -ge 16 ]; chk "RAM >= 16 GB" $? || true
[ "$(df -g "$HOME" | awk 'NR==2{print $4}')" -ge 20 ]; chk "Disk >= 20 GB free" $?

# Toolchain
for c in python3 git curl; do command -v "$c" >/dev/null 2>&1 && ok "$c" || fail "$c missing"; done
[ -x .venv/bin/python ]; chk "Backend .venv" $?
[ -x .venv/bin/uvicorn ]; chk "uvicorn installed" $?
.venv/bin/python -c "import fastapi" 2>/dev/null; chk "fastapi importable" $?
command -v swiftc >/dev/null 2>&1 && ok "Swift toolchain" || warn "Swift toolchain (companion build)"

# Inference runtime + generative model
command -v ollama >/dev/null 2>&1 && ok "Ollama CLI" || fail "Ollama CLI missing"
if curl -fsS --max-time 3 http://127.0.0.1:11434/api/tags >/dev/null 2>&1; then
  ok "Ollama server (:11434)"
  MODELS="$(ollama list 2>/dev/null || true)"
  grep -q "gemma4:12b" <<<"$MODELS"; chk "Base model gemma4:12b" $?
  grep -q "vbi-coach-gemma" <<<"$MODELS"; chk "Model vbi-coach-gemma:latest" $?
else
  fail "Ollama server not reachable"
fi

# Embedding model
[ -d models/embeddings/bge-small-en-v1.5 ]; chk "Embedding model (RAG)" $?

# Backend
if curl -fsS --max-time 5 http://127.0.0.1:8001/api/ping >/dev/null 2>&1; then
  ok "Backend healthy (:8001/api/ping)"
else
  warn "Backend not running — ./scripts/launch.sh"
fi
code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 5 -X POST http://127.0.0.1:8001/api/v1/quick-access/run -H 'Content-Type: application/json' -d '{"prompt":"ping","mode":"chat"}' 2>/dev/null || echo 000)
[ "$code" != "000" ] && [ "$code" != "404" ]; chk "Quick Access API endpoint" $?

# PowerPoint MCP
[ -x .venv_ppt_mcp/bin/ppt-mcp ]; chk "ppt-mcp (.venv_ppt_mcp)" $? || warn "ppt-mcp missing — live PowerPoint editing unavailable"
[ -d "/Applications/Microsoft PowerPoint.app" ] && ok "Microsoft PowerPoint.app installed" || warn "PowerPoint.app not found — ppt-mcp live route unavailable"

# Companion
[ -d "$QA_DIR/VBIQuickAccess.app" ]; chk "VBIQuickAccess.app bundle" $?
pgrep -f "VBIQuickAccess.app/Contents/MacOS" >/dev/null 2>&1 && ok "Companion running" || warn "Companion not running"
defaults read com.vbi.quickaccess vbi.backendURL >/dev/null 2>&1 && ok "backendURL configured" || warn "backendURL not set (defaults to :8001)"

echo "====================="
echo "Passed: $PASS   Warnings: $WARN   Failed: $FAIL"
[ "$FAIL" -eq 0 ]
