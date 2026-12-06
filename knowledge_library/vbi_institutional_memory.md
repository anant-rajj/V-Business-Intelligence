# VBI Institutional Memory — Distilled Operating Context

Source: consolidated from Devin CLI session histories, Antigravity swarm memory (`~/.gemini/swarm/memory/`), unified memory vault, and verified project state as of 2026-12-05. This document is the canonical "who the user is, how VBI was built and trained, what broke and what fixed it" reference for the local model.

## 1. USER PROFILE & HARD CONSTRAINTS

- **User**: Indian founder/student preparing for **NEC (National Entrepreneurship Challenge) at IIT Bombay E-Cell**. Builds ventures; thinks in unit economics, judge rubrics, and execution timelines.
- **Hardware**: MacBook (Apple Silicon), ~16 GB unified memory class. **Constraint: only ONE ~8-9 GB local model can be resident at a time.** Running two 12B+ models simultaneously causes swap thrash — never attempt it. Sequential A/B testing only.
- **Offline-first mandate**: app must work 100% offline. No cloud LLM calls in the product path. External research happens in the agent's browser/tools, not in VBI runtime.
- **Design taste**: explicitly anti-AI-generic. No purple/blue gradients, no glassmorphism, no neon. Warm paper/ink editorial style ("Paper & Ink" theme: `#FBF8F3` bg, `#1C1917` ink, `#9A3412` rust accent, Georgia serif + Helvetica). Logo: cream squircle, single ink "V", small rust growth tick.
- **Communication style**: direct, terse, expects honest technical truth over reassurance. Dislikes being asked permission for reversible work; DOES want confirmation for destructive ops.

## 2. MODEL HISTORY & TRAINING — WHAT ACTUALLY HAPPENED

| Phase | Model | What was done |
|---|---|---|
| Early | Qwen2.5-1.5B-Instruct-4bit (MLX) | `scripts/claude_lora_trainer.py` + `training/lab.py` produced LoRA adapters (`nec_vbi`, `starter_business`) on this SMALL side model via `models/mlx/` — NOT on the main chat model. `models/mlx/` later deleted. |
| Main engine | `qwen3:14b` via Ollama | Became `vbi-nec-coach` = FROM qwen3:14b + NEC coach SYSTEM prompt + params (temp 0.3, ctx 4096, top_p 0.95). **A Modelfile is packaging, not weight training.** |
| Dataset | `datasets/business_foundation/` | 326 Q/A pairs (294 train / 32 valid), JSONL chat format — model-agnostic, built from knowledge_library docs + 30 curated term pairs. **Never actually trained into weights.** |
| Current | **`vbi-coach-gemma` = gemma4:12b** | Switched 2026-12-05. Same NEC coach system prompt + params. Qwen models deleted (~18.6 GB freed). Gemma 4 chosen for multimodal (vision) + agentic capability. |

**How the model "learns" today (verified working)**:
1. **RAG layer** — 84+ docs / ~1300 chunks in ChromaDB, retrieved per-question when RAG toggle is on.
2. **Continuous learning loop** — `scripts/continuous_learn.py` has Gemma write dense playbook docs → auto-indexed into vault. Weekly launchd job `com.vbi.automation` (Mon 9 AM) adds 3 docs/run; curriculum has 18 topics.
3. **Agentic tool layer** — Agent mode lets the model call deterministic tools (calc formulas, vault search) so numbers are computed, not hallucinated.
4. **LoRA on Gemma 4** — NOT yet done. ~11 GB QLoRA footprint is tight on 16 GB; eval-first recommended.

## 3. VERIFIED ARCHITECTURE (what exists and works)

- **Server**: FastAPI `app/server.py` + `app/studio_router.py` on 127.0.0.1:8001. UI: `ui/index.html` + `app.js` (vanilla, tab panels).
- **Ask modes**: `coach` (structured business/NEC answers), `chat` (plain LLM), `council` (3-role debate), `agent` (tool-calling loop, max 6 steps).
- **Agent tools**: `calc` (100+ deterministic formulas via `finance/calculator_tool.py`), `vault_search` (RAG), `list_formulas`.
- **Deck engines**: Universe themed PPTX (`paper_ink` editorial theme is default-preferred), HTML editorial deck (`/api/deck/html`), python-pptx charts (13 types), PowerPoint.app bridge (works only if PowerPoint UI is actually open — Mac apps can't create presentations via AppleScript).
- **Skills**: `tools_hub/registry.py` discovers SKILL.md files; ~48 installed (25 founder skills from mfwarren/entrepreneur-claude-skills, 15 superpowers thinking skills, 5 curated VBI, 3 research). They are prompt packs — model-agnostic, work with Gemma.
- **NEC Command Center**: judge-evaluate, surprise twists, E-Cell ops P&L, team rotation, finals sim — all in Studio tab.

## 4. ERROR & RECOVERY LEDGER (hard-won lessons)

| Problem | Root cause | Fix that worked |
|---|---|---|
| PowerPoint MCP can't build decks | macOS PowerPoint has NO `make`/`new` AppleScript commands (errAE -1708); app also wouldn't open files (hidden dialog) | Build deck offline via python-pptx → open result in real PowerPoint.app. Live-build only possible on Windows. |
| App icon/logo "not changing" | Sidebar brand was hardcoded text "V"; .icns needed rebuild + Dock/Finder restart | Inline SVG in index.html + iconutil rebuild + `killall Dock Finder` |
| "OCR: No" looked like docs unread | Digital PDFs have embedded text — OCR column only flags scanned images | Verified chunks contain real text; not a bug |
| Model silently wrong after Ollama swap | Running uvicorn caches `settings.DEFAULT_MODEL` in memory | Restart server after any model change; DB `active_model` overrides anyway |
| Agent mode returned empty | Transient cold-load/resource race on first calls | Retry when warm; loop verified working |
| gui.py double-click failed | Shebang used system python3 (no pywebview) | Point shebang at project `.venv/bin/python` |
| Ollama pull stalls at ~95% | Registry throttling | Kill + restart `ollama pull` — resumes partial blobs, often faster |

## 5. PENDING / NEXT

- LoRA fine-tune Gemma 4 on `business_foundation` + auto_learned docs (needs ~11 GB — close RAM limit; do when nothing else heavy runs).
- Expand agent tools (deck_render, finance_model, nec_simulator) as needed.
- Eval harness: fixed question set comparing answer quality over time.
