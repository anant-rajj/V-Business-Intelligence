# V Business Intelligence (VBI)

**Local-first AI business intelligence platform for Apple Silicon.**
Everything runs on your Mac — local LLM inference, hybrid RAG over your own
documents, deterministic financial tools, NEC competition workflows, an
AI presentation engine, and an invisible macOS Quick Access companion.
No cloud LLM, no API keys required for core features.

## What it does

| Component | What it provides |
|---|---|
| **VBI Backend** (`app/`) | FastAPI server on `127.0.0.1:8001` — ask/chat, council debate, agent mode, deep research, financial studio, pitch/presentation studio, NEC command center |
| **Local inference** (`inference/`, `core/`) | Ollama runtime, single-model memory guard, resource manager, offline LoRA fine-tuning (MLX) |
| **Knowledge & RAG** (`retrieval/`, `knowledge_library/`, `database/`) | ChromaDB + BM25 hybrid retrieval, `bge-small-en-v1.5` embeddings, curated entrepreneurship knowledge base |
| **Presentation Intelligence** (`presentations/`) | Staged deck pipeline: intake → evidence ledger → per-slide content → chart audit → native editable `.pptx`/`.pdf`, plus Mode-B editing of existing decks |
| **PowerPoint MCP** (`mcp_servers/`, `presentations/ppt_mcp_*`) | Offline `.pptx` tools (create/inspect/add/update/export/open) + live PowerPoint bridge via `ppt-mcp` |
| **macOS Quick Access** (`macos/VBIQuickAccess/`) | Invisible menu-bar companion — global shortcut, hidden input session, blue status dot, Apple Notes + Markdown/HTML output |
| **NEC Studio** (`nec/`, `agents/`) | IIT-Bombay E-Cell competition cases, simulator, grading, command center |
| **Web UI** (`ui/`, `gui.py`) | Browser dashboard + native window launcher (`python gui.py`) |

## Quick Access companion (invisible by design)

Press **⌘⇧K** anywhere → type invisibly → **Enter** → the blue menu-bar dot
pulses while the local model works → answer lands in Apple Notes (VBI folder)
and `~/Documents/VBI/QuickAccess/` as `.md` + rendered `.html`.

- No window, no notifications, no Dock icon — `LSUIElement` bundled app
- Hidden `NSTextView` in a transparent `NSPanel` captures input only while armed
- Focus returns to your previous app on submit/cancel; click-away disarms safely
- ~2 s Core Animation pulse during THINKING/SAVING — independent of mouse hover

See `macos/VBIQuickAccess/docs/` for companion-specific docs.

## Architecture

```
Keyboard ──⌘⇧K──> HiddenInputController ──> VBIAPIClient ──> FastAPI :8001
                                                              │
        ┌─────────────────────────────────────────────────────┤
        │ ask_v / council / agent / research / finance / deck  │
        └─────────────────────────────────────────────────────┤
                                                              ▼
                                              Ollama :11434 (gemma4:12b
                                              → vbi-coach-gemma:latest)
                                                              │
                              ChromaDB+BM25 ◄── retrieval ─────┤
                                                              ▼
                                          .md + .html + Apple Notes
                                          (MarkdownRenderer → HTML)
```

Presentation engine stages (V2):

```
intake → understand → Knowledge Vault → EvidenceLedger → story arc
      → batched slide content → chart audit → QC → python-pptx render
      → audit_presentation QA → .pptx + .pdf + intelligence_report.json
```

## Requirements

- Apple Silicon Mac, macOS 13+, **16 GB RAM** (24 GB recommended), ~20 GB disk
- `uv` (installed automatically via Homebrew if missing)
- Swift toolchain for the companion (`xcode-select --install`; companion step is skipped with a warning if absent)
- Ollama — installed by the setup scripts, not vendored

## Installation

```bash
git clone https://github.com/anant-rajj/V-Business-Intelligence.git
cd V-Business-Intelligence

./scripts/install.sh       # ONE command: everything below
./scripts/doctor.sh        # verify all components
./scripts/launch.sh        # backend + Quick Access companion
```

`install.sh` performs the complete platform setup, idempotently:

