# VBI Quick Access — Installation

Quick Access is a lightweight native macOS companion. **It is not the AI engine** —
it needs two local dependencies installed once:

| Dependency | What it is | Installed by |
|---|---|---|
| Ollama + `gemma4:12b` / `vbi-coach-gemma:latest` | Local LLM runtime + weights (~8 GB) | `scripts/install_runtime.sh`, `scripts/install_model.sh` |
| VBI backend (FastAPI, port 8001) | The intelligence engine — a **separate project** | `scripts/install_backend.sh` (detects or guides) |

Model weights are **never** stored in this repository — they download from the
Ollama registry at install time and stay on your disk.

## Quick start

```bash
cd macos/VBIQuickAccess
./scripts/setup.sh
```

`setup.sh` runs the full sequence: environment check → Ollama → model →
backend → config → app build → verification.

## Individual commands

```bash
./scripts/doctor.sh                  # read-only diagnostics
./scripts/install_runtime.sh         # Ollama only
./scripts/install_model.sh           # model weights only (~8 GB download)
./scripts/install_backend.sh         # detect/provision VBI backend
./scripts/start_backend.sh           # start backend via its own launch.sh
./scripts/verify_installation.sh     # full health check
./scripts/uninstall.sh               # remove companion only
./scripts/uninstall.sh --purge-models  # also delete model weights (asks first)
```

## Requirements

- Apple Silicon Mac, macOS 13+, **16 GB RAM recommended** (24 GB ideal), ~20 GB free disk
- Swift toolchain (`xcode-select --install`) to build the companion
- Python 3.11+ only if the backend needs provisioning
- Ollama installed via Homebrew or the official installer — no substitute runtime

## Configuration

Written to `~/.config/vbi-quick-access/` (never committed):

- `config.json` — backend URL, modes, output dir, hotkey
- `backend.json` — backend endpoints
- `installation.json` — install state

The app reads the backend URL from `defaults` key `vbi.backendURL`
(`com.vbi.quickaccess`), default `http://127.0.0.1:8001`.

## If the backend isn't found

The installer prints exact steps: clone the VBI backend repo, run its
`scripts/install.sh`, then `scripts/launch.sh`. Point the installer at a
non-standard location with `VBI_REPO=/path/to/repo`.
