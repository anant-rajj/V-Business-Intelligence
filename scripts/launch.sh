#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

export VBI_OFFLINE_MODE=true
export VBI_ALLOW_EXTERNAL_NETWORK=false
export HF_HUB_OFFLINE=1
export TRANSFORMERS_OFFLINE=1
export HF_DATASETS_OFFLINE=1
export ANONYMIZED_TELEMETRY=False
export CHROMA_TELEMETRY=False
export OLLAMA_FLASH_ATTENTION=1
export OLLAMA_KV_CACHE_TYPE=q8_0
export OLLAMA_KEEP_ALIVE=5m

# Verify SQLite integrity before launch
if [ -f "database/vbi.db" ]; then
  .venv/bin/python -c "import sqlite3; c=sqlite3.connect('database/vbi.db'); assert c.execute('PRAGMA integrity_check').fetchone()[0]=='ok'"
fi

echo "Starting V Business Intelligence on http://127.0.0.1:8001 (100% Offline AirLLM Mode)..."
exec .venv/bin/uvicorn app.server:app --host 127.0.0.1 --port 8001
