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
./scripts/start_backend.sh  # headless backend only (no window, nohup)
./scripts/stop.sh         # stop backend and unload models
```

### Headless backend (invisible, auto-start)

Run the backend with no app window and have it auto-start at login:

```bash
./scripts/install_backend_service.sh           # install launchd agent + start now
./scripts/install_backend_service.sh --remove  # uninstall
```

The agent (`ai.vbi.backend`) runs uvicorn directly — nothing visible in the
Dock or app switcher, auto-restarts on crash, survives reboots. Quick Access
and `http://127.0.0.1:8001` work exactly the same.

Optional install flags:
- `./scripts/install.sh --backend-only` (skip the macOS companion app)
- `./scripts/install.sh --skip-models` (skip model weights download)

## Optional: fine-tuned VBI Master model (1.5B MLX)

Adds the fine-tuned local model (~750 MB) for faster MLX-backend inference:

```bash
./scripts/install_vbi_master.sh   # downloads weights from GitHub release
./scripts/repair.sh               # auto-detects + warms everything
```

## Auto-repair

If anything breaks (backend down, model missing, cold model):

```bash
./scripts/doctor.sh    # read-only diagnostics
./scripts/repair.sh    # diagnose + auto-fix + smoke test
```

## Uninstall

```bash
./scripts/uninstall.sh              # interactive menu
./scripts/uninstall.sh --companion  # remove Quick Access companion only
./scripts/uninstall.sh --app        # remove app + backend (keeps data/weights)
./scripts/uninstall.sh --purge      # full cleanup (per-item confirmation)
```
