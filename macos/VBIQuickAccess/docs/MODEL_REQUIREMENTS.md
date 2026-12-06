# Model Requirements

Quick Access does not pick models — it uses whatever the VBI backend is
configured with. The working configuration today:

| Item | Value |
|---|---|
| Runtime | Ollama (`http://127.0.0.1:11434`) |
| Base weights | `gemma4:12b` (~7.7 GB, from ollama.com registry) |
| VBI model | `vbi-coach-gemma:latest` — `FROM gemma4:12b` + VBI system prompt + sampling params |
| Modelfile | `config/vbi-coach-gemma.Modelfile` |
| Backend setting | `active_model` in the backend DB (default `vbi-coach-gemma:latest`) |

## Hardware

- Apple Silicon required (Ollama GPU path); Intel Macs fall back to CPU — not supported/recommended
- 16 GB unified memory minimum; 24 GB recommended
- ~8 GB disk for weights (base + derived model share blobs)
- Generation takes ~30–90 s per response on this class of hardware — that is normal

## Offline / air-gapped installs

`ollama pull` needs network once. For offline machines:

```bash
ollama pull gemma4:12b          # on a connected Mac
# copy ~/.ollama/models to the target, or:
ollama create vbi-coach-gemma -f config/vbi-coach-gemma.Modelfile
```

The backend itself is designed to run fully offline
(`VBI_OFFLINE_MODE=true`, HF offline flags set by `scripts/launch.sh`).

## Changing models

Do **not** silently substitute another model — the backend's retrieval,
prompts and agent routing are tuned for this configuration. If you must
change it, update the backend's `active_model` setting and this repo's
`config/model.example.json` together.
