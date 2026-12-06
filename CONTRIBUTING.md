# Contributing

This is a personal local-first platform. Contributions are welcome but keep
the offline-first architecture intact.

## Ground rules

- **No cloud dependencies** in core paths — inference stays on Ollama/loopback.
- **No secrets** in commits — env vars or Keychain only.
- **No personal data** — no uploads, databases, outputs, model weights, or
  machine-specific paths in tracked files.
- **Pin dependencies** — `requirements.txt` is intentionally pinned.
- **Match existing style** — the backend is a pragmatic monolith
  (`app/server.py`); the companion is dependency-free AppKit/Carbon.

## Development setup

```bash
./scripts/install.sh          # .venv + pinned deps
./scripts/launch.sh           # backend on :8001
pytest                        # test suite (tests/)
```

macOS companion:

```bash
cd macos/VBIQuickAccess && swift build && swift test
```

## Pull requests

- One concern per PR.
- Include what you verified (commands run, endpoints hit).
- Do not commit generated artifacts (`outputs/`, `.build/`, `*.app`, `__pycache__/`).
- Do not rewrite git history or alter existing authorship.

## Reporting issues

Use GitHub Issues for bugs. For security issues, contact the owner privately
(see SECURITY.md).
