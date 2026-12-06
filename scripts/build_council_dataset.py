#!/usr/bin/env python3
"""Compile browser-council distillations + existing distilled JSONL into MLX LoRA train/valid sets
and reindex the local Knowledge Vault (ChromaDB + BM25).
"""
from __future__ import annotations

import json
import random
import re
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from retrieval.engine import retrieval_engine

COUNCIL_DIR = BASE_DIR / "knowledge_library" / "council_distill"
DISTILLED_DIR = BASE_DIR / "datasets" / "distilled_business"
OUT_DIR = BASE_DIR / "datasets" / "council_distill"

SYSTEM_PROMPT = (
    "You are V Business Intelligence (VBI) Warrior — an offline-first executive business strategist, "
    "startup architect, IIT Bombay NEC Grand Finale Coach, and world-class presentation designer. "
    "Lead with a verdict, label figures [FACT]/[BENCHMARK]/[ASSUMPTION], use exact INR/L/Cr math, "
    "and format answers with clean Markdown tables and actionable structure."
)


def _extract_pairs_from_md(path: Path) -> list[dict]:
    text = path.read_text(encoding="utf-8", errors="ignore")
    pairs: list[dict] = []
    # Split on Pair N: / QN — / ### QN
    blocks = re.split(r"(?m)^(?:#{2,3}\s*)?(?:Pair\s+\d+:|Q\d+\s*[—:-])", text)
    for blk in blocks[1:]:
        blk = blk.strip()
        if len(blk) < 120:
            continue
        lines = blk.splitlines()
        title = lines[0].strip()
        body = "\n".join(lines[1:]).strip()
        if len(body) < 80:
            continue
        pairs.append({
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": f"Provide a complete VBI executive analysis for: {title}"},
                {"role": "assistant", "content": body[:4000]},
            ]
        })
    return pairs


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    records: list[dict] = []

    for jp in sorted(DISTILLED_DIR.glob("*.jsonl")):
        for line in jp.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
                if "messages" in obj and isinstance(obj["messages"], list):
                    msgs = list(obj["messages"])
                    if msgs and msgs[0].get("role") == "system":
                        msgs[0] = {"role": "system", "content": SYSTEM_PROMPT}
                    records.append({"messages": msgs})
            except json.JSONDecodeError:
                continue

    for mp in sorted(COUNCIL_DIR.glob("*.md")):
        records.extend(_extract_pairs_from_md(mp))

    random.seed(42)
    random.shuffle(records)
    split = max(1, int(len(records) * 0.85))
    train_recs = records[:split]
    valid_recs = records[split:] or records[-2:]

    (OUT_DIR / "train.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in train_recs) + "\n", encoding="utf-8"
    )
    (OUT_DIR / "valid.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in valid_recs) + "\n", encoding="utf-8"
    )
    print(f"Compiled {len(records)} records -> train={len(train_recs)}, valid={len(valid_recs)} in {OUT_DIR}")

    idx_res = retrieval_engine.index_directory(COUNCIL_DIR, default_category="council_distill")
    print("Knowledge Vault reindexed:", idx_res)


if __name__ == "__main__":
    main()
