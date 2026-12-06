"""Presentation Intelligence Engine — orchestrator.

Pipeline (spec §16):
  intake → mode detect → understand → vault → evidence ledger → story/outline
  → per-slide content (batched LLM) → chart audit → content QC → render
  → visual/content QA → report.

Mode B delegates to deck_editor (inspect → backup → scoped edits → save).
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from core.config import settings
from core.database import db

from presentations.ai_creator import (
    _slugify,
    gather_knowledge_vault,
    generate_slides_content,
    plan_outline,
    select_design_identity,
    understand_request,
    validate_and_repair_slides,
)
from presentations.ppt_mcp_client import PowerPointMCPError, generate_pitch_desk

from .chart_selector import audit_deck_slides
from .deck_editor import edit_existing_deck
from .evidence_ledger import EvidenceLedger
from .schemas import (
    DeckMode,
    IntelligenceReport,
    PresentationRequest,
    detect_mode,
    parse_slide_briefs,
)
from .story_architect import build_explicit_outline, infer_arc, merge_planned_gaps
from presentations.chat_intent import (
    clarification_question,
    detect_slide_count,
    extract_topic,
)

ProgressCB = Optional[Callable[[str, int], None]]


def _emit(cb: ProgressCB, msg: str, pct: int) -> None:
    if cb:
        cb(msg, pct)


def _think_strategic_contract(
    prompt: str, brief: Dict[str, Any], vault_hits: List[Dict[str, Any]]
) -> str:
    """Dedicated prose-first thinking pass (no JSON constraint) before slide writing.

    Forces the local model to reason like a senior strategist/partner:
    Thesis -> MECE Argument Pillars -> Quantitative Logic -> Objections & Rebuttals.
    """
    from inference.ollama_client import ollama_client
    from core.database import db
    from core.config import settings

    model = db.get_setting("active_model", settings.DEFAULT_MODEL)
    vault_block = (
        "\n".join(f"- [{h.get('source', 'vault')}]: {str(h.get('excerpt', ''))[:300]}" for h in vault_hits[:5])
        if vault_hits
        else "No external Knowledge Vault excerpts; mark any illustrative figures clearly."
    )
    sys_prompt = (
        "You are a senior strategy partner preparing a presentation brief before any slides are written. "
        "Think deeply and concisely in structured markdown (NO JSON). Produce exactly these 4 sections:\n"
        "## THESIS\nOne crisp sentence stating the core claim and causal mechanism.\n"
        "## MECE ARGUMENT PILLARS\n3-5 mutually exclusive pillars; for each, state the claim and the specific metric/evidence that proves it.\n"
        "## QUANTITATIVE & VISUAL PLAN\nWhich slides need a table, chart (column/line/bar/pie/waterfall), or conversion funnel, and what exact dimensions they compare.\n"
        "## OBJECTIONS & REBUTTALS\n3 likely investor/jury objections and the concrete rebuttal each slide must address."
    )
    user_p = (
        f"Request: {prompt}\n"
        f"Title: {brief.get('title', '')} | Audience: {brief.get('audience', '')} | Category: {brief.get('category', '')}\n"
        f"Evidence:\n{vault_block}"
    )
    try:
        res = ollama_client.generate(
            prompt=user_p,
            model=model,
            system=sys_prompt,
            temperature=0.25,
            max_tokens=360,
            think=False,
        )
        return str(res.get("response") or "").strip()
    except Exception:
        return ""


def run_intelligence_engine(
    prompt: str,
    *,
    template_path: Optional[str] = None,
    editing_scope: Optional[str] = None,
    render_engine: str = "python_pptx",
    slide_count: Optional[int] = None,
    progress_cb: ProgressCB = None,
) -> Dict[str, Any]:
    """Entry point. Returns a result dict with pptx/pdf paths + honest report."""
    clean = (prompt or "").strip()
    if len(clean) < 10:
        raise ValueError("Describe the presentation you need (topic + what each slide should cover).")

    # ------------------------------------------------ intake
    _emit(progress_cb, "Intake: parsing request & slide instructions...", 3)
    briefs = parse_slide_briefs(clean)
    mode = detect_mode(clean, template_path)
    req = PresentationRequest(
        topic=clean,
        mode=mode,
        exact_slide_briefs=briefs,
        template_path=template_path,
        editing_scope=editing_scope,
        slide_count=slide_count,
        render_engine=render_engine,
    )

    # ------------------------------------------------ mode B
    if mode == DeckMode.EXISTING:
        deck_path = Path(template_path).expanduser() if template_path else _find_latest_deck()
        if deck_path is None:
            raise FileNotFoundError(
                "Mode-B editing needs a .pptx path. Pass template_path or generate one first."
            )
        vault_hits = gather_knowledge_vault(clean, {"category": "general"}, top_k=4)
        res = edit_existing_deck(req, deck_path, vault_hits=vault_hits, progress_cb=progress_cb)
        report = IntelligenceReport(
            mode="existing", title=deck_path.stem,
            slides_edited=res["slides_edited"],
            backup_path=res["backup_path"], pptx_path=res["filepath"],
            pdf_path=res.get("pdf_filepath"), engine=res["engine"],
            template_preserved=True,
            limitations=["In-place text edits only — layout/charts of existing slides are preserved, not redesigned."],
        )
        return {"engine_result": res, "report": report.model_dump()}

    # ------------------------------------------------ mode A: new deck
    # Subject guard: a deck request with no topic and no per-slide instructions
    # must ask, never invent a company/industry/statistics.
    if not briefs and extract_topic(clean) is None:
        n = req.slide_count or detect_slide_count(clean)
        return {
            "needs_clarification": True,
            "question": clarification_question(n),
            "slide_count": n,
        }

    # Pre-flight: PowerPoint MCP requires PowerPoint.app — fail fast instead of
    # spending minutes generating content that cannot be executed.
    if req.render_engine == "powerpoint_mcp":
        from presentations.ppt_mcp_client import find_powerpoint_app
        if find_powerpoint_app() is None:
            return {
                "success": False,
                "needs_powerpoint_mcp": True,
                "error": "Microsoft PowerPoint.app is not installed on this Mac — "
                         "native PowerPoint MCP execution is unavailable.",
                "execution": {
                    "success": False, "mcp_connected": False,
                    "opened_in_powerpoint": False, "open_method": "none",
                    "errors": ["PowerPoint.app not installed"],
                },
            }

    _emit(progress_cb, "Understanding objective, audience & depth...", 8)
    brief, model_used = understand_request(clean)
    if req.slide_count:
        brief["slide_count"] = req.slide_count
    elif briefs:
        brief["slide_count"] = max(b.slide_number for b in briefs)

    _emit(progress_cb, "Retrieving Knowledge Vault evidence...", 18)
    vault_hits = gather_knowledge_vault(clean, brief)
    ledger = EvidenceLedger()
    ledger.record_vault_hits(vault_hits)

    _emit(progress_cb, "Selecting visual identity...", 28)
    design = select_design_identity(brief)

    _emit(progress_cb, "Thinking through thesis, MECE flow & objections...", 32)
    strategic_contract = _think_strategic_contract(clean, brief, vault_hits)

    _emit(progress_cb, "Architecting story & slide plan...", 42)
    arc = infer_arc(brief.get("category", ""), clean)
    if briefs:
        outline = build_explicit_outline(
            briefs, brief["slide_count"], brief.get("title", ""), brief.get("subtitle", "")
        )
        # Fill any non-instructed gap slides from the arc.
        gap_count = sum(1 for s in outline if s.get("_needs_planning"))
        if gap_count:
            # Simple deterministic fill — arc stages in order.
            merge_planned_gaps(outline, [], arc)
    else:
        outline = plan_outline(clean, brief, vault_hits)

    _emit(progress_cb, "Writing slide content (local model, batched)...", 52)
    slides = generate_slides_content(clean, brief, outline, design, vault_hits, strategic_contract=strategic_contract)

    _emit(progress_cb, "Auditing chart selection & data provenance...", 68)
    chart_audit = audit_deck_slides(slides)

    _emit(progress_cb, "Quality control & repair...", 76)
    slides, qc = validate_and_repair_slides(clean, brief, slides)

    # Evidence audit: flag unsourced numbers per slide.
    _emit(progress_cb, "Auditing factual claims against evidence ledger...", 82)
    vault_sources = [str(h.get("source") or h.get("filename") or "") for h in vault_hits]
    for s in slides:
        text_blob = " ".join(
            [str(s.get("title", ""))]
            + [str(b) for b in (s.get("bullets") or [])]
            + [str((s.get("chart") or {}).get("title", ""))]
        )
        ledger.audit_slide_numbers(int(s.get("slide_index", 0)), text_blob, vault_sources)
    ledger_summary = ledger.summary()

    # ------------------------------------------------ render
    _emit(progress_cb, "Building .pptx presentation...", 88)
    slug = _slugify(brief["title"])
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    run_dir = (settings.OUTPUTS_DIR / "presentations" / f"{slug}_{stamp}_{uuid.uuid4().hex[:5]}").resolve()
    run_dir.mkdir(parents=True, exist_ok=True)

    deck_spec = {
        "prompt": clean,
        "brief": brief,
        "strategic_contract": strategic_contract,
        "title": brief["title"],
        "subtitle": brief["subtitle"],
        "theme_id": design["theme_id"],
        "design": design,
        "slides": slides,
        "knowledge_vault_sources": vault_hits,
        "quality_control": qc,
        "evidence_ledger": ledger.to_json(),
        "chart_audit": chart_audit,
        "models_used": {"primary": model_used, "offline_only": "true"},
        "created_at": datetime.now().isoformat(),
        "intelligence_engine": "v2",
        "explicit_slide_briefs": len(briefs),
    }
    spec_path = run_dir / "plan_and_report.json"
    spec_path.write_text(json.dumps(deck_spec, indent=2), encoding="utf-8")
    # Canonical user-facing location: ~/Documents/VBI/Presentations/YYYY/MM/
    now = datetime.now()
    deck_dir = Path(settings.PRESENTATIONS_DIR) / f"{now.year}" / f"{now.month:02d}"
    deck_dir.mkdir(parents=True, exist_ok=True)
    target_pptx = (deck_dir / f"{slug}_{stamp}.pptx").resolve()
    target_pptx.with_suffix(".spec.json").write_text(json.dumps(deck_spec, indent=2), encoding="utf-8")

    try:
        render_res = generate_pitch_desk(deck_spec, mode=req.render_engine, filename=str(target_pptx))
    except PowerPointMCPError as exc:
        # Honest blocker: content was prepared, execution requires PowerPoint MCP.
        execution = {
            "success": False,
            "presentation_title": brief["title"],
            "slide_count": len(slides),
            "saved_path": None,
            "save_confirmed": False,
            "opened_in_powerpoint": False,
            "open_method": "none",
            "mcp_connected": False,
            "charts_created": chart_audit["charts_kept"],
            "tables_created": sum(1 for s in slides if s.get("table")),
            "sources_verified": ledger_summary["verified"],
            "errors": [str(exc)],
        }
        return {
            "success": False,
            "error": str(exc),
            "needs_powerpoint_mcp": True,
            "title": brief["title"],
            "slide_count": len(slides),
            "slides": slides,
            "execution": execution,
            "run_dir": str(run_dir),
            "spec_path": str(spec_path),
        }
    pptx_path = Path(render_res["filepath"])
    pdf_path = Path(render_res["pdf_filepath"]) if render_res.get("pdf_filepath") else None

    _emit(progress_cb, "Final QA & report...", 96)
    limitations: List[str] = []
    if not vault_hits:
        limitations.append("No Knowledge Vault sources matched — numerical claims are model-generated and flagged unverified in the ledger.")
    if ledger_summary["unverified"] > 0:
        limitations.append(f"{ledger_summary['unverified']} numeric claims could not be traced to a source — review speaker notes.")
    limitations.append("External web research is not configured; all evidence comes from the local Knowledge Vault and user input.")

    report = IntelligenceReport(
        mode="new", title=brief["title"],
        slides_created=len(slides),
        charts_created=chart_audit["charts_kept"],
        tables_created=sum(1 for s in slides if s.get("table")),
        claims_total=ledger_summary["total"],
        claims_verified=ledger_summary["verified"],
        claims_unverified=ledger_summary["unverified"],
        sources_used=ledger.sources_used(),
        calculations=[f"chart retypes: {chart_audit['charts_retyped']}", f"charts demoted to tables: {chart_audit['charts_demoted']}"],
        limitations=limitations,
        pptx_path=str(pptx_path),
        pdf_path=str(pdf_path) if pdf_path else None,
        engine=render_res.get("engine", req.render_engine),
        warnings=list(qc.get("warnings") or []),
    )

    execution = {
        "success": True,
        "presentation_id": pptx_path.stem,
        "presentation_title": brief["title"],
        "slide_count": len(slides),
        "saved_path": str(pptx_path),
        "save_confirmed": bool(render_res.get("save_confirmed", pptx_path.exists())),
        "opened_in_powerpoint": bool(render_res.get("opened_in_powerpoint", False)),
        "open_method": render_res.get("open_method", "none"),
        "mcp_connected": bool(render_res.get("mcp_connected", req.render_engine == "powerpoint_mcp")),
        "charts_created": chart_audit["charts_kept"],
        "tables_created": sum(1 for s in slides if s.get("table")),
        "sources_verified": ledger_summary["verified"],
        "errors": [],
        "engine": render_res.get("engine", req.render_engine),
    }

    report_path = run_dir / "intelligence_report.json"
    report_path.write_text(report.model_dump_json(indent=2), encoding="utf-8")
    db.register_generated_file(
        file_id=str(uuid.uuid4()), title=f"{brief['title']} (Intelligence Report)",
        file_type="json", module="presentation_intelligence",
        filepath=str(report_path), size_bytes=report_path.stat().st_size, validated=True,
    )

    _emit(progress_cb, "Done.", 100)
    return {
        "filepath": str(pptx_path),
        "pdf_filepath": str(pdf_path) if pdf_path else None,
        "download_url": render_res.get("download_url"),
        "pdf_download_url": render_res.get("pdf_download_url"),
        "title": brief["title"],
        "subtitle": brief["subtitle"],
        "brief": brief,
        "design": design,
        "slides": slides,
        "quality_control": qc,
        "chart_audit": chart_audit,
        "evidence_ledger": ledger.to_json(),
        "intelligence_report": report.model_dump(),
        "run_dir": str(run_dir),
        "spec_path": str(spec_path),
        "report_path": str(report_path),
        "narrative_arc": arc,
        "explicit_slide_briefs": [b.model_dump() for b in briefs],
        "models_used": {"primary": model_used},
        "slide_count": len(slides),
        "execution": execution,
    }


def _find_latest_deck() -> Optional[Path]:
    """Most recent .pptx across the user-facing Presentation dir and outputs."""
    candidates = []
    for base in (Path(settings.PRESENTATIONS_DIR), settings.OUTPUTS_DIR):
        if base.exists():
            candidates.extend(base.glob("**/*.pptx"))
    if not candidates:
        return None
    return max(candidates, key=lambda p: p.stat().st_mtime)
