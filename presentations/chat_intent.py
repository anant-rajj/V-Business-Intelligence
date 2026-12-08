"""Central chat-side routing for presentation requests.

Detects create AND edit intents for PowerPoint decks in ANY VBI chat surface
(/api/ask, /api/ask/stream, /api/v1/quick-access/run) and routes them to the
Presentation Intelligence Engine — never letting the chat model improvise an
outline. Also provides:

- slide-count parsing ("7-slide", "seven slides")
- topic extraction — a subject-less request returns None so the caller asks
  ONE clarifying question instead of inventing a topic
- conversation/attachment-referential detection ("based on our discussion")
- jargon-free, spec-format user-facing summaries of finished decks
"""
from __future__ import annotations

import re
from typing import Any, Dict, Optional

_WORD_NUM = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "twelve": 12,
    "fifteen": 15, "twenty": 20,
}
_NUM_WORD = "|".join(_WORD_NUM)

_PRES_NOUN = re.compile(
    r"\b(?:power\s?point|powr?point|powerpint|pptx?|pprt|slide\s?deck|deck|presenta[a-z]{0,4}|slides?)\b", re.I
)
_STRONG_CREATE = re.compile(
    r"\b(?:make|create|build|generate|prepare|produce|draft|write|develop|"
    r"turn|convert|transform|import|export|design)\b", re.I
)
_WEAK_CREATE = re.compile(r"\b(?:need|want|get|give|help)\b", re.I)
_INFO_VETO = re.compile(
    r"\b(?:how\s+(?:do|does|to|can)|what\s+(?:is|are|makes|should)|why\b|"
    r"explain|ideas?\b|tips?\b|brainstorm|best\s+practices?|examples?\s+of|"
    r"suggest|walk\s+me\s+through|difference\s+between)\b", re.I
)
_EDIT_VERB = re.compile(
    r"\b(?:edit|improve|change|update|fix|modify|revise|redesign|polish|"
    r"continue|tweak|adjust|touch\s+up|work\s+on)\b", re.I
)
_OPEN_REF = re.compile(
    r"\b(?:current(?:ly)?|open|active|existing)\s+(?:\w+\s+){0,2}"
    r"(?:powerpoint|pptx?|presentation|deck)\b"
    r"|\b(?:presentation|deck|pptx?|powerpoint)\s+(?:i|we)\s+(?:have|got)\s+open\b"
    r"|\bslides?\s*\d+\s*(?:-|–|—|to|through|and)\s*\d+\b", re.I
)
_CONTEXT_REF = re.compile(
    r"\b(?:conversation|discussion|chat|this\s+conversation|"
    r"our\s+(?:conversation|discussion|chat|research|analysis|work|findings)|"
    r"this\s+(?:research|document|doc|file|analysis|report|data|topic|presentation|deck)|"
    r"attached|attachment|document\s+i\s+(?:provided|attached|uploaded)|"
    r"based\s+on\s+(?:this|our|the\s+conversation|what\s+we))\b", re.I
)
_PPTX_PATH = re.compile(r"(?:~|/)[\w./\- ]+\.pptx\b", re.I)

_COUNT_RES = [
    re.compile(rf"\b(\d{{1,2}}|{_NUM_WORD})\s*[- ]?\s*slides?\b", re.I),
    re.compile(rf"\bslides?\s*(?:count|number)?\s*(?:of|=|:)?\s*(\d{{1,2}}|{_NUM_WORD})\b", re.I),
]

_GENERIC_TOPICS = {
    "", "a", "an", "it", "one", "something", "anything", "stuff", "things",
    "presentation", "deck", "pitch", "pitch deck", "slides", "slide deck",
    "powerpoint", "ppt", "pptx", "report", "proposal", "case study",
    "business case", "startup", "startups", "company", "business", "product",
    "project", "topic", "subject", "idea", "plan", "strategy", "analysis",
    "review", "overview", "summary", "update", "brief", "briefing",
    "conversation", "discussion", "chat", "this", "that", "above",
}

