# Troubleshooting

## Quick Access installed but answers never arrive

1. `./scripts/doctor.sh` — shows which component failed.
2. Backend down? `./scripts/start_backend.sh`, or check `~/Library/Logs/vbi-backend.log`.
3. Ollama down? `ollama serve` or `brew services start ollama`.
4. Model missing? `./scripts/install_model.sh`.
5. Check the app's backend URL: `defaults read com.vbi.quickaccess vbi.backendURL` → should be `http://127.0.0.1:8001`.

## ⌘⇧K does nothing

- Another app may own the shortcut — use menu bar → **Change Shortcut**.
- App not running? Launch `VBIQuickAccess.app` or re-enable **Launch at Login** in the menu.

## Typing leaks into the foreground app

The app must run as the bundled `.app` (not the bare SwiftPM binary).
Rebuild via `./scripts/setup.sh` and launch `VBIQuickAccess.app`.

## Apple Notes note never appears

- First save may need **Automation** permission for Notes — approve the prompt once.
- The `.md`/`.html` files always save regardless; check `~/Documents/VBI/QuickAccess/`.

## Model pulls are slow / fail

- `gemma4:12b` is ~8 GB — ensure 20 GB free disk and stable network.
- `ollama pull` resumes interrupted downloads; re-run `install_model.sh`.

## Backend port conflict

Something else on 8001? `lsof -i :8001`. The backend binds `127.0.0.1:8001` only.

## Full diagnostics

```bash
./scripts/doctor.sh                  # everything, read-only
./scripts/verify_installation.sh     # pass/fail per component
curl http://127.0.0.1:8001/api/ping  # backend alive?
curl http://127.0.0.1:11434/api/tags # ollama alive?
ollama list                          # models present?
```
