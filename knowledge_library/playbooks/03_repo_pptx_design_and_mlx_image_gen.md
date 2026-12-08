# Integrated Playbook: PowerPoint Visual Mastery & Local MLX Image Generation

Distilled from `anthropics/skills` (`pptx`, `canvas-design`, `theme-factory`, `brand-guidelines`), `filipstrand/mflux`, and `GongRzhe/Office-PowerPoint-MCP-Server` for V Business Intelligence (VBI).

## 1. Why Presentations Fail & How VBI Fixes Them
- **Thin / Low-Vibe Slides**: Caused by truncated strategic thinking, short 1-line bullets, dropped `lead_paragraph` on KPI slides, hardcoded plain-white covers, and missing visual imagery.
- **VBI Architecture**:
  - **Intent Routing (`presentations/chat_intent.py`)**: Typo-tolerant detection (`powerpoint`, `pptx`, `pprt`, `deck`, `presentation`, `slides`) across Web Chat, Streaming, and VBI Quick Access (`⌘⇧K`).
  - **Deep Strategic Contract (`presentations/intelligence/orchestrator.py`)**: 1200-token prose-first thinking pass covering Thesis, MECE Pillars, Quantitative Plan, Image Art Direction, and Objections/Kill-Criteria.
  - **Rich Content Generation (`presentations/ai_creator.py`)**: 220–380 char `lead_paragraph`, 4–5 analytical bullets (up to 240 chars each), native `funnel`/`waterfall`/multi-series charts, structured tables, and bespoke `image_prompt` fields.
  - **Local MLX Image Generation (`presentations/image_gen.py` + `scripts/vbi_image_worker.py`)**: Runs `z-image-turbo` 4-bit MLX in `.venv_image` (unloading Ollama first to stay safely within 24 GB Unified Memory, then exiting to free 100% of Metal RAM).
  - **Editorial Slide Renderer (`presentations/slide_engine.py`)**: Split hero covers with AI photography, theme-faithful typography and palettes, non-overlapping `lead_paragraph` + KPI strips, and editorial text+image splits.

## 2. Agent & API Integration
- **Agent Tools**: `make_presentation`, `generate_image`, `read_skill`, `vault_search`, `calc`, `mcp_list`, `mcp_call`.
- **REST Endpoints**:
  - `POST /api/images/generate` — generate standalone PNGs saved to `~/Documents/VBI/Images/YYYY/MM/`.
  - `GET /api/images/file?path=...` — serve generated PNGs safely in the Web GUI.
  - `POST /api/v1/quick-access/run` — supports both PowerPoint deck creation and image generation from `⌘⇧K` Quick Access.
