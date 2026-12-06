# Security

## Reporting

This is a local-first personal platform, not a hosted service. If you find a
security issue, open a private channel with the repository owner — do not
file public issues containing exploit details.

## Threat model

VBI is designed to run entirely on loopback. The realistic threats are
local: malicious documents fed into the RAG pipeline, prompt injection via
uploaded files, and accidental exposure of local data if the repo or outputs
are shared.

## What the code does

- **No cloud LLM calls** in core paths — inference goes to `127.0.0.1:11434` (Ollama). `VBI_OFFLINE_MODE=true` and HF offline flags are set by `scripts/launch.sh`.
- **No telemetry** — no analytics, crash reporting, or usage beacons.
- **API binds loopback only** — `127.0.0.1:8001` / `127.0.0.1:11434`.
- **Prompt-injection surface** — retrieved documents and user uploads are
  treated as data; system prompts separate instructions from content. This is
  best-effort for a local tool — do not feed untrusted documents to agent mode.
- **File outputs** — decks, markdown, exports land in `outputs/` and
  `~/Documents/VBI/`; they are local files, not published anywhere.
- **Secrets** — none are required. If you add API keys for optional features,
  keep them in env vars / macOS Keychain, never in tracked files.

## Quick Access companion specifics

- Input is captured **only** while the hidden session is armed by the global
  shortcut. There is no global keyboard hook and no keylogger.
- The hidden panel is a borderless transparent `NSPanel`; it cannot be seen or
  clicked (`ignoresMouseEvents`, parked off-screen).
- Focus is restored to the previously frontmost app on submit/cancel; switching
  apps mid-session disarms capture.
- Logs contain event counts and keycodes only — never prompt text, answers, or
  clipboard contents.
- AppleScript automation of Notes is used only for note creation in the VBI folder.

## Repository hygiene

- `.gitignore` excludes venvs, databases, logs, outputs, model weights/caches,
  personal uploads, PDF knowledge dumps, build artifacts, and `*.app` bundles.
- Vendored third-party skill repos under `skills/vendor/` are not tracked.
- Before any release: re-run a secret scan over tracked files **and** history.

## Dependency notes

- Python deps are pinned in `requirements.txt`.
- Swift companion has zero third-party dependencies (pure AppKit/Carbon).
- `third_party/airllm` is vendored upstream code — review before modifying.
