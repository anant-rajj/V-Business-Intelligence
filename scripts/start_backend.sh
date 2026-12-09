#!/usr/bin/env bash
# Ensure the VBI backend is running on 127.0.0.1:8001 (idempotent).
set -euo pipefail
cd "$(dirname "$0")/.."
URL="http://127.0.0.1:8001"

if curl -fsS --max-time 5 "$URL/api/ping" >/dev/null 2>&1; then
  echo "VBI backend already running at $URL"
  exit 0
fi

echo "Starting VBI backend on $URL ..."
VBI_OFFLINE_MODE=true VBI_ALLOW_EXTERNAL_NETWORK=false \
HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_DATASETS_OFFLINE=1 \
ANONYMIZED_TELEMETRY=False CHROMA_TELEMETRY=False \
OLLAMA_FLASH_ATTENTION=1 OLLAMA_KV_CACHE_TYPE=q8_0 OLLAMA_KEEP_ALIVE=10m \
nohup .venv/bin/uvicorn app.server:app --host 127.0.0.1 --port 8001 \
  > logs/server.log 2>&1 &
echo $! > /tmp/vbi-backend.pid

for i in $(seq 1 60); do
  curl -fsS --max-time 3 "$URL/api/ping" >/dev/null 2>&1 && { echo "Backend healthy at $URL"; exit 0; }
  sleep 1
done
echo "Backend did not become healthy — see logs/server.log" >&2
exit 1
