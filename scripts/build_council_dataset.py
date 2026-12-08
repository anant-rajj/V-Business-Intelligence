#!/usr/bin/env python3
"""Compile complete VBI Master Dataset (council distillations, PDFs, skills, auto_learned,
PowerPoint/MCP tool-use) into MLX LoRA train/valid sets and reindex the Knowledge Vault.
"""
from __future__ import annotations

import json
import random
import re
import sys
from pathlib import Path

import fitz

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from retrieval.engine import retrieval_engine

COUNCIL_DIR = BASE_DIR / "knowledge_library" / "council_distill"
AUTO_DIR = BASE_DIR / "knowledge_library" / "auto_learned"
BENCH_DIR = BASE_DIR / "knowledge_library" / "benchmark_corrections"
ENCYC_DIR = BASE_DIR / "knowledge_library" / "encyclopedia_pdfs"
SKILLS_DIR = BASE_DIR / "skills"
DISTILLED_DIR = BASE_DIR / "datasets" / "distilled_business"
OUT_DIR = BASE_DIR / "datasets" / "council_distill"

SYSTEM_PROMPT = (
    "You are V Business Intelligence (VBI) Warrior — an offline-first executive business strategist, "
    "startup architect, IIT Bombay NEC Grand Finale Coach, and world-class presentation designer. "
    "Lead with a verdict, label figures [FACT]/[BENCHMARK]/[ASSUMPTION], use exact INR/L/Cr math, "
    "use MCP/PowerPoint/calculator/vault tools when needed, and format answers with clean Markdown tables."
)

TOOL_AND_PPT_EXAMPLES: list[tuple[str, str]] = [
    (
        "Use PowerPoint MCP or VBI's presentation tool to build a 5-slide pitch deck on Indian EV battery swapping with a conversion funnel and table.",
        json.dumps({
            "tool": "make_presentation",
            "arguments": {
                "prompt": "5-slide powerpoint on Indian EV battery swapping unit economics with a fleet conversion funnel, competitor comparison table, and swap growth chart",
                "slide_count": 5,
            },
        }),
    ),
    (
        "List available MCP tools on the powerpoint-mcp server so we can inspect or edit a deck.",
        json.dumps({
            "tool": "mcp_list",
            "arguments": {"server_name": "powerpoint-mcp"},
        }),
    ),
    (
        "Create a new PowerPoint deck using the powerpoint-mcp server for a SaaS GTM review.",
        json.dumps({
            "tool": "mcp_call",
            "arguments": {
                "server_name": "powerpoint-mcp",
                "tool_name": "pptx_create_deck",
                "arguments": {"title": "SaaS GTM Review", "subtitle": "V Business Intelligence"},
            },
        }),
    ),
    (
        "Read the pitch-deck-editorial skill instructions before structuring an investor deck.",
        json.dumps({
            "tool": "read_skill",
            "arguments": {"skill_name": "pitch-deck-editorial"},
        }),
    ),
    (
        "Search the Knowledge Vault for IIT Bombay NEC Advanced Track judging criteria and scoring.",
        json.dumps({
            "tool": "vault_search",
            "arguments": {"query": "IIT Bombay NEC Advanced Track judging criteria scoring", "top_k": 4},
        }),
    ),
    (
        "Generate a minimalist editorial hero image for an Indian EV battery swapping pitch deck cover.",
        json.dumps({
            "tool": "generate_image",
            "arguments": {
                "prompt": "Minimalist editorial photograph of an Indian electric scooter battery swapping station at dusk, warm architectural lighting, clean composition, no text",
                "width": 768,
                "height": 576,
            },
        }),
    ),
    (
        "Read the powerpoint-visual-mastery skill before designing a high-impact investor presentation.",
        json.dumps({
            "tool": "read_skill",
            "arguments": {"skill_name": "powerpoint-visual-mastery"},
        }),
    ),
    (
        "Read the visual-image-generation skill to check VBI's offline MLX image rules and prompt format.",
        json.dumps({
            "tool": "read_skill",
            "arguments": {"skill_name": "visual-image-generation"},
        }),
    ),
]


