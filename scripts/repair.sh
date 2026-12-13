#!/usr/bin/env bash
# VBI Auto-Repair — diagnoses AND fixes the full field failure surface:
#   ollama down -> model missing/misnamed -> backend down/orphaned ->
#   cold model (keep_alive) -> missing ppt-mcp -> missing embeddings ->
#   disk pressure -> dead Quick Access endpoint.
# Idempotent: every step is a no-op when the system is already healthy.
# Safe to run anytime; exits 0 when everything is OK, 1 if something needs a human.
set -uo pipefail
cd "$(dirname "$0")/.."
ROOT="$(pwd)"
VENV="$ROOT/.venv/bin"
DB="$ROOT/database/vbi.db"
PLIST="$HOME/Library/LaunchAgents/ai.vbi.backend.plist"
DOMAIN="gui/$(id -u)/ai.vbi.backend"
PASS=0; FIXED=0; FAIL=0
ok()    { printf '\033[1;32m  ✓\033[0m %s\n' "$*"; PASS=$((PASS+1)); }
fixed() { printf '\033[1;36m  ⚒\033[0m %s\n' "$*"; FIXED=$((FIXED+1)); }
fail()  { printf '\033[1;31m  ✗\033[0m %s\n' "$*"; FAIL=$((FAIL+1)); }
note()  { printf '\033[1;33m  ·\033[0m %s\n' "$*"; }

echo "VBI Auto-Repair"
echo "==============="

# --- 1. Ollama runtime ---
if ! curl -fsS --max-time 3 http://127.0.0.1:11434/api/tags >/dev/null 2>&1; then
  if [ -d "/Applications/Ollama.app" ]; then
    echo "  … relaunching Ollama.app"
    open -a Ollama; sleep 5
    curl -fsS --max-time 3 http://127.0.0.1:11434/api/tags >/dev/null 2>&1 \
      && fixed "Ollama server started via app" || fail "Ollama.app won't start server"
  elif command -v ollama >/dev/null 2>&1; then
    echo "  … starting ollama serve"
    (ollama serve >/dev/null 2>&1 &) ; sleep 4
    curl -fsS --max-time 3 http://127.0.0.1:11434/api/tags >/dev/null 2>&1 \
      && fixed "Ollama server started" || fail "Ollama server won't start"
  else
    fail "Ollama not installed — run scripts/install_runtime.sh"
  fi
else
  ok "Ollama server reachable"
fi

# --- 2. Active model exists in Ollama ---
ACTIVE="$(sqlite3 "$DB" "select value from app_settings where key='active_model'" 2>/dev/null | head -1)"
ACTIVE="${ACTIVE:-qwen3:14b}"
if curl -fsS --max-time 3 http://127.0.0.1:11434/api/tags >/dev/null 2>&1; then
  if ollama list 2>/dev/null | awk 'NR>1{print $1}' | grep -qx "$ACTIVE"; then
    ok "Model present: $ACTIVE"
  else
    # find closest installed relative (same family, any tag)
    BASE="${ACTIVE%%:*}"
    CAND="$(ollama list 2>/dev/null | awk 'NR>1{print $1}' | grep "^${BASE}" | head -1)"
    if [ -n "$CAND" ]; then
      ollama cp "$CAND" "$ACTIVE" >/dev/null 2>&1 \
        && fixed "Aliased $CAND -> $ACTIVE" || fail "Could not alias $CAND to $ACTIVE"
    elif ollama list 2>/dev/null | awk 'NR>1{print $1}' | grep -q .; then
      FIRST="$(ollama list 2>/dev/null | awk 'NR>1{print $1}' | head -1)"
      ollama cp "$FIRST" "$ACTIVE" >/dev/null 2>&1 \
        && fixed "Aliased $FIRST -> $ACTIVE (no ${BASE} model installed)" \
        || fail "No model could satisfy $ACTIVE"
    else
      fail "No models installed at all — run scripts/install_model.sh"
    fi
  fi
else
  fail "Cannot check models — Ollama down"
fi

