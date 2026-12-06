# Installation — V Business Intelligence

One command installs the whole platform. Every step is idempotent — existing
installs are detected and reused, nothing downloads twice.

## Quick start

```bash
git clone https://github.com/anant-rajj/V-Business-Intelligence.git
cd V-Business-Intelligence

./scripts/install.sh     # complete platform install
./scripts/doctor.sh      # verify every component
./scripts/launch.sh      # backend + Quick Access companion
```

## What `install.sh` does

| Step | Component | Details |
|---|---|---|
| A | Environment | arm64, macOS ≥13, RAM ≥16 GB recommended, disk ≥20 GB |
| B | Backend env | `.venv` on Python 3.11 + pinned `requirements.txt` (uv or Homebrew bootstrap) |
| C | Embedding model | `BAAI/bge-small-en-v1.5` → `models/embeddings/` (~100 MB, once) — powers hybrid RAG |
| D | **Generative runtime + model** | Ollama install/reuse → `ollama pull gemma4:12b` (~8 GB weights) → `ollama create vbi-coach-gemma:latest` from `macos/VBIQuickAccess/config/vbi-coach-gemma.Modelfile` |
| E | PowerPoint MCP | Ensures `.venv_ppt_mcp/bin/ppt-mcp` exists (installs `ppt-mcp` + `python-pptx` via uv if missing) |
| F | Quick Access companion | Runs `macos/VBIQuickAccess/scripts/setup.sh` — builds `.app`, writes config, verifies |
| G | Verification | Backend `/api/ping`, Ollama `/api/tags`, model presence |

Flags: `--backend-only`/`--no-companion` skips step F · `--skip-models` skips
the ~8 GB weight download (steps D) · `-h` for usage.

## What gets installed where

| Artifact | Location |
|---|---|
| Python env | `.venv/` (gitignored) |
| LLM weights | `~/.ollama/models` (~8 GB, shared by backend + companion) |
| Embedding model | `models/embeddings/bge-small-en-v1.5` (gitignored) |
| Backend DB | `database/` (gitignored) |
| Companion app | `macos/VBIQuickAccess/VBIQuickAccess.app` (gitignored build output) |
| Companion config | `~/.config/vbi-quick-access/` + `defaults` key `vbi.backendURL` |
| ppt-mcp env | `.venv_ppt_mcp/` (gitignored) |

## Launch

```bash
./scripts/launch.sh       # companion + backend, backend in foreground
./scripts/launch_vbi.sh   # backend (daemon) + companion + opens web UI
./scripts/stop.sh         # stop backend + unload Ollama models
```

Ports (verified consistent): backend **127.0.0.1:8001**, Ollama
**127.0.0.1:11434**, companion reads `vbi.backendURL` (default :8001).

## PowerPoint MCP — honest status

- **Offline `.pptx` engine** (`python_pptx`): fully works — create, inspect,
  add/update slides, export PDF. No permissions needed.
- **Live PowerPoint editing** (`powerpoint_mcp` mode): requires
  **Microsoft PowerPoint.app installed** and a one-time macOS permission grant
  (Full Disk Access / Automation) for the host process. The installer cannot
  bypass this — `ppt_mcp_client.check_powerpoint_permissions()` reports status.
  On machines without PowerPoint.app, decks still generate via python-pptx.

## Offline / air-gapped

Only two downloads matter: `gemma4:12b` weights (once) and PyPI deps (once).
Copy `~/.ollama/models` between Macs to skip the big download; the backend
runs fully offline afterwards (`HF_HUB_OFFLINE=1` etc.).

## Component-only installs

The companion also has its own installer for standalone use:

```bash
cd macos/VBIQuickAccess
./scripts/setup.sh        # detects VBI_REPO or common checkout paths
./scripts/doctor.sh       # companion-only diagnostics
```

But the recommended path is the root `./scripts/install.sh` — it configures
backend, model, companion and MCP together.
