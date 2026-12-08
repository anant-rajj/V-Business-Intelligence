#!/usr/bin/env python3
"""Isolated MLX Z-Image-Turbo (4-bit) image generation worker.

Runs inside `.venv_image` as a short-lived subprocess so 100% of Metal/MLX
Unified Memory is released immediately when image generation finishes.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import sys
import time
from pathlib import Path

os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
import mlx.core as mx

DEFAULT_MODEL_REPO = "dissembill/mirror-z-image-turbo-mflux-4bit"


def main() -> int:
    parser = argparse.ArgumentParser(description="VBI MLX Image Worker")
    parser.add_argument("--jobs-json", required=True, help="Path to JSON file of image jobs")
    parser.add_argument("--model-path", default=DEFAULT_MODEL_REPO)
    parser.add_argument("--cache-limit-gb", type=float, default=8.0)
    args = parser.parse_args()

    jobs_path = Path(args.jobs_json)
    jobs = json.loads(jobs_path.read_text(encoding="utf-8"))
    if not isinstance(jobs, list) or not jobs:
        print(json.dumps({"ok": False, "error": "No image jobs provided", "results": []}))
        return 1

    mx.set_cache_limit(int(args.cache_limit_gb * 1024 * 1024 * 1024))

    from mflux.models.common.config.model_config import ModelConfig
    from mflux.models.z_image.variants.z_image import ZImage

    t0 = time.time()
    zimg = ZImage(
        model_path=args.model_path,
        model_config=ModelConfig.z_image_turbo(),
    )
    load_s = round(time.time() - t0, 2)

    results = []
    for job in jobs:
        prompt = str(job.get("prompt") or "").strip()
        output = Path(str(job.get("output") or "")).expanduser()
        width = int(job.get("width") or 768)
        height = int(job.get("height") or 512)
        steps = int(job.get("steps") or 8)
        seed = int(job["seed"]) if job.get("seed") is not None else random.randint(1, 2_147_483_647)

        if not prompt or not str(output):
            results.append({"ok": False, "error": "Missing prompt or output", "output": str(output)})
            continue

        output.parent.mkdir(parents=True, exist_ok=True)
        g0 = time.time()
        img = zimg.generate_image(
            seed=seed,
            prompt=prompt,
            num_inference_steps=steps,
            height=height,
            width=width,
        )
        img.save(path=str(output))
        results.append({
            "ok": True,
            "output": str(output),
            "prompt": prompt,
            "seed": seed,
            "width": width,
            "height": height,
            "steps": steps,
            "elapsed_s": round(time.time() - g0, 2),
        })

    print(json.dumps({"ok": True, "model": "z-image-turbo-4bit", "load_s": load_s, "results": results}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
