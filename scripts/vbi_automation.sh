#!/bin/bash
# VBI weekly automation: continuous learning cycle + knowledge reindex.
# Runs via launchd (com.vbi.automation). Safe to run manually anytime.
set -u
cd /Users/anantraj/Desktop/NECCC/V-Business-Intelligence
LOG=/tmp/vbi_automation.log
{
  echo "=== $(date) automation run ==="
  # 1. Ensure Ollama + VBI server are reachable (best effort)
  curl -s -m 3 http://127.0.0.1:11434/api/version >/dev/null || { echo "ollama down, skipping"; exit 0; }
  # 2. Learning cycle: 3 new playbooks per run (curriculum has 18 topics total)
  .venv/bin/python scripts/continuous_learn.py --cycles 3 --model vbi-coach-gemma:latest
  # 3. Full reindex if server is up (picks up any other new files too)
  if curl -s -m 3 http://127.0.0.1:8001/api/status >/dev/null; then
    curl -s -m 600 -X POST http://127.0.0.1:8001/api/knowledge/reindex | head -c 500
    echo
  else
    echo "server down, skipped reindex"
  fi
  echo "=== done ==="
} >> "$LOG" 2>&1
