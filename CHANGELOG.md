# Changelog

All notable changes to V Business Intelligence.

## [1.1.0] - 2026-12-06

### Added
- **Live battery decoy in Quick Access menu bar** (`macos/VBIQuickAccess`):
  the stealth "Charge your Mac" menu shown on a normal click now reports
  real battery state via IOKit (`BatteryMonitor.swift`) — current
  percentage, `Charging` / `Charged` / `On AC power` / `Not charging —
  plug in charger` status, and `AC Power` vs `Battery Power` source.
  The "Charge your Mac" header only appears while running on battery;
  on AC it stays a neutral "Battery" like the real macOS menu.
  The status-bar tooltip also shows live battery info, refreshed every
  30s. Control+Click still opens the real VBI menu.
- **Global presentation intent routing** (`presentations/chat_intent.py`):
  create AND edit deck requests are detected in every chat surface
  (`/api/ask`, `/api/ask/stream`, `/api/v1/quick-access/run`, all modes)
  and dispatched to the Presentation Intelligence Engine — no special
  mode required. Informational questions ("how do PPT charts work",
  "give me ideas for a PPT") are explicitly NOT routed. Conversation- and
  attachment-referential requests ("based on our discussion", "using the
  document I provided") compile real context instead of asking again.
- **Mandatory PowerPoint MCP execution**: new decks default to
  `render_engine="powerpoint_mcp"` end-to-end (orchestrator → ppt-mcp
  daemon → real PowerPoint.app). The silent python-pptx fallback inside
  `generate_via_powerpoint_mcp` was removed — MCP failures now raise
  `PowerPointMCPError` and surface as an honest blocker report. Output
  goes to `~/Documents/VBI/Presentations/YYYY/MM/<slug>_<timestamp>.pptx`
  (configurable via `PRESENTATIONS_DIR` env). Post-build open prefers the
  MCP `open_presentation` action, then LaunchServices, with the method
  reported honestly. `PresentationExecutionResult` schema added.
- **Existing-deck editing from chat**: "edit slides 3–7", "improve the
  deck I have open", explicit `.pptx` paths route to Mode-B scoped
  revision (backup → LLM revise → in-place save, theme preserved).
- **Duplicate prevention**: per-conversation in-flight guard + 15-minute
  result cache keyed on the request.
- **Chat → deck routing** (`presentations/chat_intent.py` + `app/server.py`):
  presentation-creation requests in `/api/ask`, `/api/ask/stream` and
  `/api/v1/quick-access/run` now route to the Presentation Intelligence
  Engine instead of the chat model improvising an outline. Subject-less
  requests ("make me a 7 slide presentation") get exactly one clarifying
  question; a bare-topic follow-up in the same conversation builds the deck.
  Finished decks return a jargon-free summary (file, slide count, sources,
  assumptions) and are opened via the OS. SSE streaming emits live engine
  progress as `status` events.
- **No-invention guards**: engine returns `needs_clarification` when Mode-A
  prompts have no topic and no `Slide N:` briefs; slide-content prompts now
  mandate factual discipline (facts only from the request or Knowledge Vault,
  unsupported numbers omitted or labeled estimate/assumption, no bracket
  placeholders, jargon explained); QC deterministically strips `[Placeholder]`
  tokens from all user-facing slide text.
- **Unified installer/doctor/launch/uninstall scripts** (`scripts/`).
- **Presentation Intelligence Engine V2** (`presentations/intelligence/`):
  staged pipeline — intake with explicit `Slide N:` brief parsing, Mode-B
  editing of existing `.pptx` (inspect → backup → scoped LLM revision →
  in-place save), narrative arcs by deck purpose, evidence ledger with
  provenance tracking, deterministic chart-selection audit, and an honest
  `intelligence_report.json`. Endpoint: `POST /api/presentations/intelligence`.
- **macOS Quick Access companion** (`macos/VBIQuickAccess/`): invisible
  menu-bar app — global hotkey (⌘⇧K default), hidden `NSTextView` input
  session, focus restoration, ~2 s Core Animation status pulse, Markdown +
  rendered HTML + Apple Notes outputs, launch-at-login, self-contained
  installer scripts and docs.
- **MarkdownRenderer** (`macos/.../Output/MarkdownRenderer.swift`): real
  two-phase Markdown→HTML parser (headings, emphasis, tables, lists, code,
  links, blockquotes); Notes-safe variant emits real `<table>` HTML and
  bullet divs.
- Quick-access backend endpoint `POST /api/v1/quick-access/run` and fast
  `GET /api/ping` health check.
- Installer suite for the companion (`scripts/setup.sh`, `doctor.sh`,
  component installers, verifier, uninstaller).
- Studio router (`app/studio_router.py`): pitch studio, universe deck engine,
  NEC command center, knowledge vault, HTML deck export.
- Presentation subsystem: slide engine with native editable charts, theme
  catalog, storyteller, coach, editor, ingestion, matcher, memory, quality
  checker, visual inspector, offline PowerPoint MCP server + ppt-mcp bridge.
- NEC command center persistence (`nec/storage.py`), decision matrix,
  reality finance engine.

### Fixed
- `gui.py` startup race: `/api/status` was too slow for the health probe,
  causing duplicate-server spawn and port conflict — added `/api/ping`.
- Council debate timeouts: unbounded `max_tokens` capped (1100/900/800).
- `ai_creator._llm_json` hardcoded `format:"json"`, which the MLX Ollama
  runner rejects (501) — now retries without JSON mode and parses plain text.
  Unbreaks all AI presentation endpoints.
- Installer scripts: `ollama list | grep -q` under `pipefail` returned
  SIGPIPE false-negatives — capture output before grepping.

### Changed
- Quick Access redesigned from visible panel to fully invisible input session
  (single blue menu-bar dot is the only UI).
