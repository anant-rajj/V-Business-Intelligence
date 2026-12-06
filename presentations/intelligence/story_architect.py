"""Story architect — picks a narrative arc from the deck's actual purpose.

Not one fixed template: the arc is chosen from the request category/purpose,
and explicit user slide briefs always override the generated arc.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from .schemas import SlideBrief, SlidePlan

# Narrative arcs keyed by presentation purpose (spec §5 examples, adapted).
NARRATIVE_ARCS: Dict[str, List[str]] = {
    "business_case": ["Situation", "Problem", "Evidence", "Alternatives", "Recommendation"],
    "research": ["Question", "Method", "Evidence", "Findings", "Limitations"],
    "pitch": ["Customer problem", "Solution", "Market", "Economics", "Traction", "Ask"],
    "market_research": ["Market structure", "Demand", "Competition", "Gaps", "Outlook"],
    "strategy": ["Objective", "Current position", "Options", "Trade-offs", "Execution"],
    "product": ["User need", "Product", "Differentiation", "Demonstration", "Economics"],
    "financial": ["Performance", "Drivers", "Risks", "Forecast", "Decisions"],
    "technical": ["Architecture", "Mechanism", "Implementation", "Evaluation", "Limitations"],
    "nec_case": ["Diagnosis", "Root causes", "Strategic alternatives", "Recommendation", "Execution", "Economics"],
    "general": ["Context", "Analysis", "Evidence", "Implications", "Recommendation"],
}


def infer_arc(category: str, prompt: str) -> List[str]:
    cat = (category or "").lower()
    p = (prompt or "").lower()
    if "nec" in cat or "nec" in p or "entrepreneur" in p:
        return NARRATIVE_ARCS["nec_case"]
    if "pitch" in cat or "startup" in p or "raise" in p or "fundrais" in p:
        return NARRATIVE_ARCS["pitch"]
    if "research" in cat or "study" in p or "paper" in p or "findings" in p:
        return NARRATIVE_ARCS["research"]
    if "market" in cat or "industry" in p or "competitor" in p or "tam" in p:
        return NARRATIVE_ARCS["market_research"]
    if "financial" in cat or "finance" in p or "unit economic" in p or "profit" in p:
        return NARRATIVE_ARCS["financial"]
    if "strategy" in cat or "strategic" in p or "growth plan" in p:
        return NARRATIVE_ARCS["strategy"]
    if "product" in cat or "product" in p:
        return NARRATIVE_ARCS["product"]
    if "technical" in cat or "architecture" in p or "system" in p:
        return NARRATIVE_ARCS["technical"]
    if "case" in cat or "business plan" in p or "recommendation" in p:
        return NARRATIVE_ARCS["business_case"]
    return NARRATIVE_ARCS["general"]


def build_explicit_outline(
    briefs: List[SlideBrief],
    total_slides: int,
    title: str,
    subtitle: str,
) -> List[Dict[str, Any]]:
    """Build the ai_creator outline directly from user 'Slide N:' instructions.

    Respects user order and content; never replaces the brief with a template.
    Cover (slide 1) stays role='cover'; user briefs fill their numbered slots.
    """
    by_num = {b.slide_number: b for b in briefs}
    outline: List[Dict[str, Any]] = []
    for idx in range(1, total_slides + 1):
        brief = by_num.get(idx)
        if idx == 1:
            outline.append({
                "slide_index": 1, "role": "cover", "visual_type": "hero_cover",
                "title": title or (brief.title if brief and brief.title else "Presentation"),
                "key_message": subtitle or "",
                "needs_chart": False, "needs_table": False,
            })
            continue
        if brief is not None:
            obj = brief.objective.strip()
            outline.append({
                "slide_index": idx,
                "role": "user_specified",
                "visual_type": "two_column_cards",
                "title": (brief.title or obj.split(".")[0][:80] or f"Slide {idx}"),
                "key_message": obj,
                "needs_chart": bool(brief.required_data or brief.preferred_visuals),
                "needs_table": any("table" in v.lower() or "compar" in v.lower()
                                   for v in brief.preferred_visuals),
                "_user_brief": brief.user_text,
            })
        else:
            # Gap slide not covered by user instructions — let the planner fill it.
            outline.append({
                "slide_index": idx, "role": "content", "visual_type": "two_column_cards",
                "title": f"Section {idx}", "key_message": "",
                "needs_chart": False, "needs_table": False,
                "_needs_planning": True,
            })
    return outline


def merge_planned_gaps(
    outline: List[Dict[str, Any]],
    planned: List[Dict[str, Any]],
    arc: List[str],
) -> List[Dict[str, Any]]:
    """Fill '_needs_planning' gap slides from the story arc in order."""
    arc_iter = iter(arc)
    for slot in outline:
        if slot.get("_needs_planning"):
            stage = next(arc_iter, "Analysis")
            slot.update({
                "role": "content",
                "title": f"{stage}",
                "key_message": f"{stage} — see supporting analysis",
            })
            slot.pop("_needs_planning", None)
    for slot in outline:
        slot.pop("_user_brief", None) if False else None  # keep marker for content stage
    return outline
