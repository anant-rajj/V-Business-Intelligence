#!/usr/bin/env python3
"""VBI Continuous Distillation Trainer — generates thousands of Q/A pairs for the local model.

Self-instruct loop: samples knowledge_library docs -> Gemma generates realistic questions
-> Gemma answers in the correct VBI mode style (coach / chat / agent-protocol) -> pairs are
validated and appended to datasets/distilled_business/*.jsonl (LoRA-ready chat format) AND
a markdown flashcard doc is written to knowledge_library/distilled/ for immediate RAG use.

Runs until stopped (Ctrl+C) or MAX_PAIRS reached. Resumable via progress file.

Usage:
    .venv/bin/python scripts/distill_trainer.py [--pairs 2000] [--batch 10] [--model vbi-coach-gemma:latest]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
import time
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from core.config import settings
from core.resource_manager import apply_offline_environment, apply_ollama_environment, resource_manager
from inference.ollama_client import ollama_client
from retrieval.engine import retrieval_engine

KNOWLEDGE_DIR = settings.KNOWLEDGE_LIBRARY_DIR
OUT_DIR = BASE_DIR / "datasets" / "distilled_business"
VAULT_DIR = KNOWLEDGE_DIR / "distilled"
PROGRESS_FILE = OUT_DIR / "progress.json"

COACH_SYSTEM = (
    "You are V Business Intelligence (VBI), an offline-first executive business strategist, startup architect, "
    "and IIT Bombay NEC competition coach. Give structured, quantified answers with Indian market context, "
    "named frameworks, concrete numbers, and a clear next action. Cite sources as [filename, p.X] when given."
)
CHAT_SYSTEM = (
    "You are a helpful, sharp assistant running locally on the user's Mac. "
    "Answer directly and naturally like a normal LLM chat: concise unless depth is needed, markdown ok, "
    "admit uncertainty, no forced business framing."
)
AGENT_SYSTEM = (
    "You are VBI Agent with deterministic tools (calc formulas, vault_search). "
    "For this training example, produce the JSON tool-call or final answer a perfect agent would emit."
)

MODE_SYSTEMS = {"coach": COACH_SYSTEM, "chat": CHAT_SYSTEM, "agent": AGENT_SYSTEM}
MODE_WEIGHTS = {"coach": 0.5, "chat": 0.25, "agent": 0.25}

PERSONAS = [
    "an NEC finalist preparing a case-battle answer",
    "a first-time founder validating a startup idea",
    "a student founder preparing a pitch deck for judges",
    "a founder negotiating a term sheet with an Indian angel investor",
    "an E-Cell core team member assigning tasks before a deadline",
    "a founder doing financial projections for a business plan competition",
    "a judge reviewing a mediocre pitch and looking for weaknesses",
    "a founder comparing two go-to-market strategies",
    "an entrepreneur entering an adjacent industry from a legacy business",
    "a founder preparing for Q&A defense after a pitch",
]


def _load_progress() -> dict:
    if PROGRESS_FILE.exists():
        try:
            return json.loads(PROGRESS_FILE.read_text())
        except Exception:
            pass
    return {"pairs_written": 0, "docs_used": [], "last_run": None}


def _save_progress(p: dict) -> None:
    PROGRESS_FILE.parent.mkdir(parents=True, exist_ok=True)
    PROGRESS_FILE.write_text(json.dumps(p, indent=2))


def _iter_knowledge_chunks(max_chunks: int = 400) -> list[dict]:
    """Sample knowledge docs into ~1400-char retrievable chunks."""
    docs = []
    for path in sorted(KNOWLEDGE_DIR.rglob("*")):
        if path.suffix.lower() not in {".md", ".txt"} or "distilled" in path.parts:
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        if len(text) < 800:
            continue
        # split into ~1200-char chunks at paragraph boundaries
        paras = [p.strip() for p in text.split("\n\n") if len(p.strip()) > 120]
        buf, chunks = "", []
        for p in paras:
            if len(buf) + len(p) > 1400 and buf:
                chunks.append(buf)
                buf = p
            else:
                buf = f"{buf}\n\n{p}" if buf else p
        if buf:
            chunks.append(buf)
        for i, c in enumerate(chunks[:6]):  # cap per doc
            docs.append({"source": path.name, "chunk_id": f"{path.stem}_{i}", "text": c[:1400]})
    random.shuffle(docs)
    return docs[:max_chunks]


def _app_closed() -> bool:
    """True when the GUI app signalled closed — distill sleeps until reopened."""
    try:
        import urllib.request
        from core.database import db
        return db.get_setting("app_open", "1") == "0"
    except Exception:
        return False


def _app_busy() -> bool:
    """True while the VBI app is running an inference workload — distill must yield."""
    try:
        import urllib.request
        with urllib.request.urlopen("http://127.0.0.1:8001/api/status", timeout=8) as r:
            wl = json.load(r).get("system", {}).get("active_workload")
            return bool(wl)
    except Exception:
        return False  # app down → don't block training


def _gen(prompt: str, system: str, model: str, json_mode: bool = False, temperature: float = 0.7,
         max_tokens: int = 700) -> str:
    # Yield to the interactive app: wait while it holds an inference workload,
    # and sleep entirely while the app window is closed.
    for _ in range(240):
        if _app_closed():
            time.sleep(60)
            continue
        if not _app_busy():
            break
        time.sleep(15)
    res = ollama_client.generate(
        prompt=prompt, model=model, system=system, temperature=temperature,
        num_ctx=4096, json_mode=json_mode, max_tokens=max_tokens,
    )
    return (res.get("response") or "").strip()


def _valid_answer(text: str, min_len: int = 120) -> bool:
    return len(text) >= min_len and not text.lower().startswith(("i cannot", "i'm sorry", "as an ai"))


def generate_batch(model: str, batch: int) -> list[dict]:
    "Generate `batch` validated Q/A pairs across modes."""
    chunks = _iter_knowledge_chunks()
    pairs = []
    attempts = 0
    while len(pairs) < batch and attempts < batch * 4 and chunks:
        attempts += 1
        chunk = random.choice(chunks)
        persona = random.choice(PERSONAS)
        mode = random.choices(list(MODE_WEIGHTS), weights=list(MODE_WEIGHTS.values()))[0]
        system = MODE_SYSTEMS[mode]

        # Step 1: generate a realistic user question grounded in the chunk
        q_prompt = (
            f"You are simulating a real user of a business-intelligence app.\n"
            f"USER PERSONA: {persona}\n\n"
            f"KNOWLEDGE EXCERPT (from {chunk['source']}):\n{chunk['text']}\n\n"
            f"Write ONE realistic message this user would send the assistant about this material. "
            f"It must be a genuine question or task request (not 'summarize this'), specific enough "
            f"to need a substantive answer, max 60 words. Output ONLY the user's message, no preamble."
        )
        question = _gen(q_prompt, "You generate realistic user prompts for training data.", model, temperature=0.9, max_tokens=150)
        if not question or len(question) < 15 or len(question) > 700:
            continue

        # Step 2: answer in the target mode style, grounded in the chunk
        a_prompt = (
            f"{question}\n\n"
            f"Relevant knowledge excerpt:\n{chunk['text']}\n\n"
            f"(source: {chunk['source']})"
        )
        answer = _gen(a_prompt, system, model, temperature=0.4 if mode != "agent" else 0.2, max_tokens=700)
        if mode == "agent":
            # agent answers must be valid JSON tool protocol or answer object
            try:
                obj = json.loads(answer[answer.find("{"):answer.rfind("}") + 1])
                if not isinstance(obj, dict) or not ("tool" in obj or "answer" in obj):
                    continue
            except Exception:
                continue
        if not _valid_answer(answer):
            continue

        pairs.append({
            "mode": mode,
            "source_doc": chunk["source"],
            "persona": persona,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": question},
                {"role": "assistant", "content": answer},
            ],
            "created": datetime.now().isoformat(timespec="seconds"),
        })
        print(f"  [{len(pairs)}/{batch}] {mode} | {chunk['source'][:40]} | Q: {question[:70]}", flush=True)
    return pairs


