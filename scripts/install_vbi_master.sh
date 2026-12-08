#!/usr/bin/env bash
# Download the fine-tuned VBI Master 1.5B MLX weights from the GitHub release
# and place them in models/mlx/ so VBI auto-detects the model.
# Optional — the base install works without it.
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$(pwd)"

REPO="anant-rajj/V-Business-Intelligence"
TAG="v1.2.0-models"
ASSET="vbi-master-1.5b-4bit.tar.gz"
DEST="$ROOT/models/mlx/vbi-master-1.5b-4bit"

echo "VBI Master weights installer"
echo "==========================="

if [ -f "$DEST/model.safetensors" ]; then
  echo "✓ Already installed: $DEST"
  exit 0
fi

FREE_GB=$(( $(df -g "$HOME" | awk 'NR==2{print $4}') ))
[ "$FREE_GB" -ge 5 ] || { echo "Need >= 5 GB free disk (have ${FREE_GB} GB)"; exit 1; }

mkdir -p "$ROOT/models/mlx"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

echo "Downloading $ASSET (~750 MB) from GitHub release $TAG ..."
curl -fL --progress-bar \
  "https://github.com/$REPO/releases/download/$TAG/$ASSET" \
  -o "$TMP/$ASSET"

echo "Extracting into models/mlx/ ..."
tar -xzf "$TMP/$ASSET" -C "$ROOT/models/mlx/"

[ -f "$DEST/model.safetensors" ] || { echo "Extraction failed — model.safetensors missing"; exit 1; }

echo "✓ Installed: $DEST"
echo "  VBI will auto-detect it as MLX backend 'vbi-master-1.5b-4bit'."
echo "  Switch backend in the app or run: ./scripts/repair.sh"
