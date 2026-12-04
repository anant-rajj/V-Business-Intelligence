#!/usr/bin/env zsh
set -euo pipefail
REPO_DIR="/Users/anantraj/Desktop/NECCC/V-Business-Intelligence"
cd "$REPO_DIR"
export VBI_OFFLINE_MODE=true
export HF_HUB_OFFLINE=1
export TRANSFORMERS_OFFLINE=1
export ANONYMIZED_TELEMETRY=False
export OLLAMA_FLASH_ATTENTION=1
export OLLAMA_KV_CACHE_TYPE=q8_0
export OLLAMA_MAX_LOADED_MODELS=1
PORT="${1:-8001}"
echo "Starting V Business Intelligence (100% Offline) on http://127.0.0.1:${PORT}/"
exec "$REPO_DIR/.venv/bin/uvicorn" app.server:app --host 127.0.0.1 --port "$PORT"
