# Installation — V Business Intelligence

One platform, optional components. The installer detects what exists and
reuses it — nothing is downloaded twice.

## Component map

| Component | Install via | Produces |
|---|---|---|
| Backend venv + deps | `scripts/install.sh` | `.venv/` with pinned `requirements.txt` |
| Embedding model | `scripts/install.sh` | `models/embeddings/bge-small-en-v1.5` (~100 MB, once) |
| Inference runtime | `macos/VBIQuickAccess/scripts/install_runtime.sh` (or `brew install ollama`) | Ollama @ `127.0.0.1:11434` |
| LLM weights | `macos/VBIQuickAccess/scripts/install_model.sh` | `gemma4:12b` + `vbi-coach-gemma:latest` (~8 GB, once) |
| Backend service | `scripts/launch.sh` | FastAPI @ `127.0.0.1:8001` |
| Quick Access app | `macos/VBIQuickAccess/scripts/setup.sh` | `VBIQuickAccess.app` + LaunchAgent |

## Full setup (backend platform)

```bash
./scripts/install.sh     # uv venv (py3.11) + pinned deps + embedding model
./scripts/launch.sh      # starts API; Ctrl+C to stop
python gui.py            # optional native window (auto-starts server)
```

`launch.sh` exports the offline environment (`VBI_OFFLINE_MODE`, HF offline
flags, Ollama memory guards) — use it rather than bare `uvicorn` so resource
limits apply.

## Quick Access companion

```bash
cd macos/VBIQuickAccess
./scripts/setup.sh       # doctor → ollama → model → backend detect → build → verify
```

`setup.sh` will:

1. Check hardware (Apple Silicon, macOS ≥13, RAM ≥16 GB, disk ≥20 GB)
2. Install/reuse Ollama
3. Pull `gemma4:12b` and create `vbi-coach-gemma:latest` from the shipped Modelfile
4. Detect this repo as the backend (`find_vbi_repo`, or `VBI_REPO=/path`)
   and provision its `.venv` + embeddings if missing
5. Write `~/.config/vbi-quick-access/` and set `vbi.backendURL`
6. `swift build` + bundle `VBIQuickAccess.app` (`LSUIElement`)
7. Run `verify_installation.sh` — 14 checks must pass

Individual scripts: `doctor.sh`, `install_runtime.sh`, `install_model.sh`,
`install_backend.sh`, `start_backend.sh`, `verify_installation.sh`,
`uninstall.sh [--purge-models]`.

## Offline / air-gapped

- `ollama pull gemma4:12b` is the only large download; copy `~/.ollama/models`
  between Macs or pre-seed it.
- Backend runs fully offline once deps + embedding model are present.
- `HF_HUB_OFFLINE=1` etc. are set by `scripts/launch.sh`.

## Verify

```bash
curl http://127.0.0.1:8001/api/ping      # backend
curl http://127.0.0.1:11434/api/tags     # ollama
ollama list                              # models
./scripts/verify_installation.sh         # companion-side full check
```
