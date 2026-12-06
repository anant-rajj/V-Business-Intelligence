#!/usr/bin/env bash
# Install or verify the local inference runtime: Ollama.
# Reuses an existing install; never installs a substitute runtime.
set -euo pipefail
source "$(dirname "$0")/common.sh"

info "Checking inference runtime (Ollama)..."

if need_cmd ollama; then
  ok "Ollama already installed: $(ollama --version 2>/dev/null | head -1)"
else
  if need_cmd brew; then
    info "Installing Ollama via Homebrew..."
    brew install ollama
  else
    info "Installing Ollama via official installer..."
    curl -fsSL https://ollama.com/install.sh | sh
  fi
fi

ollama_ensure_server
ollama list >/dev/null 2>&1 && ok "Ollama server responding at $OLLAMA_URL"
info "Runtime ready."
