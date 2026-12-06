# Backend Integration

Quick Access and the studio UI are thin clients of the FastAPI backend.

## Endpoints used by Quick Access

| Endpoint | Purpose |
|---|---|
| `GET /api/ping` | Fast health check (companion startup probe) |
| `POST /api/v1/quick-access/run` | `{prompt, mode}` → `{request_id, answer, citations, elapsed_ms, model, title}`; delegates to ask_v / council / agent |

Client config: `vbi.backendURL` in `defaults` (bundle `com.vbi.quickaccess`),
default `http://127.0.0.1:8001`.

## Key backend surfaces

- `POST /api/ask` (chat), `/api/council/run`, agent loop — core inference
- `POST /api/presentations/intelligence` — V2 deck engine
  `{prompt, template_path?, editing_scope?, render_engine, slide_count}`
- `POST /api/pitch/generate-with-mode` — render an existing deck_spec via
  `powerpoint_mcp` or `python_pptx`
- `POST /api/deck/html`, `/api/universe/*` — studio deck operations
- `GET /api/status`, `/api/models` — health/model inventory

## Contracts

- All endpoints are loopback-only; no auth is required or expected.
- Long-running deck generation is synchronous — clients should allow minutes.
- `render_engine`: `python_pptx` (offline, default-safe) vs `powerpoint_mcp`
  (requires PowerPoint.app + permissions; raises `PowerPointMCPError` → HTTP 503).
