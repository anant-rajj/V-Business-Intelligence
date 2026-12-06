# Model Setup

## Runtime

Ollama at `http://127.0.0.1:11434`. Installed via `brew install ollama` or the
official installer; `macos/VBIQuickAccess/scripts/install_runtime.sh` automates
this and starts `ollama serve` if needed.

## Models

| Model | Role | Source |
|---|---|---|
| `gemma4:12b` | Base weights (~7.7 GB) | `ollama pull gemma4:12b` |
| `vbi-coach-gemma:latest` | Active model — VBI persona + sampling params | `ollama create` from `macos/VBIQuickAccess/config/vbi-coach-gemma.Modelfile` |

The Modelfile sets the VBI system prompt (NEC coach, unit economics, judge
defense) and `num_ctx 4096`, `temperature 0.3`, `top_p 0.95`, `repeat_penalty 1.1`.
The derived model shares base blobs — no second 8 GB download.

Backend selection: `active_model` setting in `database/vbi.db` (default
`vbi-coach-gemma:latest`); switch via `/api/models` endpoints.

## Offline installs

Pre-seed `~/.ollama/models` from a connected Mac, or `ollama pull` once then
copy. The backend sets `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1` via
`scripts/launch.sh`.

## Embedding model

`BAAI/bge-small-en-v1.5` → `models/embeddings/bge-small-en-v1.5` (downloaded
once by `scripts/install.sh`). Required for hybrid retrieval; backend still
runs without it but retrieval degrades.

## Hardware

Apple Silicon only (MLX runner). 16 GB RAM min / 24 GB recommended. The
resource manager enforces a single loaded model and free-RAM checks.
