#!/usr/bin/env bash
# VBI Auto-Repair — diagnoses AND fixes the failure cascade seen in the field:
#   backend down -> model name mismatch -> stale-swap guard -> cold model.
# Idempotent: every step is a no-op when the system is already healthy.
# Safe to run anytime; exits 0 when everything is OK, 1 if something needs a human.
set -uo pipefail
cd "$(dirname "$0")/.."
ROOT="$(pwd)"
VENV="$ROOT/.venv/bin"
DB="$ROOT/database/vbi.db"
PASS=0; FIXED=0; FAIL=0
ok()    { printf '\033[1;32m  ✓\033[0m %s\n' "$*"; PASS=$((PASS+1)); }
fixed() { printf '\033[1;36m  ⚒\033[0m %s\n' "$*"; FIXED=$((FIXED+1)); }
fail()  { printf '\033[1;31m  ✗\033[0m %s\n' "$*"; FAIL=$((FAIL+1)); }

echo "VBI Auto-Repair"
echo "==============="

# --- 1. Ollama runtime ---
if ! curl -fsS --max-time 3 http://127.0.0.1:11434/api/tags >/dev/null 2>&1; then
  if command -v ollama >/dev/null 2>&1; then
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

# --- 3. Backend server ---
if curl -fsS --max-time 3 http://127.0.0.1:8001/api/ping >/dev/null 2>&1; then
  ok "Backend healthy (:8001)"
else
  echo "  … starting backend (gui.py auto-launches uvicorn)"
  (cd "$ROOT" && nohup "$VENV/python" gui.py >/tmp/vbi-gui.log 2>&1 &)
  for i in $(seq 1 20); do
    sleep 2
    curl -fsS --max-time 3 http://127.0.0.1:8001/api/ping >/dev/null 2>&1 && break
  done
  curl -fsS --max-time 3 http://127.0.0.1:8001/api/ping >/dev/null 2>&1 \
    && fixed "Backend started (:8001)" || fail "Backend won't start — see /tmp/vbi-gui.log"
fi

# --- 4. Warm the model (skips instantly if already loaded) ---
if curl -fsS --max-time 3 http://127.0.0.1:8001/api/ping >/dev/null 2>&1; then
  WARM="$(curl -fsS --max-time 10 -X POST http://127.0.0.1:8001/api/models/warmup 2>/dev/null || true)"
  if printf '%s' "$WARM" | grep -q '"status":"warmed"'; then
    fixed "Model warmed: $ACTIVE"
  else
    fail "Warmup failed — check /tmp/vbi-gui.log"
  fi
fi

# --- 5. Quick Access endpoint smoke test ---
code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 120 -X POST \
  http://127.0.0.1:8001/api/v1/quick-access/run \
  -H 'Content-Type: application/json' \
  -d '{"prompt":"Reply with exactly: OK","mode":"chat","options":{"use_memory":false,"use_rag":false,"allow_tools":false,"save_to_notes":false,"save_to_file":false}}' 2>/dev/null || echo 000)
if [ "$code" = "200" ]; then ok "Quick Access inference works"
elif [ "$code" = "000" ]; then fail "Quick Access endpoint unreachable"
else fail "Quick Access endpoint returned HTTP $code"; fi

# --- 6. Resource sanity (informational — guard is RAM-aware now) ---
SWAP_GB=$(sysctl -n vm.swapusage | awk '{print $6}' | tr -d 'M' | awk '{printf "%.1f", $1/1024}')
RAM_PCT=$(memory_pressure 2>/dev/null | grep "free percentage" | awk '{print $5}' | tr -d '%')
echo "  · swap used: ${SWAP_GB} GB | RAM free: ${RAM_PCT}%"

echo "==================="
echo "passed=$PASS fixed=$FIXED failed=$FAIL"
[ "$FAIL" -eq 0 ]
