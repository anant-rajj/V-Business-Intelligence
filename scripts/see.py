#!/usr/bin/env python3
"""See any image through local Gemma 4 vision.

Usage:
  .venv/bin/python scripts/see.py <image_path> [question]
  .venv/bin/python scripts/see.py --screen [question]   # capture screen first

Prints Gemma's description/answer as text — real visual understanding
routed through the backend model, no cloud needed.
"""
import base64
import json
import subprocess
import sys
import urllib.request
from pathlib import Path

MODEL = "vbi-coach-gemma:latest"  # shares weights with app — never loads a 2nd model
OLLAMA = "http://127.0.0.1:11434/api/chat"


def capture_screen(path="/tmp/vbi_see.png"):
    subprocess.run(["screencapture", "-x", path], check=True)
    return path


def describe(image_path: str, question: str) -> str:
    b64 = base64.b64encode(Path(image_path).read_bytes()).decode()
    payload = {
        "model": MODEL,
        "stream": False,
        "messages": [{
            "role": "user",
            "content": question,
            "images": [b64],
        }],
        "options": {"temperature": 0.2, "num_ctx": 4096},
    }
    req = urllib.request.Request(
        OLLAMA, data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=600) as r:
        return json.load(r)["message"]["content"]


def main():
    args = sys.argv[1:]
    if not args:
        print(__doc__)
        sys.exit(1)
    if args[0] == "--screen":
        img = capture_screen()
        q = args[1] if len(args) > 1 else "Describe everything visible on this screen in detail."
    else:
        img = args[0]
        q = args[1] if len(args) > 1 else "Describe this image in detail."
    print(f"[see] {img} -> {MODEL}")
    print(describe(img, q))


if __name__ == "__main__":
    main()
