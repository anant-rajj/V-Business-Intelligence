# Architecture

## Process map

```
┌────────────────────── macOS companion (LSUIElement, no Dock) ──────────────────────┐
│  Carbon hotkey → HiddenInputController (invisible NSPanel + NSTextView)           │
│  → QuickAccessCoordinator → VBIAPIClient ──HTTP──┐                                │
│  StatusIndicatorController (NSStatusItem, ~2s CA pulse)                           │
│  OutputManager → MarkdownWriter (.md+.html) · NotesWriter (rendered HTML→Notes)   │
└───────────────────────────────────────────────────┼────────────────────────────────┘
                                                    ▼
┌──────────────────────────── Backend :8001 (FastAPI, loopback) ────────────────────┐
│  app/server.py — ask/chat, council, agent, research, finance, pitch               │
│  app/studio_router.py — presentation studio, universe decks, NEC command center   │
│       │                                                                           │
│       ├─ inference/ollama_client.py → Ollama :11434 (vbi-coach-gemma:latest)      │
│       ├─ core/resource_manager.py — RAM/model guards (single loaded model)        │
│       ├─ retrieval/engine.py — ChromaDB + BM25 + bge-small-en-v1.5 embeddings     │
│       ├─ agents/ — hermes_router, council, startup_lab, decision_matrix           │
│       ├─ finance/ — deterministic calculators, reality engine, xlsx export        │
│       ├─ nec/ — competition engine, command center (own SQLite)                   │
│       └─ presentations/ — deck pipeline (below)                                   │
│       mcp_servers/powerpoint_mcp.py — offline stdio MCP for .pptx ops             │
└───────────────────────────────────────────────────────────────────────────────────┘
```

## Presentation pipeline (V2)

`presentations/intelligence/orchestrator.py` stages:

1. **intake** (`schemas.py`) — parse prompt; detect Mode A (new) vs Mode B (edit);
   extract `Slide N:` briefs and `slides X-Y` scopes.
2. **understand** (`ai_creator.understand_request`) — title/audience/category/slide count via local LLM JSON.
3. **evidence** (`evidence_ledger.py` + `gather_knowledge_vault`) — ChromaDB/BM25
   hits recorded as provenance-tracked claims.
4. **story** (`story_architect.py`) — narrative arc by purpose; explicit user
   briefs become the outline verbatim.
5. **content** (`ai_creator.generate_slides_content`) — batched per-slide LLM
   calls (never one-shot), JSON per slide: title/bullets/kpis/chart/table/notes.
6. **chart audit** (`chart_selector.py`) — deterministic rules: min observations,
   time-series→line, composition→pie, demote weak charts to tables.
7. **QC** (`ai_creator.validate_and_repair_slides`, `quality_checker.audit_presentation`)
   — contrast/overflow/layout checks; auto-repair.
8. **render** (`ppt_mcp_client.generate_pitch_desk`) — `python_pptx` via
   `slide_engine.render_themed_pptx` (native editable charts/tables) or
   `powerpoint_mcp` live route; PDF via `export_to_pdf`.
9. **report** — `intelligence_report.json` + evidence ledger + plan spec in run dir.

Mode B (`deck_editor.py`): `inspect_deck` → timestamped backup → per-slide LLM
revision → python-pptx in-place title/bullets/notes edit → save → PDF.

## Data stores (all local, gitignored)

- `database/vbi.db` + ChromaDB — index & settings (`active_model`)
- `database/nec_command_center.db` — NEC workspace state
- `outputs/` — generated decks/docs (except `demo_nec_showcase`)
- `~/Documents/VBI/QuickAccess/` — companion outputs
- `~/.config/vbi-quick-access/` — companion config
- `~/.ollama/models` — weights (~8 GB)
