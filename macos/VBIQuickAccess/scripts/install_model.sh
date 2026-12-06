#!/usr/bin/env bash
# Pull the base model and create the VBI model from the shipped Modelfile.
# Model weights are downloaded from the Ollama registry — never stored in git.
set -euo pipefail
source "$(dirname "$0")/common.sh"

MODELFILE="$QA_ROOT/config/vbi-coach-gemma.Modelfile"
[ -f "$MODELFILE" ] || die "Modelfile missing: $MODELFILE"

ollama_ensure_server
MODELS="$(ollama list 2>/dev/null || true)"

info "Model plan:"
echo "  base : $BASE_MODEL  (downloaded from ollama.com registry)"
echo "  vbi  : $VBI_MODEL   (created locally from config/vbi-coach-gemma.Modelfile)"
FREE_GB=$(( $(df -g "$HOME" | awk 'NR==2{print $4}') ))
[ "$FREE_GB" -ge 20 ] || die "Need >= 20 GB free disk for model weights (have ${FREE_GB} GB)"

# 1) Reuse existing VBI model if present.
if grep -q "$VBI_MODEL" <<<"$MODELS"; then
  ok "Model '$VBI_MODEL' already exists — skipping download."
  exit 0
fi

# 2) Pull base weights (idempotent — Ollama resumes/skips existing blobs).
if grep -q "$BASE_MODEL" <<<"$MODELS"; then
  ok "Base model '$BASE_MODEL' already pulled."
else
  info "Pulling $BASE_MODEL (~8 GB) — progress shown by Ollama..."
  ollama pull "$BASE_MODEL"
fi

# 3) Create the VBI-branded model (shares base blobs — no extra download).
info "Creating '$VBI_MODEL' from Modelfile..."
ollama create "$VBI_MODEL" -f "$MODELFILE"

ollama list | grep "$VBI_MODEL" >/dev/null && ok "Model installed: $VBI_MODEL"
