"""Lightweight local Apple Silicon MLX image generator for VBI (FLUX.2 Klein 4B 4-bit).

Coordinates with Ollama so the LLM and diffusion model never double-load in 24GB
Unified Memory: unloads active Ollama models if needed, runs `.venv_image` in a
one-shot subprocess, and frees 100% of Metal memory on exit.
"""
from __future__ import annotations

import json
import re
import subprocess
import tempfile
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from core.config import settings
from core.database import db
from inference.ollama_client import ollama_client

IMAGE_VENV_PYTHON = settings.BASE_DIR / ".venv_image" / "bin" / "python"
IMAGE_WORKER_SCRIPT = settings.BASE_DIR / "scripts" / "vbi_image_worker.py"
IMAGES_ROOT = Path.home() / "Documents" / "VBI" / "Images"

_IMAGE_REQUEST_RE = re.compile(
    r"\b(?:generate|create|make|draw|render|design|illustrate)\s+(?:me\s+)?(?:an?\s+)?"
    r"(?:image|picture|photo|photograph|illustration|artwork|poster|banner|cover\s+art|visual|diagram\s+image)\b"
    r"|\b(?:image|picture|photo|illustration)\s+(?:of|for|showing|depicting)\b",
    re.I,
)


def is_image_generator_available() -> bool:
    return IMAGE_VENV_PYTHON.exists() and IMAGE_WORKER_SCRIPT.exists()


def is_image_request(text: str) -> bool:
    """True when user explicitly asks to generate an image (and NOT a full PPT deck)."""
    t = (text or "").strip()
    if not t or len(t) < 6:
        return False
    # If they asked for a presentation/PPT, let the presentation engine handle both deck + images.
    if re.search(r"\b(?:powerpoint|pptx?|pprt|slide\s?deck|deck|presentation|slides?)\b", t, re.I):
        return False
    return bool(_IMAGE_REQUEST_RE.search(t))


def extract_image_prompt(text: str) -> str:
    t = (text or "").strip()
    t = re.sub(
        r"^(?:please\s+|can\s+you\s+|could\s+you\s+)?(?:generate|create|make|draw|render|design|illustrate)\s+(?:me\s+)?(?:an?\s+)?(?:image|picture|photo|photograph|illustration|artwork|poster|banner|visual)\s*(?:of|for|about|showing|depicting)?\s*",
        "",
        t,
        flags=re.I,
    )
    return t.strip(" .:-") or (text or "").strip()


def _slugify(text: str, max_len: int = 36) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "_", (text or "image").strip().lower()).strip("_")
    return (cleaned[:max_len] or "image").strip("_")


def _unload_ollama_if_loaded() -> None:
    """Free Ollama's ~9GB Unified Memory before launching MLX diffusion."""
    try:
        model = db.get_setting("active_model", settings.DEFAULT_MODEL)
        ollama_client.unload_model(model)
    except Exception:
        pass


def generate_images_batch(
    jobs: List[Dict[str, Any]],
    *,
    quantize: int = 4,
    timeout_s: int = 300,
) -> Dict[str, Any]:
    """Run one-shot MLX FLUX.2 Klein 4B generation for a batch of jobs."""
    if not is_image_generator_available():
        return {
            "ok": False,
            "error": "Local image generator (.venv_image) is not installed.",
            "results": [],
        }
    if not jobs:
        return {"ok": True, "model": "flux2-klein-4b-q4", "results": []}

    _unload_ollama_if_loaded()

    now = datetime.now()
    out_dir = IMAGES_ROOT / f"{now.year}" / f"{now.month:02d}"
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = now.strftime("%Y%m%d_%H%M%S")

    prepared: List[Dict[str, Any]] = []
    for idx, j in enumerate(jobs):
        prompt = str(j.get("prompt") or "").strip()
        if not prompt:
            continue
        out_path = Path(j["output"]).expanduser() if j.get("output") else (
            out_dir / f"{_slugify(prompt)}_{stamp}_{idx + 1}.png"
        )
        prepared.append({
            "prompt": prompt,
            "output": str(out_path),
            "width": int(j.get("width") or 768),
            "height": int(j.get("height") or 512),
            "steps": int(j.get("steps") or 8),
            "seed": j.get("seed"),
            "slide_index": j.get("slide_index"),
        })

    if not prepared:
        return {"ok": False, "error": "No valid image prompts provided.", "results": []}

    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as tf:
        json.dump(prepared, tf)
        jobs_file = Path(tf.name)

    try:
        proc = subprocess.run(
            [
                str(IMAGE_VENV_PYTHON),
                str(IMAGE_WORKER_SCRIPT),
                "--jobs-json",
                str(jobs_file),
                "--cache-limit-gb",
                "8",
            ],
            capture_output=True,
            text=True,
            timeout=timeout_s,
            check=False,
        )
    finally:
        try:
            jobs_file.unlink(missing_ok=True)
        except Exception:
            pass

    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "Image worker failed").strip()[-800:]
        return {"ok": False, "error": err, "results": []}

    # Parse last JSON line from stdout
    parsed: Dict[str, Any] = {}
    for line in reversed((proc.stdout or "").splitlines()):
        line = line.strip()
        if line.startswith("{") and line.endswith("}"):
            try:
                parsed = json.loads(line)
                break
            except json.JSONDecodeError:
                continue

    if not parsed.get("ok"):
        return {"ok": False, "error": parsed.get("error") or "Unknown image generation error", "results": []}

    # Attach slide_index & register files in VBI DB
    for job, res in zip(prepared, parsed.get("results") or []):
        if "slide_index" in job and job["slide_index"] is not None:
            res["slide_index"] = job["slide_index"]
        out_p = Path(res.get("output") or "")
        if res.get("ok") and out_p.exists():
            db.register_generated_file(
                file_id=str(uuid.uuid4()),
                title=job["prompt"][:70],
                file_type="png",
                module="image_gen",
                filepath=str(out_p),
                size_bytes=out_p.stat().st_size,
                validated=True,
            )
    return parsed


def generate_single_image(
    prompt: str,
    *,
    width: int = 768,
    height: int = 512,
    steps: int = 8,
    seed: Optional[int] = None,
    output: Optional[str] = None,
) -> Dict[str, Any]:
    res = generate_images_batch([{
        "prompt": prompt,
        "width": width,
        "height": height,
        "steps": steps,
        "seed": seed,
        "output": output,
    }])
    if not res.get("ok") or not res.get("results"):
        return {"ok": False, "error": res.get("error") or "Image generation failed"}
    first = dict(res["results"][0])
    first["model"] = res.get("model", "z-image-turbo-4bit")
    first["load_s"] = res.get("load_s", 0.0)
    return first
