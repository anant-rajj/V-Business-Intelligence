#!/usr/bin/env bash
# Install the PowerPoint MCP bridge (ppt-mcp) into .venv_ppt_mcp.
# Idempotent — safe to re-run. Called by install.sh and by the VBI
# Quick Access "Fix PowerPoint tools" button.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

if [ -x .venv_ppt_mcp/bin/ppt-mcp ]; then
  echo "ppt-mcp already installed (.venv_ppt_mcp)"
  exit 0
fi

PY=python3.12
command -v uv >/dev/null 2>&1 && {
  uv venv --python "$PY" .venv_ppt_mcp 2>/dev/null || uv venv .venv_ppt_mcp
  uv pip install --python .venv_ppt_mcp/bin/python ppt-mcp python-pptx
} || {
  command -v "$PY" >/dev/null 2>&1 || PY=python3
  "$PY" -m venv .venv_ppt_mcp
  .venv_ppt_mcp/bin/pip install --upgrade pip
  .venv_ppt_mcp/bin/pip install ppt-mcp python-pptx
}

if [ -x .venv_ppt_mcp/bin/ppt-mcp ]; then
  echo "ppt-mcp installed OK"
else
  echo "ppt-mcp install could not be verified — see docs/BACKEND_INTEGRATION.md" >&2
  exit 1
fi
