# V Business Intelligence (VBI)

## Install

```bash
git clone https://github.com/anant-rajj/V-Business-Intelligence.git
cd V-Business-Intelligence

./scripts/install.sh
./scripts/doctor.sh
./scripts/launch.sh
```

Other launch/stop commands:

```bash
./scripts/launch_vbi.sh   # daemonized backend + web UI
./scripts/stop.sh         # stop backend and unload models
```

Optional install flags:
- `./scripts/install.sh --backend-only` (skip the macOS companion app)
- `./scripts/install.sh --skip-models` (skip model weights download)

## Uninstall

```bash
./scripts/uninstall.sh              # interactive menu
./scripts/uninstall.sh --companion  # remove Quick Access companion only
./scripts/uninstall.sh --app        # remove app + backend (keeps data/weights)
./scripts/uninstall.sh --purge      # full cleanup (per-item confirmation)
```
