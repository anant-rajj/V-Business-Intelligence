"""Hermes-style 5-Skill Pre-LLM Router & NEC Dec 9 Simulators + Rubric Auto-Grader."""
from typing import Any, Dict, List, Optional

from core.config import settings
from finance.calculator_tool import classify_formula_query, run_calculator_tool
from inference.engine_router import inference_router
from nec.workflow import _parse_json_safe
from retrieval.engine import retrieval_engine


HERMES_SKILLS = ("retrieve_nec", "calc", "finance_model", "slide_export", "red_team")


def route_hermes_skill(query: str) -> Dict[str, Any]:
    """Deterministic pre-LLM intent classifier selecting 1 of 5 Hermes skills."""
    q = query.lower()
    if any(k in q for k in ("calculate", "cac", "ltv", "payback", "gst", "runway", "nrr", "tam", "som", "break-even", "breakeven", "dilution")):
        fid = classify_formula_query(q)
        return {"skill": "calc", "args": {"formula_id": fid}, "confidence": 0.92}
    if any(k in q for k in ("excel", "p&l", "financial model", "12-month", "cashflow")):
        return {"skill": "finance_model", "args": {"months": 12}, "confidence": 0.9}
    if any(k in q for k in ("pptx", "slide", "deck", "pitch deck", "export")):
        return {"skill": "slide_export", "args": {"slides": 11}, "confidence": 0.88}
    if any(k in q for k in ("attack", "red team", "red-team", "critique", "weakness", "qa", "q&a", "hostile")):
        return {"skill": "red_team", "args": {"top_k": 4}, "confidence": 0.89}
    return {"skill": "retrieve_nec", "args": {"top_k": 5}, "confidence": 0.85}


def execute_hermes_skill(query: str, params: Optional[Dict[str, Any]] = None, model: Optional[str] = None) -> Dict[str, Any]:
    """Execute the routed Hermes skill deterministically or with RAG-grounded local inference."""
    route = route_hermes_skill(query)
    skill = route["skill"]
    args = params or {}

    if skill == "calc":
        fid = str(args.get("formula_id") or route["args"]["formula_id"])
        calc_inputs = {k: float(v) for k, v in args.items() if k != "formula_id"}
        result = run_calculator_tool(fid, calc_inputs)
        return {"route": route, "result": result}

    hits = retrieval_engine.search(query, top_k=int(args.get("top_k", 5)))
    citations = [{"filename": h["filename"], "page_number": h["page_number"], "score": h["score"]} for h in hits]
    ctx = "\n\n".join(f"[{h['filename']}, p.{h['page_number']}]\n{h['text']}" for h in hits)

    if skill == "retrieve_nec" and args.get("retrieval_only"):
        return {"route": route, "citations": citations, "hits": hits}

    sys_prompt = (
        "You are VBI NEC Red-Team Judge. Attack assumptions mercilessly and cite [filename, p.X]."
        if skill == "red_team"
        else "You are VBI NEC Grand Finale Coach. Cite [filename, p.X] and never invent metrics."
    )
    prompt = f"Verified Local Context:\n{ctx}\n\nRequest:\n{query}" if ctx else query
    res = inference_router.generate(
        prompt=prompt,
        backend=settings.DEFAULT_BACKEND,
        model=model or settings.DEFAULT_MODEL,
        system=sys_prompt,
        temperature=0.25,
        fallback_to_ollama=True,
    )
    return {
        "route": route,
        "citations": citations,
        "reply": res.get("response", ""),
        "model": res.get("model", model or settings.DEFAULT_MODEL),
        "tokens_per_sec": res.get("tokens_per_sec", 0.0),
    }


def run_nec_simulator(
    mode: str,
    topic: str,
    user_answer: str = "",
    model: Optional[str] = None,
) -> Dict[str, Any]:
    """Run timed NEC Dec 9 Finals simulators (quiz | gd | expo_qa)."""
    hits = retrieval_engine.search(f"IIT Bombay NEC {mode} {topic}", top_k=4)
    citations = [{"filename": h["filename"], "page_number": h["page_number"], "score": h["score"]} for h in hits]
    ctx = "\n\n".join(f"[{h['filename']}, p.{h['page_number']}]\n{h['text']}" for h in hits)

    prompts = {
        "quiz": (
            f"Generate 3 IIT Bombay NEC Finals-grade MCQs on '{topic}' (Indian startups, unit economics, or schemes) "
            f"with options A-D, exact correct answer, and 1-line rationale."
        ),
        "gd": (
            f"Run an NEC Finals Group Discussion (GD) round on '{topic}'. "
            f"User's turn: '{user_answer or 'Opening statement'}'. "
            "Provide: (1) Counter-speaker challenge, (2) Bridge & Build model response, (3) Score /10."
        ),
        "expo_qa": (
            f"Act as a tough IIT Bombay VC judge for Expo Connect / 60s pitch on '{topic}'. "
            f"Team's answer: '{user_answer or 'None yet'}'. "
            "Ask 2 killer follow-up Q&A questions on CAC/LTV/India regulation and give a Pivot-Answer model defense."
        ),
    }
    task_prompt = prompts.get(mode, prompts["expo_qa"])
    full_prompt = f"NEC Playbook Context:\n{ctx}\n\n{task_prompt}" if ctx else task_prompt
    res = inference_router.generate(
        prompt=full_prompt,
        backend=settings.DEFAULT_BACKEND,
        model=model or settings.DEFAULT_MODEL,
        system="You are an IIT Bombay E-Cell NEC Finals Simulator Coach. Be sharp, concise, and practical.",
        temperature=0.3,
        fallback_to_ollama=True,
    )
    return {
        "mode": mode,
        "topic": topic,
        "citations": citations,
        "output": res.get("response", ""),
        "model": res.get("model", model or settings.DEFAULT_MODEL),
        "tokens_per_sec": res.get("tokens_per_sec", 0.0),
    }


def grade_nec_submission(submission_text: str, track: str = "advanced", model: Optional[str] = None) -> Dict[str, Any]:
    """Audit and score a draft NEC deck/pitch/report against official NEC rubrics."""
    hits = retrieval_engine.search(f"NEC {track} track rubric evaluation criteria disqualification", top_k=5)
    citations = [{"filename": h["filename"], "page_number": h["page_number"], "score": h["score"]} for h in hits]
    ctx = "\n\n".join(f"[{h['filename']}, p.{h['page_number']}]\n{h['text']}" for h in hits)

    prompt = (
        f"NEC Track: {track}\n\nVerified Rubric Context:\n{ctx}\n\nDraft Submission:\n{submission_text}\n\n"
        'Return strict JSON with keys: "overall_score" (0-100), "pillar_scores" (dict), '
        '"missing_evidence" (list), "unverified_numbers" (list), "priority_fixes" (list).'
    )
    res = inference_router.generate(
        prompt=prompt,
        backend=settings.DEFAULT_BACKEND,
        model=model or settings.DEFAULT_MODEL,
        system="You are an IIT Bombay NEC Rubric Auditor. Return valid JSON only.",
        temperature=0.2,
        json_mode=True,
        fallback_to_ollama=True,
    )
    raw = res.get("response", "")
    fallback = {
        "overall_score": 0,
        "pillar_scores": {},
        "missing_evidence": ["Could not parse structured JSON cleanly"],
        "unverified_numbers": [],
        "priority_fixes": [raw[:300]],
    }
    return {
        "track": track,
        "citations": citations,
        "evaluation": _parse_json_safe(raw, fallback),
        "model": res.get("model", model or settings.DEFAULT_MODEL),
        "tokens_per_sec": res.get("tokens_per_sec", 0.0),
    }
