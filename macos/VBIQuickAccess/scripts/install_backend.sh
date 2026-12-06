#!/usr/bin/env bash
# Locate or provision the VBI FastAPI backend.
# This repo does NOT contain the backend — it detects an existing install or
# prints the exact steps to install the parent VBI project.
set -euo pipefail
source "$(dirname "$0")/common.sh"

VBI_REPO="$(find_vbi_repo || true)"
URL="$(backend_url)"

if api_ping "$URL"; then
  ok "VBI backend already healthy at $URL"
  [ -n "$VBI_REPO" ] && ok "Backend repo: $VBI_REPO"
  exit 0
fi

if [ -z "$VBI_REPO" ]; then
  cat <<EOF
$(fail "VBI backend repository not found.")

Quick Access is only the companion UI — the intelligence engine is the
separate VBI backend (FastAPI on $URL).

To install it:

  1. Clone the VBI backend repository, e.g.:
       git clone <VBI-BACKEND-REPO-URL> ~/V-Business-Intelligence
  2. cd ~/V-Business-Intelligence
  3. ./scripts/install.sh      # creates .venv + installs pinned deps
  4. ./scripts/launch.sh       # starts the API on 127.0.0.1:8001
  5. Re-run this script.

Or point this installer at an existing checkout:
  VBI_REPO=/path/to/V-Business-Intelligence ./scripts/install_backend.sh
EOF
  exit 1
fi

info "VBI repo found: $VBI_REPO"
cd "$VBI_REPO"

if [ ! -x .venv/bin/python ]; then
  info "Creating Python environment + installing backend dependencies..."
  if need_cmd uv; then
    uv venv --python 3.11 .venv
    uv pip install --python .venv/bin/python -r requirements.txt
  else
    /usr/bin/python3 -m venv .venv
    .venv/bin/pip install --upgrade pip
    .venv/bin/pip install -r requirements.txt
  fi
else
  ok "Backend .venv already exists."
fi

# Download the local embedding model used by the retrieval pipeline (once).
if [ ! -d models/embeddings/bge-small-en-v1.5 ]; then
  info "Downloading embedding model BAAI/bge-small-en-v1.5 (one-time, ~100 MB)..."
  .venv/bin/python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('BAAI/bge-small-en-v1.5').save('models/embeddings/bge-small-en-v1.5')" \
    || warn "Embedding download failed — backend still runs; retrieval quality may degrade."
else
  ok "Embedding model present."
fi

ok "Backend dependencies ready. Start it with: ./scripts/start_backend.sh"