# --- 3. Backend server (launchd-aware: agent owns the port when installed) ---
backend_up() { curl -fsS --max-time 3 http://127.0.0.1:8001/api/ping >/dev/null 2>&1; }

if backend_up; then
  # Orphan check: if the launchd agent is installed but a hand-started
  # uvicorn holds :8001, the agent will crash-loop on bind. Hand the port back.
  if [ -f "$PLIST" ] && launchctl print "$DOMAIN" >/dev/null 2>&1; then
    AGENT_PID="$(launchctl print "$DOMAIN" 2>/dev/null | awk '/pid =/{print $3; exit}')"
    PORT_PID="$(lsof -nP -tiTCP:8001 -sTCP:LISTEN 2>/dev/null | head -1)"
    if [ -n "$AGENT_PID" ] && [ -n "$PORT_PID" ] && [ "$AGENT_PID" != "$PORT_PID" ]; then
      note "Orphaned backend on :8001 (pid $PORT_PID) — launchd owns it now"
      kill "$PORT_PID" 2>/dev/null || true
      sleep 3
    fi
  fi
  backend_up && ok "Backend healthy (:8001)" || note "Backend restarted by launchd — rechecking"
fi

if ! backend_up; then
  if [ -f "$PLIST" ]; then
    echo "  … starting backend via launchd ($DOMAIN)"
    launchctl kickstart "$DOMAIN" 2>/dev/null \
      || launchctl bootstrap "gui/$(id -u)" "$PLIST" 2>/dev/null || true
    for i in $(seq 1 30); do sleep 2; backend_up && break; done
  fi
  if ! backend_up; then
    echo "  … starting backend headless (start_backend.sh)"
    "$ROOT/scripts/start_backend.sh" >/dev/null 2>&1 || true
    for i in $(seq 1 15); do sleep 2; backend_up && break; done
  fi
  backend_up && fixed "Backend started (:8001)" || fail "Backend won't start — see logs/backend-launchd.log"
fi

# --- 4. keep_alive warm-window check (launchd plist) ---
if [ -f "$PLIST" ]; then
  KA="$(plutil -extract EnvironmentVariables.OLLAMA_KEEP_ALIVE raw -o - "$PLIST" 2>/dev/null || echo '')"
  KA_MIN="$(echo "$KA" | sed -n 's/^[^0-9]*\([0-9][0-9]*\).*/\1/p')"
  if [ -n "$KA" ] && [[ "$KA" == *m ]] && [ "${KA_MIN:-99}" -lt 30 ]; then
    note "keep_alive=$KA too short — model kept going cold; raising to 30m"
    /usr/libexec/PlistBuddy -c "Set :EnvironmentVariables:OLLAMA_KEEP_ALIVE 30m" "$PLIST" 2>/dev/null \
      || sed -i '' 's|<key>OLLAMA_KEEP_ALIVE</key><string>[^<]*</string>|<key>OLLAMA_KEEP_ALIVE</key><string>30m</string>|' "$PLIST"
    launchctl bootout "$DOMAIN" 2>/dev/null; sleep 1
    launchctl bootstrap "gui/$(id -u)" "$PLIST" 2>/dev/null || true
    fixed "keep_alive raised to 30m (backend restarting)"
    for i in $(seq 1 30); do sleep 2; backend_up && break; done
  elif [ -n "$KA" ]; then
    ok "keep_alive=$KA (model stays warm)"
  fi
fi

# --- 5. Warm the model (skips instantly if already loaded) ---
if backend_up; then
  WARM="$(curl -fsS --max-time 10 -X POST http://127.0.0.1:8001/api/models/warmup 2>/dev/null || true)"
  if printf '%s' "$WARM" | grep -q '"status":"warmed"'; then
    fixed "Model warmed: $ACTIVE"
  else
    # warmup endpoint may not exist on older builds — fall back to a tiny generate
    if ollama run "$ACTIVE" "hi" --keep-alive 30m >/dev/null 2>&1; then
      fixed "Model warmed via ollama run: $ACTIVE"
    else
      fail "Warmup failed — check logs/backend-launchd.log"
    fi
  fi
fi

# --- 6. PowerPoint MCP bridge ---
if [ -x "$ROOT/.venv_ppt_mcp/bin/ppt-mcp" ]; then
  ok "ppt-mcp bridge installed"
else
  echo "  … installing ppt-mcp bridge"
  "$ROOT/scripts/setup_powerpoint_mcp.sh" >/dev/null 2>&1 \
    && fixed "ppt-mcp bridge installed" || fail "ppt-mcp install failed — run scripts/setup_powerpoint_mcp.sh"
fi
if [ -d "/Applications/Microsoft PowerPoint.app" ] || [ -d "$HOME/Applications/Microsoft PowerPoint.app" ] || [ -d "$HOME/Desktop/Microsoft PowerPoint.app" ]; then
  ok "PowerPoint.app found"
else
  note "PowerPoint.app not installed — .pptx export still works; live editing needs the app (App Store)"
fi

# --- 6b. Base weights for FAST_MODEL (qwen3:14b backs both coach tag and fast path) ---
if command -v ollama >/dev/null 2>&1; then
  if ollama list 2>/dev/null | awk 'NR>1{print $1}' | grep -q "qwen3:14b"; then
    ok "Base model qwen3:14b present"
  else
    echo "  … pulling base model qwen3:14b (~9.3GB)"
    ollama pull qwen3:14b >/dev/null 2>&1 \
      && fixed "Base model installed" \
      || note "qwen3:14b pull failed — run macos/VBIQuickAccess/scripts/install_model.sh"
  fi
fi

# --- 7. Embedding model (RAG retrieval) ---
if [ -d "$ROOT/models/embeddings/bge-small-en-v1.5" ]; then
  ok "Embedding model present"
elif [ -x "$VENV/python" ]; then
  echo "  … downloading embedding model (~100MB, one-time)"
  "$VENV/python" -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('BAAI/bge-small-en-v1.5').save('$ROOT/models/embeddings/bge-small-en-v1.5')" >/dev/null 2>&1 \
    && fixed "Embedding model downloaded" || fail "Embedding download failed — retrieval degraded"
else
  fail "No .venv — run scripts/install.sh"
fi

# --- 8. Environment sanity ---
[ -x "$VENV/python" ] && "$VENV/python" -c "import fastapi, uvicorn" >/dev/null 2>&1 \
  && ok "Backend venv healthy" || fail "Backend venv broken — run scripts/install.sh"
FREE_GB=$(df -g / | awk 'NR==2{print $4}')
[ "${FREE_GB:-99}" -lt 3 ] && fail "Only ${FREE_GB}GB disk free — installs/updates will fail" || ok "Disk space OK (${FREE_GB}GB free)"

# --- 9. Quick Access endpoint smoke test ---
code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 120 -X POST \
  http://127.0.0.1:8001/api/v1/quick-access/run \
  -H 'Content-Type: application/json' \
  -d '{"prompt":"Reply with exactly: OK","mode":"chat","options":{"use_memory":false,"use_rag":false,"allow_tools":false,"save_to_notes":false,"save_to_file":false}}' 2>/dev/null || echo 000)
if [ "$code" = "200" ]; then ok "Quick Access inference works"
elif [ "$code" = "000" ]; then fail "Quick Access endpoint unreachable"
else fail "Quick Access endpoint returned HTTP $code"; fi

# --- 10. Resource sanity (informational — guard is RAM-aware now) ---
SWAP_GB=$(sysctl -n vm.swapusage | awk '{print $6}' | tr -d 'M' | awk '{printf "%.1f", $1/1024}')
RAM_PCT=$(memory_pressure 2>/dev/null | grep "free percentage" | awk '{print $5}' | tr -d '%')
echo "  · swap used: ${SWAP_GB} GB | RAM free: ${RAM_PCT}%"

echo "==================="
echo "passed=$PASS fixed=$FIXED failed=$FAIL"
[ "$FAIL" -eq 0 ]
