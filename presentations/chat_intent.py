"""Chat-side routing for presentation requests.

Detects "make/create a presentation/deck/pptx" style messages in the chat
path and routes them to the Presentation Intelligence Engine instead of
letting the chat model improvise an outline. Also provides:

- slide-count parsing ("7-slide", "seven slides")
- topic extraction — a subject-less request returns None so the caller can
  ask ONE clarifying question instead of inventing a topic
- a clean, jargon-free user-facing summary of a finished deck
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
    r"\b(?:powerpoint|pptx?|slide\s?deck|deck|presentation|slides?)\b", re.I
)
_CREATE_VERB = re.compile(
    r"\b(?:make|create|build|generate|prepare|design|produce|draft|write|"
    r"develop|need|want|give|get|help)\b", re.I
)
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
}

_STRIP_PATTERNS = [
    re.compile(r"\b(?:can|could|would|will)\s+you\s+(?:please\s+)?", re.I),
    re.compile(r"\b(?:please|kindly|pls)\b", re.I),
    re.compile(r"\b(?:i\s+)?(?:want|need|would\s+like|'d\s+like)\s+(?:you\s+to\s+)?", re.I),
    re.compile(r"\b(?:make|create|build|generate|prepare|design|produce|draft|write|develop)\s+(?:me\s+)?(?:a|an|the|my|our)?\s*", re.I),
    re.compile(r"\b(?:give|help)\s+(?:me\s+)?(?:with\s+)?(?:a|an|the)?\s*", re.I),
    re.compile(r"\b\d{1,2}\s*[- ]?\s*slides?\b", re.I),
    re.compile(rf"\bslides?\s*(?:count|number)?\s*(?:of|=|:)?\s*(?:\d{{1,2}}|{_NUM_WORD})\b", re.I),
    re.compile(r"\b(?:powerpoint|pptx?|slide\s?deck|deck|pitch(?:\s?deck)?|presentation|slides?|report|proposal|case\s?study|business\s?case|briefing|brief)\b", re.I),
    re.compile(r"\b(?:about|on|of|for|titled|called|covering|regarding|over|into|around)\b", re.I),
    re.compile(r"\b(?:and|with|to|in|at|by|from|as|is|are|be|or)\b", re.I),
    re.compile(r"\b(?:a|an|the|my|our|this|that|some|any)\b", re.I),
]


def is_presentation_request(text: str) -> bool:
    """True when the message asks to CREATE a deck (not merely mentions one)."""
    t = (text or "").strip()
    if not t or len(t) < 8:
        return False
    if not _PRES_NOUN.search(t):
        return False
    # "how do I make a deck" style questions still count as requests only if
    # they carry a create verb AND are imperative-ish; questions about decks
    # ("what is a slide deck?") have no create verb.
    if _CREATE_VERB.search(t):
        return True
    # Bare count + noun: "7-slide presentation please"
    return detect_slide_count(t) is not None and len(t) < 120


def detect_slide_count(text: str) -> Optional[int]:
    """Extract an explicitly requested slide count, clamped to sane bounds."""
    t = text or ""
    for rx in _COUNT_RES:
        m = rx.search(t)
        if m:
            raw = m.group(1).lower()
            n = _WORD_NUM.get(raw, None)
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
    # Guard against a topic that is itself just presentation jargon.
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


def build_deck_summary(result: Dict[str, Any], opened: bool) -> str:
    """Jargon-free user-facing summary of a finished deck."""
    title = result.get("title") or "Presentation"
    pptx = result.get("filepath") or ""
    count = result.get("slide_count") or 0
    rep = result.get("intelligence_report") or {}
    chart_audit = result.get("chart_audit") or {}
    charts = rep.get("charts_created", chart_audit.get("charts_kept", 0))
    tables = rep.get("tables_created", 0)
    sources = rep.get("sources_used") or []
    limitations = rep.get("limitations") or []

    lines = [f"**{title}** — presentation created.", ""]
    lines.append(f"- **File:** `{pptx}`")
    lines.append(f"- **Slides:** {count} completed")
    visuals = []
    if charts:
        visuals.append(f"{charts} chart{'s' if charts != 1 else ''}")
    if tables:
        visuals.append(f"{tables} table{'s' if tables != 1 else ''}")
    if visuals:
        lines.append(f"- **Visuals:** {', '.join(visuals)}")
    if sources:
        shown = ", ".join(str(s) for s in sources[:5])
        lines.append(f"- **Sources:** {shown}")
    else:
        lines.append("- **Sources:** no matching vault documents — content is qualitative and assumptions are labeled")
    if result.get("pdf_filepath"):
        lines.append(f"- **PDF:** `{result['pdf_filepath']}`")
    lines.append(f"- **Opened:** {'yes' if opened else 'file saved but could not be opened automatically'}")
    if limitations:
        lines.append("")
        lines.append("**Notes & assumptions:**")
        for lim in limitations[:4]:
            lines.append(f"- {lim}")
    lines.append("")
    lines.append("Tell me which slide to change and I'll revise it in place.")
    return "\n".join(lines)


def deck_payload(result: Dict[str, Any], opened: bool) -> Dict[str, Any]:
    """Structured payload attached to chat responses for programmatic use."""
    return {
        "filepath": result.get("filepath"),
        "pdf_filepath": result.get("pdf_filepath"),
        "title": result.get("title"),
        "slide_count": result.get("slide_count"),
        "opened": opened,
        "intelligence_report": result.get("intelligence_report"),
        "run_dir": result.get("run_dir"),
    }
