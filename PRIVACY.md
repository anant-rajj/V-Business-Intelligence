# Privacy

VBI is local-first. This document states exactly what leaves your machine
(answer: nothing, for core features) and what stays local.

## Data flows

| Data | Where it goes |
|---|---|
| Prompts & chat messages | `127.0.0.1:8001` → Ollama `127.0.0.1:11434` — loopback only |
| Documents you upload/index | Local ChromaDB (`database/`) + BM25 index — never uploaded |
| Generated decks/reports | `outputs/` + `~/Documents/VBI/` — local files |
| Quick Access input | Hidden field → same loopback backend |
| Apple Notes content | Your local Notes account (optionally synced by *your* Apple ID settings — outside VBI's control) |

## What is NOT collected

- No analytics, telemetry, crash reporting, or usage metrics.
- No prompt/response logging — the companion logs event counts only.
- No keyboard capture outside an armed ⌘⇧K session.
- No cloud LLM fallback — if Ollama is down, requests fail rather than leak.

## Optional network activity (install time only)

- `brew`/official installer → Ollama runtime
- `ollama pull` → model weights from ollama.com registry (~8 GB, once)
- `pip`/`uv` → Python dependencies from PyPI
- Embedding model → Hugging Face (`BAAI/bge-small-en-v1.5`, ~100 MB, once)

After installation, core operation is fully offline.

## Your controls

- `~/Documents/VBI/QuickAccess/` — outputs; delete freely.
- Apple Notes → **VBI** folder — standard Notes data.
- `database/` — local ChromaDB/SQLite; delete to wipe the index.
- `macos/VBIQuickAccess/scripts/uninstall.sh` — removes companion + config;
  `--purge-models` additionally removes weights (explicit confirmation).
- `scripts/stop.sh` — stops the backend.

## Known boundaries

- Apple Notes sync is governed by your Apple account, not VBI.
- If you enable optional cloud features (none in core), that changes this —
  the codebase defaults to offline.
