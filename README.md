<p align="center">
  <img src="docs/assets/vbi_pipeline.svg" alt="VBI pipeline" width="860"/>
</p>

<h1 align="center">V Business Intelligence (VBI)</h1>

<p align="center">
  <b>100% offline AI workstation for executive business strategy</b> — local LLMs, RAG knowledge vault,<br/>
  deterministic finance engine, PowerPoint generation, and a global-hotkey macOS companion.<br/>
  No cloud. No API keys. No data leaving your machine.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/platform-macOS%2013%2B-lightgrey?style=flat-square" alt="platform"/>
  <img src="https://img.shields.io/badge/backend-FastAPI-009688?style=flat-square" alt="FastAPI"/>
  <img src="https://img.shields.io/badge/LLM-Ollama%20%2B%20MLX-orange?style=flat-square" alt="Ollama"/>
  <img src="https://img.shields.io/badge/RAG-ChromaDB%20%2B%20BM25%20%2B%20BGE-blue?style=flat-square" alt="RAG"/>
  <img src="https://img.shields.io/badge/UI-macOS%20menu%20bar%20%2B%20web-1C1917?style=flat-square" alt="UI"/>
  <img src="https://img.shields.io/badge/license-proprietary-red?style=flat-square" alt="license"/>
</p>

---

## What it is

VBI is a self-contained business-intelligence cockpit built for environments where **connectivity can't be trusted** — flights, conferences, field work, secure sites. It pairs a local Ollama/MLX model stack with a curated RAG vault of business knowledge, a deterministic Python finance calculator (no LLM math hallucinations), and a presentation engine that produces real `.pptx` files through an offline MCP server.

A macOS menu-bar companion gives you a global hotkey: press it anywhere, type a question, get a structured executive answer — with citations into the local vault.

## Feature map

| Layer | What it does |
|---|---|
| **Ask / Chat** | Conversational strategy Q&A grounded in the local knowledge vault (ChromaDB + BM25 hybrid retrieval + `bge-small-en-v1.5` embeddings) |
| **Council mode** | Multi-model deliberation — routes prompts across several local models and synthesizes a verdict |
| **Finance engine** | Deterministic calculators: unit economics, cap tables, IRR/NPV, scenario models — exact INR/L/Cr math, `[FACT]`/`[BENCHMARK]`/`[ASSUMPTION]` labeling |
| **Presentation studio** | Generates board-ready `.pptx` decks via an offline stdio MCP server (`python-pptx`) — templates, thumbnails, one-shot export |
| **NEC engine** | Competition command center: case simulator, timed drills, rubric scoring, SQLite-backed progress tracking |
| **Quick Access** | Invisible macOS companion (LSUIElement) — global hotkey, hidden input panel, markdown/HTML output, Notes integration |
| **Agent layer** | Hermes router, startup lab, decision matrix — tool-using agents over the same local stack |

## Architecture

```mermaid
flowchart LR
    subgraph MAC["macOS companion — no Dock icon"]
        HK["Global hotkey"] --> HC["Hidden input panel"]
        HC --> API["VBIAPIClient"]
        API -->|"HTTP :8001"| BE
    end

    subgraph BE["Backend — FastAPI :8001 (loopback only)"]
        direction TB
        SRV["app/server.py<br/>ask · chat · council · research · finance"]
        INF["inference/<br/>Ollama + MLX clients"]
        RET["retrieval/<br/>ChromaDB + BM25 + BGE"]
        FIN["finance/<br/>deterministic engines"]
        NEC["nec/<br/>competition engine"]
        MCP["powerpoint_mcp<br/>offline stdio"]
        SRV --> INF & RET & FIN & NEC & MCP
    end

    INF -->|":11434"| OL["Ollama<br/>vbi-coach-gemma + council models"]
    RET --> VAULT[("Knowledge vault<br/>169 curated docs")]
    MCP --> PPTX[".pptx / .docx / .xlsx"]
```

Full write-up: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)

## Quick start

```bash
git clone https://github.com/anant-rajj/V-Business-Intelligence.git
cd V-Business-Intelligence

./scripts/install.sh     # full platform: env + models + companion app
./scripts/doctor.sh      # verify every component
./scripts/launch.sh      # backend + Quick Access companion
```

