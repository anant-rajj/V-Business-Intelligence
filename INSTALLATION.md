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

- **Chat auto-routing**: any chat message that asks to *create* or *edit* a
  deck is detected centrally and executed by the Presentation Intelligence
  Engine — no special mode needed. Informational questions about
  presentations are answered normally.
- **Native execution path**: new decks are built through the connected
  PowerPoint MCP (`ppt-mcp` daemon → Microsoft PowerPoint.app). There is
  **no silent fallback** to python-pptx — if MCP fails, the chat reply
  reports the exact blocker.
- **Known limitation (verified on this Mac)**: PowerPoint for Mac 16.x's
  AppleScript dictionary rejects `make new slide` (errAE -1708), so
  `ppt_add_slide` fails inside `build_deck` even though PowerPoint.app is
  found (including `~/Desktop/Microsoft PowerPoint.app`). Deck *content*
  is fully prepared; execution reports the blocker honestly. A
  python-pptx fallback exists only when explicitly requested
  (`render_engine="python_pptx"` via the studio API).
- **Offline `.pptx` engine** (`python_pptx`): works without PowerPoint —
  create, inspect, add/update slides, export PDF — but is opt-in only.
- **Output location**: `~/Documents/VBI/Presentations/YYYY/MM/` (override
  with the `PRESENTATIONS_DIR` env var).
- **Permissions**: PowerPoint.app must exist (any of `/Applications`,
  `~/Applications`, `~/Desktop`) plus one-time macOS Automation consent.
  `GET /api/pitch/ppt-mcp/status` reports live connection state.

## Offline / air-gapped

Only two downloads matter: `gemma4:12b` weights (once) and PyPI deps (once).
Copy `~/.ollama/models` between Macs to skip the big download; the backend
runs fully offline afterwards (`HF_HUB_OFFLINE=1` etc.).

## Uninstallation

`./scripts/uninstall.sh` provides three separated operations. Every destructive
step lists the exact paths (with sizes) and requires typing `yes`. Run it with
no arguments for an interactive menu.

| Command | Removes | Preserves |
|---|---|---|
| `./scripts/uninstall.sh --companion` | Quick Access `.app`, LaunchAgent, `~/.config/vbi-quick-access`, `.build/` | Backend, models, all data |
| `./scripts/uninstall.sh --app` | Everything above **plus** `.venv`, `.venv_ppt_mcp` | `database/`, `models/`, `outputs/`, `uploads/`, `~/Documents/VBI`, all Ollama weights, Apple Notes |
| `./scripts/uninstall.sh --purge` | Everything in `--app`, then asks **per item**: RAG database, embeddings, outputs, uploads, logs, `~/Documents/VBI`, and Ollama models via `ollama rm` | Ollama runtime itself, Apple Notes, unrelated Ollama models, source code |

Guarantees:

- **Apple Notes are never touched** — notes are managed in the Notes app.
- **`~/.ollama` is never `rm -rf`'d** — only `ollama rm <model>` for the two
  VBI models, and only after explicit confirmation.
- **No broad deletes** — every path is shown before removal and must live
  under an allowed root; the script refuses unexpected paths.
- **User data is preserved by default** — models, RAG DB and outputs survive
  `--app`; `--purge` asks about each one individually.
- The **source checkout is never deleted** — remove it yourself if unwanted:
  `rm -rf /path/to/V-Business-Intelligence`

### Before you uninstall — back up your data

```bash
# RAG database + conversation history (~19 MB)
cp -R database ~/vbi-backup-database

# Generated outputs + uploads
cp -R outputs ~/vbi-backup-outputs
cp -R uploads ~/vbi-backup-uploads

# Quick Access markdown/HTML copies (notes themselves live in Apple Notes)
cp -R ~/Documents/VBI ~/vbi-backup-quickaccess
```

Model weights (`~/.ollama`, ~8 GB) can be preserved simply by answering `no`
to the weights prompt — or moved between Macs by copying `~/.ollama/models`.

## Component-only installs

The companion also has its own installer for standalone use:

```bash
cd macos/VBIQuickAccess
./scripts/setup.sh        # detects VBI_REPO or common checkout paths
./scripts/doctor.sh       # companion-only diagnostics
```

But the recommended path is the root `./scripts/install.sh` — it configures
backend, model, companion and MCP together.
