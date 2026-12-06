---
name: browser-vision
description: Browser automation + visual eyesight workflow for Devin. Use when controlling the user's browser via browsermcp AND whenever a task needs seeing images, screenshots, dialogs, charts, or any visual state the DOM text can't capture.
---

# Browser + Vision Workflow

## The problem this solves
browsermcp gives DOM-level control (click/fill/snapshot/get text) but Devin's model cannot view inline images. Screenshots, canvas apps, error dialogs, and visual layouts are invisible without this workflow.

## Eyes (pick by need)
1. **Fast text OCR** (~1s, no model): `screencapture -x /tmp/screen.png && swift scripts/ocr.swift /tmp/screen.png` — run from repo root `~/Desktop/NECCC/V-Business-Intelligence`. Reads all text on screen.
2. **Deep visual understanding** (~60-90s): `.venv/bin/python scripts/see.py <image> "question"` — routes image through local Gemma 4 vision, returns descriptive text. Use for charts, UI layout, diagrams, photos.
3. **Live screen**: `.venv/bin/python scripts/see.py --screen "what's on screen?"` — captures then describes in one step.

## Browser rules (from user AGENTS.md — mandatory)
- DEFAULT method for ALL browser work: browsermcp `browser` tool. No AppleScript/Playwright/Selenium fallbacks.
- OBSERVE first: `tab list` → find existing matching tab → `tab select <id>` → reuse it. Never create duplicate tabs.
- Re-snapshot after navigation; old refs die.
- Batch predictable steps in one `commands` call (one command per line, stops at first error).
- Never close tabs or destroy user work without permission.
- If browsermcp fails: check `~/.browsermcp/daemon.log`, attempt reconnect, else report blocker — do NOT silently fall back.

## Combined pattern for "look at the browser"
1. `tab list` + `snapshot -i` (DOM text — fast, precise)
2. If visual context needed: `screencapture -x /tmp/screen.png` → `see.py /tmp/screen.png "describe the page state"` or `ocr.swift` for text
3. Act via browsermcp, VERIFY with snapshot/get text, RECORD what worked.

## Repo paths
- OCR script: `scripts/ocr.swift` (Swift + macOS Vision)
- Vision script: `scripts/see.py` (Gemma 4 via Ollama, model `gemma4:12b`)
- Both work offline, zero cloud cost.
