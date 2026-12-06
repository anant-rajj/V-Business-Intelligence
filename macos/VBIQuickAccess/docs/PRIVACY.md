# Privacy

VBI Quick Access is designed for local-only operation.

## What stays on your Mac

- **Prompts and responses** — sent only to `http://127.0.0.1:8001` (loopback). No cloud LLM, no telemetry.
- **Model weights** — stored in Ollama's local model directory, never uploaded.
- **Outputs** — `.md`/`.html` files in `~/Documents/VBI/QuickAccess/`; notes in your local Apple Notes account.
- **Logs** — the companion logs event counts and keycodes only, never prompt text, answers, or clipboard contents.

## What the installer downloads

- Ollama runtime (official installer/Homebrew)
- `gemma4:12b` weights from the Ollama registry — outbound HTTPS, once
- Backend Python dependencies from PyPI — only if provisioning the backend
- Embedding model `BAAI/bge-small-en-v1.5` from Hugging Face — backend retrieval, once

## What is never collected

- No analytics, crash reporting, or usage telemetry in the companion app.
- No keyboard capture outside an explicitly armed input session (⌘⇧K).
- No global keyboard hook — input is only read while the hidden session is active.

## Data you control

- `~/Documents/VBI/QuickAccess/` — delete freely; outputs are plain files.
- Apple Notes → **VBI** folder — standard Notes data, under your Apple ID's storage.
- `~/.config/vbi-quick-access/` — installer config; contains no secrets.
- `./scripts/uninstall.sh` removes the companion and config; `--purge-models` additionally removes weights.
