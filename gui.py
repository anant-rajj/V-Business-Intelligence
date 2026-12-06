#!/Users/anantraj/Desktop/NECCC/V-Business-Intelligence/.venv/bin/python
"""VBI GUI — native macOS window for V Business Intelligence.

Opens the VBI web UI inside a native WKWebView window (no browser chrome).
Auto-starts the local server on 127.0.0.1:8001 if it isn't already running.
Shares the same backend/database/knowledge as the CLI and web UI.

Usage:
    python gui.py [--url http://127.0.0.1:8001] [--no-server]
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

REPO_DIR = Path(__file__).resolve().parent
DEFAULT_URL = "http://127.0.0.1:8001"
LOG_DIR = REPO_DIR / "logs"

SERVER_ENV = {
    "VBI_OFFLINE_MODE": "true",
    "HF_HUB_OFFLINE": "1",
    "TRANSFORMERS_OFFLINE": "1",
    "HF_DATASETS_OFFLINE": "1",
    "ANONYMIZED_TELEMETRY": "False",
    "CHROMA_TELEMETRY": "False",
    "OLLAMA_FLASH_ATTENTION": "1",
    "OLLAMA_KV_CACHE_TYPE": "q8_0",
    "OLLAMA_KEEP_ALIVE": "5m",
}


def server_up(url: str) -> bool:
    try:
        with urllib.request.urlopen(url.rstrip("/") + "/api/ping", timeout=10) as r:
            return r.status == 200
    except Exception:
        return False


def start_server(port: int) -> subprocess.Popen:
    LOG_DIR.mkdir(exist_ok=True)
    log = open(LOG_DIR / "server.log", "ab")
    env = dict(os.environ, **SERVER_ENV)
    proc = subprocess.Popen(
        [str(REPO_DIR / ".venv/bin/uvicorn"), "app.server:app",
         "--host", "127.0.0.1", "--port", str(port)],
        cwd=REPO_DIR, env=env,
        stdout=log, stderr=subprocess.STDOUT,
        start_new_session=True,
    )
    return proc


def wait_for_server(url: str, timeout: float = 60.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if server_up(url):
            return True
        time.sleep(0.5)
    return False


def main() -> int:
    ap = argparse.ArgumentParser(description="VBI native GUI")
    ap.add_argument("--url", default=DEFAULT_URL)
    ap.add_argument("--no-server", action="store_true",
                    help="Don't auto-start the server; assume it is running")
    args = ap.parse_args()

    url = args.url.rstrip("/")
    proc: subprocess.Popen | None = None

    if not server_up(url):
        if args.no_server:
            print(f"error: VBI server not reachable at {url}", file=sys.stderr)
            return 1
        from urllib.parse import urlparse
        port = urlparse(url).port or 8001
        print(f"Starting VBI server on {url} ...")
        proc = start_server(port)
        if not wait_for_server(url):
            print("error: server did not come up; see logs/server.log", file=sys.stderr)
            return 1
        print("Server ready.")

    try:
        import webview  # pywebview
    except ImportError:
        print("pywebview not installed — falling back to default browser.", file=sys.stderr)
        os.system(f'open "{url}"')
        return 0

    window = webview.create_window(
        "V Business Intelligence",
        url,
        width=1440,
        height=900,
        min_size=(1024, 640),
    )

    def _post(path: str, payload: dict) -> None:
        try:
            req = urllib.request.Request(
                url.rstrip("/") + path,
                data=json.dumps(payload).encode(),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            urllib.request.urlopen(req, timeout=5)
        except Exception:
            pass

    _post("/api/system/presence", {"state": "open"})
    try:
        webview.start(gui="cocoa", debug=False)
    finally:
        # App closed: tell background jobs to sleep and free the model from RAM.
        _post("/api/system/presence", {"state": "closed"})
        _post("/api/models/unload", {})
        # Keep the server running after the window closes (it's a service).
        if proc is not None:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