One command does it all — every step is idempotent, existing installs are reused, nothing downloads twice.

| Flag | Effect |
|---|---|
| `--backend-only` | Skip the macOS companion app |
| `--skip-models` | Skip the ~8 GB model download |

### Everyday commands

```bash
vbi            # launch backend + Ollama + companion (one command)
vbi stop       # tear everything down, unload models
./scripts/repair.sh   # auto-diagnose + fix + smoke test
./scripts/doctor.sh   # read-only health check
```

## Download

**Option A — pre-built Quick Access app** (macOS 13+, Apple Silicon):

```bash
# download the companion app from the latest release
curl -fL -o vbi-quick-access.zip \
  https://github.com/anant-rajj/V-Business-Intelligence/releases/latest/download/VBIQuickAccess.zip
unzip vbi-quick-access.zip
open VBIQuickAccess.app
```

Or grab it from [Releases](https://github.com/anant-rajj/V-Business-Intelligence/releases) —
`VBIQuickAccess.zip` contains the signed menu-bar companion. Note: the companion needs the
backend running (`http://127.0.0.1:8001`), so for a full install use Option B.

**Option B — full platform from source** (recommended):

```bash
git clone https://github.com/anant-rajj/V-Business-Intelligence.git
cd V-Business-Intelligence
./scripts/install.sh     # backend + models + companion — one command
```

## Uninstall

```bash
cd V-Business-Intelligence
./scripts/uninstall.sh   # interactive menu — removes app, services, models, configs
```

Or manually:

```bash
vbi stop                                        # stop backend + companion + unload models
launchctl bootout gui/$(id -u)/ai.vbi.backend   # remove backend service
launchctl bootout gui/$(id -u)/com.vbi.quickaccess
rm ~/Library/LaunchAgents/ai.vbi.backend.plist ~/Library/LaunchAgents/com.vbi.quickaccess.plist
rm -rf ~/V-Business-Intelligence ~/.config/vbi-quick-access
ollama rm vbi-coach-gemma   # remove VBI model weights (other Ollama models untouched)
```

## Requirements

| | |
|---|---|
| OS | macOS 13+ (Apple Silicon) |
| RAM | 16 GB recommended (models are large) |
| Disk | ~20 GB free (Python envs + model weights) |
| Network | **None required after install** — fully offline |

## Repository map

```
app/                  FastAPI backend + studio router
agents/               Hermes router, council, startup lab, decision matrix
core/                 Config, database, resource manager (RAM/model guards)
finance/              Deterministic calculators + reality engine
inference/            Ollama / MLX / AirLLM adapters + engine router
knowledge_library/    169 curated business-strategy documents (RAG vault)
retrieval/            ChromaDB + BM25 + embedding pipeline
nec/                  Competition engine + command center
presentations/        Deck pipeline, templates, thumbnails
mcp_servers/          PowerPoint MCP (offline stdio)
macos/VBIQuickAccess/ SwiftUI menu-bar companion app
scripts/              install / doctor / repair / launch automation
datasets/             Fine-tuning corpora (business + council distill)
docs/                 Architecture, installation, troubleshooting
ui/                   Web UI (vanilla JS)
tests/                Test suite
```

## Documentation

| Doc | Contents |
|---|---|
| [INSTALLATION.md](INSTALLATION.md) | Full install reference, flags, uninstall |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Process map, component boundaries |
| [docs/MODEL_SETUP.md](docs/MODEL_SETUP.md) | Ollama / MLX / fine-tuned model setup |
| [docs/OFFLINE_VERIFICATION.md](docs/OFFLINE_VERIFICATION.md) | How to verify zero-network operation |
| [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md) | Common failures and fixes |
| [CHANGELOG.md](CHANGELOG.md) | Release history |
| [CONTRIBUTING.md](CONTRIBUTING.md) | Dev setup and guidelines |

## Privacy

VBI is architecturally offline-first: the backend binds to `127.0.0.1`, models run locally via Ollama/MLX, and retrieval never leaves the machine. See [PRIVACY.md](PRIVACY.md) and [SECURITY.md](SECURITY.md).

## Author

Built by **Anant Rajj** ([@anant-rajj](https://github.com/anant-rajj)) as an offline AI workstation for business-case competitions and executive decision support.
