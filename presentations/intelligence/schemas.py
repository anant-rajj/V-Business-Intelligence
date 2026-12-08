"""Structured schemas for the Presentation Intelligence Engine.

Adapted from the V2 spec to the existing VBI architecture (plain dicts are still
used at the ai_creator boundary; these models are the engine's internal contract).
"""
from __future__ import annotations

import re
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class DeckMode(str, Enum):
    NEW = "new"
    EXISTING = "existing"


class SlideBrief(BaseModel):
    """One user-specified slide instruction (e.g. 'Slide 3: Competitor comparison')."""

    slide_number: int
    title: Optional[str] = None
    objective: str
    required_content: List[str] = Field(default_factory=list)
    required_data: List[str] = Field(default_factory=list)
    preferred_visuals: List[str] = Field(default_factory=list)
    user_text: str = ""


class PresentationRequest(BaseModel):
    topic: str
    objective: str = ""
    audience: Optional[str] = None
    mode: DeckMode = DeckMode.NEW
    slide_count: Optional[int] = None
    exact_slide_briefs: List[SlideBrief] = Field(default_factory=list)
    template_path: Optional[str] = None          # existing .pptx to edit
    editing_scope: Optional[str] = None           # e.g. "slides 3-8"
    render_engine: str = "python_pptx"            # python_pptx (offline reliable) | powerpoint_mcp (optional)
    research_required: bool = True
    output_format: str = "pptx"


class ResearchClaim(BaseModel):
    """One provenance-tracked factual claim for the evidence ledger."""

    claim_id: str
    statement: str
    value: Optional[float] = None
    unit: Optional[str] = None
    provenance: str = "unverified"   # knowledge_vault | user_provided | calculated | unverified
    source: Optional[str] = None
    confidence: str = "low"          # high | medium | low
    slide_index: Optional[int] = None
    note: Optional[str] = None


class ChartSpec(BaseModel):
    """Structured chart description + the reasoning for its selection."""

    required: bool = False
    chart_type: Optional[str] = None      # slide_engine key: column|bar|line|area|pie|...|none
    alternative_rejected: Optional[str] = None
    rationale: str = ""
    title: Optional[str] = None
    labels: List[str] = Field(default_factory=list)
    values: List[float] = Field(default_factory=list)
    unit: Optional[str] = None
    source_claim_ids: List[str] = Field(default_factory=list)


class SlidePlan(BaseModel):
    slide_index: int
    role: str = "content"
    visual_type: str = "two_column_cards"
    title: str = ""
    key_message: str = ""
    user_brief: Optional[str] = None       # verbatim user instruction, if any
    needs_chart: bool = False
    needs_table: bool = False
    chart_rationale: str = ""


class PresentationExecutionResult(BaseModel):
    """Structured result of actual deck execution — populated only from real
    engine/MCP return values, never fabricated."""

    success: bool
    presentation_id: Optional[str] = None
    presentation_title: str = ""
    slide_count: int = 0
    saved_path: Optional[str] = None
    save_confirmed: bool = False
    opened_in_powerpoint: bool = False
    open_method: str = "none"          # mcp | launchservices | os_open | none
    mcp_connected: bool = False
    charts_created: int = 0
    tables_created: int = 0
    images_created: int = 0
    sources_verified: int = 0
    errors: List[str] = Field(default_factory=list)


class IntelligenceReport(BaseModel):
    """Honest completion report — what was actually produced."""

    mode: str
    title: str
    slides_created: int = 0
    slides_edited: List[int] = Field(default_factory=list)
    charts_created: int = 0
    tables_created: int = 0
    images_created: int = 0
    claims_total: int = 0
    claims_verified: int = 0
    claims_unverified: int = 0
    sources_used: List[str] = Field(default_factory=list)
    calculations: List[str] = Field(default_factory=list)
    limitations: List[str] = Field(default_factory=list)
    template_preserved: bool = False
    backup_path: Optional[str] = None
    pptx_path: Optional[str] = None
    pdf_path: Optional[str] = None
    engine: str = ""
    warnings: List[str] = Field(default_factory=list)


# ---------------------------------------------------------------- intake

_SLIDE_BRIEF_RE = re.compile(
    r"(?im)(?:^|(?<=[.!?]\s))slide\s+(\d+)\s*[:.\-–]\s*(.+?)(?=\s+slide\s+\d+\s*[:.\-–]|$)"
)

_EDIT_SCOPE_RE = re.compile(
    r"(?i)(?:slides?|pages?)\s+(\d+)\s*(?:\-|–|to|through|and)\s*(\d+)"
)

_MODE_B_HINTS = re.compile(
    r"(?i)\b(open|current|existing|my)\s+(powerpoint|pptx?|presentation|deck)\b"
    r"|\b(edit|modify|update|complete|fill)\b.*\b(slides?|deck|presentation)\b"
    r"|\.pptx\b"
)


def parse_slide_briefs(text: str) -> List[SlideBrief]:
    """Extract explicit 'Slide N: ...' instructions, preserving user order."""
    briefs: List[SlideBrief] = []
    for m in _SLIDE_BRIEF_RE.finditer(text):
        num = int(m.group(1))
        body = m.group(2).strip()
        # A brief may span multiple lines until the next 'Slide N' marker.
        briefs.append(SlideBrief(slide_number=num, objective=body, user_text=body))
    # Merge multi-line detail: crude — keep single-line objective; the full
    # prompt still reaches the content writer, so nothing is lost.
    briefs.sort(key=lambda b: b.slide_number)
    return briefs


def parse_edit_scope(text: str) -> Optional[tuple[int, int]]:
    m = _EDIT_SCOPE_RE.search(text)
    if not m:
        return None
    a, b = int(m.group(1)), int(m.group(2))
    return (min(a, b), max(a, b))


def detect_mode(text: str, template_path: Optional[str]) -> DeckMode:
    if template_path:
        return DeckMode.EXISTING
    return DeckMode.EXISTING if _MODE_B_HINTS.search(text) else DeckMode.NEW