_STRIP_PATTERNS = [
    re.compile(r"\b(?:can|could|would|will)\s+you\s+(?:please\s+)?", re.I),
    re.compile(r"\b(?:please|kindly|pls)\b", re.I),
    re.compile(r"\b(?:i\s+)?(?:want|need|would\s+like|'d\s+like)\s+(?:you\s+to\s+)?", re.I),
    re.compile(r"\b(?:make|create|build|generate|prepare|design|produce|draft|write|develop|turn|convert|transform|import|export)\s+(?:me\s+)?(?:a|an|the|my|our)?\s*", re.I),
    re.compile(r"\b(?:give|help)\s+(?:me\s+)?(?:with\s+)?(?:a|an|the)?\s*", re.I),
    re.compile(r"\b\d{1,2}\s*[- ]?\s*slides?\b", re.I),
    re.compile(rf"\bslides?\s*(?:count|number)?\s*(?:of|=|:)?\s*(?:\d{{1,2}}|{_NUM_WORD})\b", re.I),
    re.compile(r"\b(?:power\s?point|powr?point|powerpint|pptx?|pprt|slide\s?deck|deck|pitch(?:\s?deck)?|presenta[a-z]{0,4}|slides?|report|proposal|case\s?study|business\s?case|briefing|brief)\b", re.I),
    re.compile(r"\b(?:about|on|of|for|titled|called|covering|regarding|over|into|around|using|use|based\s+on)\b", re.I),
    re.compile(r"\b(?:and|with|to|in|at|by|from|as|is|are|be|or)\b", re.I),
    re.compile(r"\b(?:a|an|the|my|our|this|that|some|any)\b", re.I),
]


def is_presentation_request(text: str) -> bool:
    """True when the message asks to CREATE a deck (not merely mentions one)."""
    t = (text or "").strip()
    if not t or len(t) < 8 or not _PRES_NOUN.search(t):
        return False
    if _STRONG_CREATE.search(t):
        return True
    # Weak verbs ("I need/want a deck") count unless the message is clearly
    # informational ("give me ideas for a PPT", "what makes a good deck").
    if _WEAK_CREATE.search(t) and not _INFO_VETO.search(t):
        return True
    # Direct topic phrases like "powerpoint on EVs", "pitch deck for SaaS", "ppt: quick commerce"
    if not _INFO_VETO.search(t) and not _EDIT_VERB.search(t):
        if re.search(r"\b(?:powerpoint|pptx?|slide\s?deck|pitch\s?deck|deck|presentation|slides?)\s*(?::|on|for|about|covering|regarding)\s+\S+", t, re.I):
            return True
    return (
        detect_slide_count(t) is not None
        and len(t) < 120
        and not _INFO_VETO.search(t)
        and not _EDIT_VERB.search(t)
    )


def is_deck_edit_request(text: str) -> bool:
    """True when the message asks to EDIT/IMPROVE an existing deck."""
    t = (text or "").strip()
    if not t or not _PRES_NOUN.search(t):
        return False
    if _EDIT_VERB.search(t):
        return True
    return bool(_OPEN_REF.search(t))


def references_context(text: str) -> bool:
    """True when the topic refers to conversation/attachments rather than a named subject."""
    return bool(_CONTEXT_REF.search(text or ""))


def extract_pptx_path(text: str) -> Optional[str]:
    m = _PPTX_PATH.search(text or "")
    return m.group(0) if m else None


def detect_slide_count(text: str) -> Optional[int]:
    """Extract an explicitly requested slide count, clamped to sane bounds."""
    t = text or ""
    for rx in _COUNT_RES:
        m = rx.search(t)
        if m:
            raw = m.group(1).lower()
            n = _WORD_NUM.get(raw)
            if n is None:
                try:
                    n = int(raw)
                except ValueError:
                    continue
            if 3 <= n <= 30:
                return n
    return None


