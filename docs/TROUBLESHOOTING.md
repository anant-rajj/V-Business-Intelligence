# Troubleshooting

## Backend won't start / port in use

```bash
lsof -i :8001                 # who owns the port
curl http://127.0.0.1:8001/api/ping
```

Always launch via `scripts/launch.sh` (sets offline env + resource guards),
not bare uvicorn.

## `/api/ping` vs `/api/status`

`/api/status` gathers live stats (~3 s) — too slow for probes. Use `/api/ping`
for health checks (gui.py and the companion both do).

## Model won't load / OOM

- `ollama ps` — check what's resident; `ollama stop <model>` to unload.
- Resource manager allows one loaded model; council stages have capped
  `max_tokens` (1100/900/800).
- 16 GB Macs: expect slower generation; close memory-heavy apps.

## JSON generation fails (501 / structured output)

The MLX Ollama runner rejects `format:"json"`. `_llm_json` already retries
without it — if you see this elsewhere, drop `json_mode=True` and parse the
JSON object from plain text (`_extract_json`).

## Quick Access: typing leaks into another app

Run the **bundled** `VBIQuickAccess.app`, not the bare `.build` binary —
macOS won't activate a faceless executable, so keystrokes stay with the
frontmost app. Rebuild via `macos/VBIQuickAccess/scripts/setup.sh`.

## Quick Access: no blue dot / hotkey dead

- Menu-bar icons may hide behind the notch `>` chevron.
- Re-record shortcut: menu → Change Shortcut.
- Launch at Login toggle writes `~/Library/LaunchAgents/com.vbi.quickaccess.plist`.

## Apple Notes note missing

Check Automation permission (System Settings → Privacy → Automation → Notes).
`.md`/`.html` still save to `~/Documents/VBI/QuickAccess/yyyy/MM/` regardless.

## Deck generation fails

- `python_pptx` engine is the safe default; `powerpoint_mcp` needs
  PowerPoint.app + macOS permissions (`ppt_mcp_client.check_powerpoint_permissions`).
- Long decks = many sequential LLM calls — expect minutes, not seconds.

## Full diagnostics

```bash
./scripts/doctor.sh                            # companion env
./macos/VBIQuickAccess/scripts/verify_installation.sh
curl http://127.0.0.1:8001/api/ping
curl http://127.0.0.1:11434/api/tags
ollama list
```
