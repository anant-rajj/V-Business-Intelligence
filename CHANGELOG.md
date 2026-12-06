# Changelog

All notable changes to V Business Intelligence.

## [Unreleased]

### Added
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