| Step | What it does |
|---|---|
| A | Hardware/OS check (arm64, macOS ≥13, RAM, disk) |
| B | `.venv` (Python 3.11) + pinned `requirements.txt` |
| C | Embedding model `bge-small-en-v1.5` for RAG (~100 MB, once) |
| D | **Ollama runtime + generative model** — `gemma4:12b` weights (~8 GB) + `vbi-coach-gemma:latest` from the shipped Modelfile |
| E | PowerPoint MCP (`ppt-mcp` into `.venv_ppt_mcp`) |
| F | Quick Access companion build + installer (skipped with `--backend-only`) |
| G | Live verification — backend ping, Ollama, model presence |

Optional flags: `--backend-only`/`--no-companion` (skip the macOS app),
`--skip-models` (deps + embeddings only, no ~8 GB download).

## Launch

```bash
./scripts/launch.sh       # companion + backend (foreground uvicorn)
./scripts/launch_vbi.sh   # everything daemonized + opens web UI
./scripts/stop.sh         # stop backend, unload models
```

All components share **port 8001** (`/api/ping` health) and Ollama **:11434** —
verified consistent across backend, `gui.py`, `vbi.py`, and the companion's
`vbi.backendURL` default.

## Uninstalling

```bash
./scripts/uninstall.sh            # interactive menu
./scripts/uninstall.sh --companion   # Quick Access only
./scripts/uninstall.sh --app         # app + backend; keeps all data/weights
./scripts/uninstall.sh --purge       # full cleanup, per-item confirmation
```

Every step shows exact paths and requires typing `yes`. Model weights, the
RAG database, outputs and Apple Notes are preserved unless you explicitly
confirm each deletion — `--purge` never touches `~/.ollama` broadly or Notes.
See [INSTALLATION.md](INSTALLATION.md#uninstallation) for the full table and
backup commands.

Details: [INSTALLATION.md](INSTALLATION.md) ·
[macOS companion installer](macos/VBIQuickAccess/docs/INSTALLATION.md) ·
[Model setup](docs/MODEL_SETUP.md)

## Configuration

- Backend settings: `core/config.py` (env-overridable); runtime toggles in the backend DB (`active_model`, etc.)
- Companion: `~/.config/vbi-quick-access/` + `defaults write com.vbi.quickaccess vbi.backendURL`
- Offline mode is the default: `VBI_OFFLINE_MODE=true`, HF offline flags set by `scripts/launch.sh`

## Privacy & security

- **Local-only inference** — prompts never leave `127.0.0.1`
- Companion logs event counts/keycodes only — never prompt text
- Keyboard capture exists **only** during an explicitly armed ⌘⇧K session
- No telemetry, no analytics, no cloud fallback in core paths
- See [PRIVACY.md](PRIVACY.md) and [SECURITY.md](SECURITY.md)

## Documentation

| Doc | Contents |
|---|---|
| [INSTALLATION.md](INSTALLATION.md) | Unified setup, components, verification |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Module map and data flow |
| [docs/BACKEND_INTEGRATION.md](docs/BACKEND_INTEGRATION.md) | API surface Quick Access + studio use |
| [docs/MODEL_SETUP.md](docs/MODEL_SETUP.md) | Ollama models, Modelfile, offline installs |
| [docs/APPLE_NOTES.md](docs/APPLE_NOTES.md) | Notes HTML import behavior (verified) |
| [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md) | Common failures and fixes |
| [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) | Build/test/extend guide |
| [SECURITY.md](SECURITY.md) · [PRIVACY.md](PRIVACY.md) · [CONTRIBUTING.md](CONTRIBUTING.md) · [CHANGELOG.md](CHANGELOG.md) | Policy docs |

## Known limitations

- Model generation takes ~30–90 s per response on 16–24 GB Macs — by design (local 12B)
- Mode-B deck editing revises slide text in place; it does not redesign layouts
- External web research is not configured — the evidence ledger marks
  non-vault claims `unverified` rather than inventing sources
- Apple Notes flattens `<ul>/<ol>` on HTML import — lists are emitted as
  indented bullet divs (tables import as real Notes tables — verified)
- The MLX Ollama runner rejects `format:"json"` — `_llm_json` retries without it

## License

Not yet licensed — pending owner decision.
