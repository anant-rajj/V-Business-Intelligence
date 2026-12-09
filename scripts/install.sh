#!/usr/bin/env bash
# VBI — unified platform installer.
#
#   ./scripts/install.sh                 # everything (default)
#   ./scripts/install.sh --backend-only  # backend + models, no macOS companion
#   ./scripts/install.sh --no-companion  # alias of --backend-only
#   ./scripts/install.sh --skip-models   # deps + embeddings only (no ~8GB weights)
#
# Idempotent: every step detects existing installs and reuses them.
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$(pwd)"
QA_DIR="$ROOT/macos/VBIQuickAccess"

BACKEND_ONLY=0; SKIP_MODELS=0
for arg in "$@"; do
  case "$arg" in
    --backend-only|--no-companion) BACKEND_ONLY=1 ;;
    --skip-models) SKIP_MODELS=1 ;;
    -h|--help) sed -n '2,9p' "$0"; exit 0 ;;
    *) echo "Unknown flag: $arg" >&2; exit 2 ;;
  esac
done

info()  { printf '\033[1;34m==>\033[0m %s\n' "$*"; }
ok()    { printf '\033[1;32m  ✓\033[0m %s\n' "$*"; }
warn()  { printf '\033[1;33m  !\033[0m %s\n' "$*"; }
die()   { printf '\033[1;31m  ✗\033[0m %s\n' "$*" >&2; exit 1; }
need()  { command -v "$1" >/dev/null 2>&1; }

echo "=============================================="
echo " V Business Intelligence — Unified Install"
echo "=============================================="

# ---------- A. Environment ----------
info "A. Environment check"
[ "$(uname -s)" = "Darwin" ] || die "VBI targets macOS (Apple Silicon)."
[ "$(uname -m)" = "arm64" ] || warn "Not Apple Silicon — MLX/Ollama GPU path may not work."
MACOS_V="$(sw_vers -productVersion)"
/usr/bin/python3 -c "import platform;exit(0 if tuple(map(int,'$MACOS_V'.split('.')[:2]))>=(13,0) else 1)" \
  || die "macOS >= 13 required (have $MACOS_V)."
RAM_GB=$(( $(sysctl -n hw.memsize) / 1073741824 ))
FREE_GB=$(( $(df -g "$HOME" | awk 'NR==2{print $4}') ))
ok "macOS $MACOS_V · ${RAM_GB} GB RAM · ${FREE_GB} GB free"
[ "$RAM_GB" -ge 16 ] || warn "16 GB RAM recommended (have ${RAM_GB} GB) — generation will be slow."
[ "$FREE_GB" -ge 20 ] || warn "20 GB free disk recommended for model weights (have ${FREE_GB} GB)."

# ---------- B. Backend venv + Python deps ----------
info "B. Backend Python environment"
if [ ! -x .venv/bin/python ]; then
  if need uv; then
    uv venv --python 3.11 .venv
    uv pip install --python .venv/bin/python -r requirements.txt
  else
    need brew && brew install uv || die "Install uv: brew install uv"
    uv venv --python 3.11 .venv
    uv pip install --python .venv/bin/python -r requirements.txt
  fi
else
  ok ".venv exists — reusing (deps already pinned)"
fi
.venv/bin/python -c "import fastapi, uvicorn" && ok "Backend deps importable"

# ---------- C. Embedding model (RAG) ----------
info "C. Embedding model (BAAI/bge-small-en-v1.5)"
if [ -d "models/embeddings/bge-small-en-v1.5" ]; then
  ok "Embedding model present — skipping download."
else
  .venv/bin/python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('BAAI/bge-small-en-v1.5').save('models/embeddings/bge-small-en-v1.5')" \
    && ok "Embedding model downloaded (~100 MB)." \
    || warn "Embedding download failed — backend runs, retrieval quality degrades."
fi

# ---------- D. Inference runtime + generative model ----------
if [ "$SKIP_MODELS" -eq 1 ]; then
  warn "D. Skipped (--skip-models) — Ollama/model NOT installed."
else
  info "D. Inference runtime (Ollama) + generative model"
  "$QA_DIR/scripts/install_runtime.sh"
  "$QA_DIR/scripts/install_model.sh"
fi

# ---------- E. PowerPoint MCP ----------
info "E. PowerPoint MCP integration"
if [ -x .venv_ppt_mcp/bin/ppt-mcp ]; then
  ok "ppt-mcp present (.venv_ppt_mcp)"
elif "$ROOT/scripts/setup_powerpoint_mcp.sh"; then
  ok "ppt-mcp installed"
else
  warn "ppt-mcp install unverified — see docs/BACKEND_INTEGRATION.md;"
  warn "live PowerPoint editing needs PowerPoint.app + one-time macOS permissions."
fi

# ---------- F. Quick Access companion ----------
if [ "$BACKEND_ONLY" -eq 1 ]; then
  warn "F. Skipped (--backend-only) — Quick Access companion not installed."
elif ! need swiftc; then
  warn "F. Skipped — no Swift toolchain (xcode-select --install) for companion build."
else
  info "F. Quick Access companion (macos/VBIQuickAccess)"
  (cd "$QA_DIR" && ./scripts/setup.sh) || warn "Companion setup reported issues — run $QA_DIR/scripts/doctor.sh"
fi

# ---------- G. Final verification ----------
info "G. Verification"
FAIL=0
curl -fsS --max-time 5 http://127.0.0.1:8001/api/ping >/dev/null 2>&1 \
  && ok "Backend API reachable (attempting start if needed)" \
  || { "$ROOT/scripts/start_backend.sh" >/dev/null 2>&1 && ok "Backend started" || { warn "Backend not running — start with ./scripts/launch.sh"; FAIL=1; }; }
curl -fsS --max-time 5 http://127.0.0.1:11434/api/tags >/dev/null 2>&1 \
  && ok "Ollama reachable" || warn "Ollama not reachable"
[ "$SKIP_MODELS" -eq 0 ] && ollama list 2>/dev/null | grep -q "vbi-coach-gemma" \
  && ok "Model 'vbi-coach-gemma:latest' present" || true

# Fast slide-maker model for the 14B+3B presentation split (idempotent).
if [ "$SKIP_MODELS" -eq 0 ] && command -v ollama >/dev/null 2>&1; then
  if ollama list 2>/dev/null | grep -q "qwen2.5:3b-instruct"; then
    ok "Slide-maker model 'qwen2.5:3b-instruct' present"
  else
    info "Pulling slide-maker model 'qwen2.5:3b-instruct' (~1.9 GB)..."
    ollama pull qwen2.5:3b-instruct >/dev/null 2>&1 \
      && ok "Slide-maker model installed" \
      || warn "Could not pull qwen2.5:3b-instruct — decks will fall back to the main model"
  fi
fi

echo "=============================================="
if [ "$FAIL" -eq 0 ]; then
  echo " Install complete. Next:"
  echo "   ./scripts/doctor.sh     # verify everything"
  echo "   ./scripts/launch.sh     # backend + Quick Access"
else
  echo " Install finished with warnings — run ./scripts/doctor.sh"
fi
echo "=============================================="
