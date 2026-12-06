#!/usr/bin/env bash
# Start the VBI backend through the parent repo's own launch script.
set -euo pipefail
source "$(dirname "$0")/common.sh"

URL="$(backend_url)"
if api_ping "$URL"; then
  ok "Backend already running at $URL"
  exit 0
fi

VBI_REPO="$(find_vbi_repo || true)"
[ -n "$VBI_REPO" ] || die "VBI backend repo not found — run scripts/install_backend.sh first"
[ -f "$VBI_REPO/scripts/launch.sh" ] || die "Backend launch script missing: $VBI_REPO/scripts/launch.sh"

info "Starting VBI backend from $VBI_REPO ..."
cd "$VBI_REPO"
nohup ./scripts/launch.sh > "$HOME/Library/Logs/vbi-backend.log" 2>&1 &
echo $! > /tmp/vbi-backend.pid

for i in $(seq 1 30); do
  api_ping "$URL" && { ok "Backend healthy at $URL"; exit 0; }
  sleep 2
done
die "Backend did not become healthy — see ~/Library/Logs/vbi-backend.log"