def _extract_pairs_from_md(path: Path) -> list[dict]:
    text = path.read_text(encoding="utf-8", errors="ignore")
    pairs: list[dict] = []
    blocks = re.split(r"(?m)^(?:#{2,3}\s*)?(?:Pair\s+\d+:|Q\d+\s*[—:-])", text)
    if len(blocks) > 1:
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
                    {"role": "assistant", "content": body[:3600]},
                ]
            })
    elif len(text.strip()) >= 200:
        # Full skill or auto-learned markdown document
        heading = next((ln.lstrip("# ").strip() for ln in text.splitlines() if ln.strip()), path.stem)
        pairs.append({
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": f"Apply VBI knowledge from '{heading}' ({path.parent.name}/{path.name}) with actionable structure."},
                {"role": "assistant", "content": text.strip()[:3600]},
            ]
        })
    return pairs


def _extract_pairs_from_pdf(pdf_path: Path, max_chunks: int = 18) -> list[dict]:
    pairs: list[dict] = []
    try:
        doc = fitz.open(str(pdf_path))
    except Exception:
        return pairs
    step = max(1, len(doc) // max_chunks)
    for page_idx in range(0, len(doc), step):
        if len(pairs) >= max_chunks:
            break
        txt = (doc[page_idx].get_text("text") or "").strip()
        if len(txt) < 250:
            continue
        first_line = next((ln.strip() for ln in txt.splitlines() if len(ln.strip()) > 12), pdf_path.stem)
        pairs.append({
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": f"Synthesize VBI insights from {pdf_path.name} (p.{page_idx + 1}) on: {first_line[:120]}"},
                {"role": "assistant", "content": txt[:3200]},
            ]
        })
    doc.close()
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

    for folder in (COUNCIL_DIR, AUTO_DIR, BENCH_DIR):
        if folder.exists():
            for mp in sorted(folder.glob("*.md")):
                records.extend(_extract_pairs_from_md(mp))

    for sp in sorted(SKILLS_DIR.glob("*/SKILL.md")):
        records.extend(_extract_pairs_from_md(sp))

    for pdf_p in sorted(list((BASE_DIR / "knowledge_library").glob("*.pdf")) + list(ENCYC_DIR.glob("*.pdf"))):
        records.extend(_extract_pairs_from_pdf(pdf_p, max_chunks=15))

    for u_q, a_json in TOOL_AND_PPT_EXAMPLES:
        records.append({
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": u_q},
                {"role": "assistant", "content": a_json},
            ]
        })

    random.seed(42)
    random.shuffle(records)
    split = max(1, int(len(records) * 0.88))
    train_recs = records[:split]
    valid_recs = records[split:] or records[-2:]

    (OUT_DIR / "train.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in train_recs) + "\n", encoding="utf-8"
    )
    (OUT_DIR / "valid.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in valid_recs) + "\n", encoding="utf-8"
    )
    print(f"Compiled {len(records)} records -> train={len(train_recs)}, valid={len(valid_recs)} in {OUT_DIR}")

    for label, dpath in [
        ("council_distill", COUNCIL_DIR),
        ("auto_learned", AUTO_DIR),
        ("benchmark_corrections", BENCH_DIR),
        ("encyclopedia_pdfs", ENCYC_DIR),
        ("skills", SKILLS_DIR),
    ]:
        if dpath.exists():
            res = retrieval_engine.index_directory(dpath, default_category=label)
            print(f"Vault indexed [{label}]:", res)

    res = retrieval_engine.index_directory(BASE_DIR / "knowledge_library", default_category="nec_guides")
    print("Vault indexed [knowledge_library root]:", res)


if __name__ == "__main__":
    main()