def extract_topic(text: str) -> Optional[str]:
    """Strip request boilerplate; return the subject, or None if absent.

    Only used to decide clarify-vs-run — the engine receives the original
    prompt, so imperfect stripping is harmless.
    """
    t = (text or "").strip()
    for rx in _STRIP_PATTERNS:
        t = rx.sub(" ", t)
    t = re.sub(r"[^\w\s'&+.-]", " ", t)
    t = re.sub(r"\s+", " ", t).strip(" .,-")
    low = t.lower().strip(" .,-")
    if not low or low in _GENERIC_TOPICS or len(low) < 4:
        return None
    if not re.search(r"[a-z]", low):
        return None
    return t


def clarification_question(slide_count: Optional[int]) -> str:
    n = slide_count or 7
    return (
        f"What should your {n}-slide presentation be about?\n\n"
        "Tell me the subject — for example a company, market, case study, "
        "product, or topic — and I'll build the full deck with verified "
        "content, charts where the data supports them, and speaker notes."
    )


# ---------------------------------------------------------------- summaries

def build_deck_summary(result: Dict[str, Any], opened: bool) -> str:
    """Spec-format completion report — every value from actual execution."""
    title = result.get("title") or "Presentation"
    pptx = result.get("filepath") or ""
    pdf = result.get("pdf_filepath") or ""
    count = result.get("slide_count") or 0
    rep = result.get("intelligence_report") or {}
    ex = result.get("execution") or {}
    chart_audit = result.get("chart_audit") or {}
    charts = ex.get("charts_created", rep.get("charts_created", chart_audit.get("charts_kept", 0)))
    tables = ex.get("tables_created", rep.get("tables_created", 0))
    sources = rep.get("sources_used") or []
    limitations = rep.get("limitations") or []
    engine = ex.get("engine") or result.get("engine") or ""
    opened_pp = bool(ex.get("opened_in_powerpoint", opened))
    open_method = ex.get("open_method") or ("os_open" if opened else "none")
    mcp_ok = bool(ex.get("mcp_connected", engine == "powerpoint_mcp"))

    lines = [
        "**Presentation saved successfully**",
        "",
        f"**{title}**",
        "",
        f"- **Slides:** {count}  |  **Format:** Editable Microsoft PowerPoint (.pptx)",
        f"- **Saved at:** `{pptx}`",
    ]
    if pdf:
        lines.append(f"- **PDF:** `{pdf}`")
    lines.append("")
    lines.append("**Render Engine:**")
    if mcp_ok:
        lines.append("- Built via PowerPoint MCP.")
    else:
        lines.append(f"- Built offline via `{engine or 'python_pptx'}` (native editable .pptx).")
    if opened_pp:
        how = {"mcp": "via PowerPoint MCP", "launchservices": "in Microsoft PowerPoint", "os_open": "via system open"}.get(open_method, "in Microsoft PowerPoint")
        lines.append(f"- Opened {how}.".rstrip(" .") + ".")
    else:
        lines.append("- Saved cleanly to disk (PowerPoint not auto-opened).")
    if sources:
        lines.append("")
        lines.append(f"**Research:** {len(sources)} source(s) — {', '.join(str(s) for s in sources[:5])}")
    visuals = []
    if charts:
        visuals.append(f"{charts} editable chart{'s' if charts != 1 else ''}")
    if tables:
        visuals.append(f"{tables} table{'s' if tables != 1 else ''}")
    images_n = ex.get("images_created", rep.get("images_created", 0))
    if images_n:
        visuals.append(f"{images_n} AI-generated visual{'s' if images_n != 1 else ''}")
    if visuals:
        lines.append(f"**Visuals:** {', '.join(visuals)}")
    if limitations:
        lines.append("")
        lines.append("**Assumptions & limitations:**")
        for lim in limitations[:4]:
            lines.append(f"- {lim}")
    slides = result.get("slides") or []
    if slides:
        lines.append("")
        lines.append("**Slide-by-Slide Content:**")
        for idx, s in enumerate(slides, start=1):
            if not isinstance(s, dict):
                continue
            stitle = str(s.get("title") or f"Slide {idx}").strip()
            lines.append("")
            lines.append(f"**Slide {idx}: {stitle}**")
            sub = str(s.get("subtitle") or "").strip()
            if sub:
                lines.append(f"*{sub}*")
            lead = str(s.get("lead_paragraph") or "").strip()
            if lead:
                lines.append(lead)
            for b in (s.get("bullets") or [])[:5]:
                b_txt = str(b).strip()
                if b_txt:
                    lines.append(f"- {b_txt}")
            for ds in (s.get("diagram_steps") or [])[:5]:
                if isinstance(ds, dict):
                    st = str(ds.get("step") or "").strip()
                    dt = str(ds.get("detail") or "").strip()
                    if st or dt:
                        lines.append(f"- **{st}:** {dt}" if st and dt else f"- {st or dt}")
            ch = s.get("chart")
            if isinstance(ch, dict) and ch.get("title"):
                lines.append(f"- *Chart ({ch.get('chart_type', 'column')}):* {ch.get('title')}")
            tbl = s.get("table")
            if isinstance(tbl, dict) and tbl.get("headers"):
                lines.append(f"- *Table:* {' | '.join(str(h) for h in tbl['headers'][:6])}")
    lines.append("")
    lines.append("Tell me which slide to change and I'll revise it.")
    return "\n".join(lines)