def append_pairs(pairs: list[dict]) -> None:
    if not pairs:
        return
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    day = datetime.now().strftime("%Y%m%d")
    path = OUT_DIR / f"distilled_{day}.jsonl"
    with path.open("a", encoding="utf-8") as f:
        for p in pairs:
            f.write(json.dumps({"messages": p["messages"], "mode": p["mode"], "source": p["source_doc"]}, ensure_ascii=False) + "\n")


def write_vault_flashcards(pairs: list[dict]) -> None:
    "Also write accepted pairs as a searchable vault doc (immediate RAG benefit)."""
    if not pairs:
        return
    VAULT_DIR.mkdir(parents=True, exist_ok=True)
    day = datetime.now().strftime("%Y%m%d")
    path = VAULT_DIR / f"flashcards_{day}.md"
    lines = [f"# Distilled Q&A Flashcards — {day}", ""]
    for i, p in enumerate(pairs, 1):
        q = p["messages"][1]["content"]
        a = p["messages"][2]["content"]
        lines.append(f"## Q{i} ({p['mode']}) — {p['source_doc']}")
        lines.append(f"**Q:** {q}\n")
        lines.append(f"**A:** {a}\n")
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pairs", type=int, default=2000, help="total pairs target")
    ap.add_argument("--batch", type=int, default=8, help="pairs per generation round")
    ap.add_argument("--model", type=str, default="vbi-coach-gemma:latest")
    ap.add_argument("--sleep", type=int, default=5, help="seconds between rounds")
    args = ap.parse_args()

    apply_offline_environment()
    apply_ollama_environment()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    VAULT_DIR.mkdir(parents=True, exist_ok=True)

    progress = _load_progress()
    total = progress["pairs_written"]
    print(f"[distill] starting — already have {total} pairs, target {args.pairs}, model={args.model}", flush=True)

    round_no = 0
    while total < args.pairs:
        round_no += 1
        ok, msg = resource_manager.check_can_run(required_free_gb=2.0)
        if not ok:
            print(f"[distill] resource guard: {msg} — sleeping 120s", flush=True)
            time.sleep(120)
            continue
        try:
            pairs = generate_batch(args.model, min(args.batch, args.pairs - total))
        except Exception as exc:
            print(f"[distill] round {round_no} error: {exc} — retrying in 60s", flush=True)
            time.sleep(60)
            continue
        if pairs:
            append_pairs(pairs)
            write_vault_flashcards(pairs)
            total += len(pairs)
            progress["pairs_written"] = total
            progress["last_run"] = datetime.now().isoformat(timespec="seconds")
            progress.setdefault("docs_used", [])
            for p in pairs:
                if p["source_doc"] not in progress["docs_used"]:
                    progress["docs_used"].append(p["source_doc"])
            _save_progress(progress)
            print(f"[distill] round {round_no}: +{len(pairs)} pairs (total {total}/{args.pairs})", flush=True)
            # index the new flashcard doc into RAG immediately
            try:
                retrieval_engine.index_directory(VAULT_DIR)
            except Exception as exc:
                print(f"[distill] vault index warn: {exc}", flush=True)
        else:
            print(f"[distill] round {round_no}: no valid pairs generated, retrying", flush=True)
        time.sleep(args.sleep)

    print(f"[distill] DONE — {total} pairs written to {OUT_DIR}", flush=True)


if __name__ == "__main__":
    main()
