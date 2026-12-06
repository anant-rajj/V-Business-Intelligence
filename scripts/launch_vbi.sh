#!/usr/bin/env bash
set -euo pipefail

REPO_DIR="/Users/anantraj/Desktop/NECCC/V-Business-Intelligence"
URL="http://127.0.0.1:8001"

# Start the VBI server if it isn't already running
if ! curl -s -o /dev/null -m 2 "$URL/api/status"; then
  echo "Starting V Business Intelligence server on $URL ..."
  cd "$REPO_DIR"
  VBI_OFFLINE_MODE=true HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_DATASETS_OFFLINE=1 \
  ANONYMIZED_TELEMETRY=False CHROMA_TELEMETRY=False \
  OLLAMA_FLASH_ATTENTION=1 OLLAMA_KV_CACHE_TYPE=q8_0 OLLAMA_KEEP_ALIVE=5m \
  nohup .venv/bin/uvicorn app.server:app --host 127.0.0.1 --port 8001 \
    > "$REPO_DIR/logs/server.log" 2>&1 &
  for i in $(seq 1 60); do
    curl -s -o /dev/null -m 2 "$URL/api/status" && break
    sleep 1
  done
fi

# Make sure Ollama is running (local LLM backend)
if ! curl -s -o /dev/null -m 2 http://127.0.0.1:11434/api/tags; then
  (ollama serve > /tmp/ollama_serve.log 2>&1 &) || true
fi

# Open the app
if command -v open >/dev/null 2>&1; then
  open "$URL"
else
  echo "Open $URL in your browser."
fi

echo "V Business Intelligence is running at $URL"
