# Development

## Layout

```
app/            FastAPI monolith (server.py + studio_router.py)
agents/         council, hermes router, startup lab, decision matrix
core/           config, database, resource manager
inference/      ollama_client (generate/chat/stream, model mgmt)
retrieval/      ChromaDB+BM25 hybrid engine, procedure router
database/       SQLite (gitignored — local state)
knowledge_library/  curated markdown knowledge base (tracked .md only)
knowledge/ document_processing/ finance/ nec/ research/ training/ tools_hub/ mcp_servers/
presentations/  deck subsystem + intelligence/ (V2 engine)
macos/VBIQuickAccess/  SwiftPM AppKit companion (no deps)
scripts/        install/launch/stop/backup/automation
ui/ gui.py vbi.py  web dashboard + native launcher + CLI
tests/          pytest suite
third_party/    vendored airllm
skills/         first-party agent skills (vendor/ clones are gitignored)
datasets/       jsonl training data for the training lab
```

## Backend

```bash
./scripts/install.sh     # .venv py3.11 + pinned requirements.txt
./scripts/launch.sh      # uvicorn app.server:app :8001 with offline env
pytest                    # tests/
```

Conventions: pragmatic monolith endpoints; pydantic request models in
`studio_router.py`; all LLM calls go through `inference/ollama_client.py`
(never raw httpx to Ollama); heavy work uses `resource_manager` guards.

## macOS companion

```bash
cd macos/VBIQuickAccess
swift build            # .build/debug/VBIQuickAccess
swift build -c release
swift test             # if tests are added
./scripts/setup.sh     # full installer path (also builds .app bundle)
```

Pure AppKit + Carbon — **no SwiftUI** (CLT-only toolchain can't build the
macOS 27 SDK macros). Hotkey via `RegisterEventHotKey`; state in
`StatusIndicatorController`; hidden input in `HiddenInputController`.

## Presentation engine

Stages live in `presentations/intelligence/`; reuse `ai_creator` helpers
(`_llm_json`, `generate_slides_content`, `validate_and_repair_slides`) rather
than duplicating LLM plumbing. Chart specs must use `slide_engine` chart keys.

## Rules

- Local-only: no cloud calls, no telemetry.
- Secrets via env/Keychain only.
- Gitignore covers venvs, DBs, outputs, weights, caches, personal data.
- Don't commit `.build/`, `*.app`, `__pycache__/`, `outputs/`.