def build_deck_failure(reason: str) -> str:
    """Honest blocker report — never pretend a deck was created."""
    return (
        "**Presentation not created**\n\n"
        f"The PowerPoint MCP execution failed: {reason}\n\n"
        "Slide content was prepared, but building the actual PowerPoint "
        "requires the connected PowerPoint MCP (Microsoft PowerPoint.app + "
        "the ppt-mcp integration). No substitute generator was used.\n\n"
        "To enable it: install Microsoft PowerPoint.app, grant the host app "
        "Automation permission, then retry the request."
    )


def build_edit_summary(result: Dict[str, Any]) -> str:
    """Completion report for Mode-B edits of an existing deck."""
    rep = result.get("intelligence_report") or result.get("report") or {}
    engine_res = result.get("engine_result") or {}
    edited = rep.get("slides_edited") or []
    pptx = (result.get("filepath") or engine_res.get("filepath")
            or rep.get("pptx_path") or "")
    backup = rep.get("backup_path") or ""
    engine = rep.get("engine") or engine_res.get("engine") or ""
    lines = [
        "**Presentation updated**",
        "",
        f"- **Slides revised:** {', '.join(str(i) for i in edited) if edited else 'as scoped'}",
        f"- **Saved at:** `{pptx}`",
    ]
    if backup:
        lines.append(f"- **Backup:** `{backup}`")
    lines.append(f"- **Engine:** {engine} (existing theme and unrelated slides preserved)")
    for lim in (rep.get("limitations") or [])[:3]:
        lines.append(f"- {lim}")
    lines.append("")
    lines.append("Open the file to review the changes.")
    return "\n".join(lines)


def deck_payload(result: Dict[str, Any], opened: bool) -> Dict[str, Any]:
    """Structured payload attached to chat responses for programmatic use."""
    engine_res = result.get("engine_result") or {}
    rep = result.get("intelligence_report") or result.get("report") or {}
    return {
        "filepath": result.get("filepath") or engine_res.get("filepath") or rep.get("pptx_path"),
        "pdf_filepath": result.get("pdf_filepath") or engine_res.get("pdf_filepath") or rep.get("pdf_path"),
        "title": result.get("title") or rep.get("title"),
        "slide_count": result.get("slide_count") or len(rep.get("slides_edited") or []),
        "opened": opened,
        "intelligence_report": result.get("intelligence_report") or rep,
        "execution": result.get("execution"),
        "run_dir": result.get("run_dir"),
    }
