"""Studio router: ported feature endpoints from V-Business-Intelligence v1.0.0.

Covers: reality finance, decision matrix, universe deck engine,
AI presentation studio, pitch generate-with-mode, NEC command center.
"""
import json
import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from core.config import settings
from inference.ollama_client import ollama_client

from agents.decision_matrix import campuscycle_five_strategies, compare_strategies
from finance.reality_checks import build_assumption_register, run_reality_checks
from finance.reality_engine import (
    RealityFinancialInputs,
    compute_reality_model,
    export_reality_workbook,
    run_four_scenarios,
    run_sensitivity_analysis,
)
from nec.command_center import (
    ARENA_FORMATS,
    RESTRICTION_MODES,
    ROLES_CATALOG,
    allocate_and_rotate_roles,
    evaluate_submission_with_judge,
    generate_surprise_twist,
    get_performance_dashboard,
    get_persisted_rotation_step,
    ingest_nec_knowledge,
    run_ecell_operations_plan,
    run_finals_simulation,
    seed_team_roster,
)
from nec.storage import list_attempts, list_finals_runs, list_members, list_vault_entries, upsert_member
from presentations.ai_creator import create_presentation_from_prompt, retry_presentation_from_saved_spec
from presentations.coach import generate_coaching_package
from presentations.color_intelligence import list_palette_presets
from presentations.editor import apply_conversational_edit
from presentations.ingestion import LicenseRejectionError, ingest_template_asset, list_ingested_assets
from presentations.matcher import recommend_theme
from presentations.memory import list_design_presets, save_design_preset
from presentations.ppt_mcp_client import (
    PowerPointMCPError,
    generate_pitch_desk,
    open_in_powerpoint,
    ppt_mcp_manager,
    probe_ppt_mcp_status,
)
from presentations.quality_checker import audit_presentation
from presentations.slide_engine import (
    export_full_presentation_bundle,
    list_deck_versions,
    render_themed_pptx,
    save_deck_version,
)
from presentations.storyteller import build_story_deck
from presentations.style_intelligence import list_visual_styles
from presentations.template_library import (
    TEMPLATE_CATEGORIES,
    get_template,
    import_user_template,
    list_templates,
)
from presentations.template_universe import CATEGORIES, search_catalog, universe_stats
from presentations.typography import list_typography_presets
from presentations.visual_inspector import inspect_pptx_visually

router = APIRouter()

@router.post("/api/finance/reality-model")
def run_reality_finance(payload: Dict[str, Any]) -> Dict[str, Any]:
    export_xlsx = bool(payload.pop("export_xlsx", True))
    valid_fields = {k: v for k, v in payload.items() if k in RealityFinancialInputs.__dataclass_fields__}
    inp = RealityFinancialInputs(**valid_fields)
    model = compute_reality_model(inp)
    scenarios = run_four_scenarios(inp)
    sensitivity = run_sensitivity_analysis(inp)
    checks = run_reality_checks(model)
    assumptions = build_assumption_register(inp)
    xlsx_path = str(export_reality_workbook(model, scenarios, sensitivity)) if export_xlsx else None
    return {
        "model": model,
        "scenarios": scenarios,
        "sensitivity": sensitivity,
        "reality_checks": checks,
        "assumption_register": assumptions,
        "xlsx_path": xlsx_path,
    }


@router.post("/api/strategy/decision-matrix")
def run_decision_matrix(payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    if payload and payload.get("strategies"):
        return compare_strategies(payload["strategies"], weights=payload.get("weights"))
    return campuscycle_five_strategies()


# --- Pitch Studio ---
class MatchRequest(BaseModel):
    purpose: str = ""
    audience: str = ""
    industry: str = ""
    context: str = ""
    formality: str = ""
    duration_minutes: int = 15
    content_density: str = "medium"
    visual_identity: str = ""


class UniverseDeckRequest(BaseModel):
    deck_id: Optional[str] = None
    title: str
    subtitle: str = "Executive Presentation"
    theme_id: str = "obsidian_emerald"
    theme_overrides: Optional[Dict[str, str]] = None
    density: str = "medium"
    logo_path: Optional[str] = None
    slides: List[Dict[str, Any]]
    finance_inputs: Optional[Dict[str, Any]] = None


class RegenerateSlideRequest(BaseModel):
    deck_title: str
    slide_title: str
    instruction: str = "Make it sharper, concise, and quantified."
    current_bullets: List[str] = []


class VersionSaveRequest(BaseModel):
    deck_spec: Dict[str, Any]
    note: str = "Saved version"


@router.get("/api/universe/stats")
def api_universe_stats() -> Dict[str, Any]:
    return {"stats": universe_stats(), "categories": CATEGORIES}


@router.get("/api/universe/catalog")
def api_universe_catalog(kind: str = "themes", category: Optional[str] = None, q: str = "", limit: int = 60) -> List[Dict[str, Any]]:
    try:
        return search_catalog(query=q, category=category, kind=kind, limit=limit)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/api/universe/match")
def api_universe_match(req: MatchRequest) -> Dict[str, Any]:
    return recommend_theme(**req.model_dump())


@router.post("/api/universe/render")
def api_universe_render(req: UniverseDeckRequest) -> Dict[str, Any]:
    return render_themed_pptx(req.model_dump())


@router.post("/api/universe/export-bundle")
def api_universe_export_bundle(req: UniverseDeckRequest) -> Dict[str, Any]:
    return export_full_presentation_bundle(req.model_dump(), finance_inputs=req.finance_inputs)


@router.post("/api/universe/audit")
def api_universe_audit(req: UniverseDeckRequest) -> Dict[str, Any]:
    return audit_presentation(deck_spec=req.model_dump())


@router.post("/api/universe/regenerate-slide")
def api_universe_regen_slide(req: RegenerateSlideRequest) -> Dict[str, Any]:
    prompt = (
        f"Presentation: {req.deck_title}\nSlide: {req.slide_title}\n"
        f"Current bullets: {req.current_bullets}\nInstruction: {req.instruction}\n"
        "Return ONLY JSON: {\"title\": \"...\", \"bullets\": [\"...\", \"...\"], \"notes\": \"...\"}"
    )
    res = ollama_client.generate(prompt=prompt, json_mode=True, temperature=0.35)
    try:
        import json
        return json.loads(res["response"])
    except Exception:
        return {"title": req.slide_title, "bullets": req.current_bullets or [res["response"][:200]], "notes": ""}


@router.post("/api/universe/logo")
async def api_universe_logo(file: UploadFile = File(...)) -> Dict[str, Any]:
    logos_dir = settings.BASE_DIR / "assets" / "logos"
    logos_dir.mkdir(parents=True, exist_ok=True)
    dest = logos_dir / Path(file.filename or "logo.png").name
    with open(dest, "wb") as f:
        shutil.copyfileobj(file.file, f)
    return {"logo_path": str(dest)}


@router.post("/api/universe/ingest")
async def api_universe_ingest(
    file: UploadFile = File(...),
    title: str = Form(...),
    source: str = Form("User Upload"),
    url: str = Form(""),
    author: str = Form("User"),
    license_name: str = Form("USER-OWNED"),
    attribution: str = Form(""),
    allows_modification: bool = Form(True),
    allows_redistribution: bool = Form(True),
    allows_commercial: bool = Form(True),
    user_owned: bool = Form(True),
) -> Dict[str, Any]:
    tmp_dir = settings.BASE_DIR / "presentations" / "user_templates" / "_tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    tmp_path = tmp_dir / Path(file.filename or "template.json").name
    with open(tmp_path, "wb") as f:
        shutil.copyfileobj(file.file, f)
    try:
        return ingest_template_asset(
            filepath=tmp_path,
            title=title,
            source=source,
            url=url,
            author=author,
            license_name=license_name,
            attribution=attribution,
            allows_modification=allows_modification,
            allows_redistribution=allows_redistribution,
            allows_commercial=allows_commercial,
            is_bundled=False,
            user_owned=user_owned,
        )
    except LicenseRejectionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    finally:
        tmp_path.unlink(missing_ok=True)


@router.get("/api/universe/ingested")
def api_universe_ingested() -> List[Dict[str, Any]]:
    return list_ingested_assets()


@router.post("/api/universe/versions/{deck_id}")
def api_save_version(deck_id: str, req: VersionSaveRequest) -> Dict[str, Any]:
    return save_deck_version(deck_id, req.deck_spec, note=req.note)


@router.get("/api/universe/versions/{deck_id}")
def api_list_versions(deck_id: str) -> List[Dict[str, Any]]:
    return list_deck_versions(deck_id)


class StoryRequest(BaseModel):
    title: str
    concept: str
    purpose: str = "Investor Pitch"
    audience: str = "Seed Investors"
    industry: str = "Technology"
    context: str = "Startup Pitch"
    duration_minutes: int = 10
    finance_inputs: Optional[Dict[str, Any]] = None
    use_llm: bool = True


class CoachRequest(BaseModel):
    deck_spec: Dict[str, Any]
    duration_minutes: int = 10
    audience: str = "Competition Judges & Seed Investors"
    use_llm: bool = True


@router.post("/api/universe/story")
def api_universe_story(req: StoryRequest) -> Dict[str, Any]:
    return build_story_deck(**req.model_dump())


@router.post("/api/universe/coach")
def api_universe_coach(req: CoachRequest) -> Dict[str, Any]:
    return generate_coaching_package(**req.model_dump())


@router.post("/api/universe/visual-inspect")
def api_universe_visual_inspect(req: UniverseDeckRequest) -> Dict[str, Any]:
    res = render_themed_pptx(req.model_dump())
    return inspect_pptx_visually(Path(res["filepath"]), deck_spec=req.model_dump())


# --- Pitch Desk Microsoft PowerPoint MCP ---
class PitchGenerateModeRequest(BaseModel):
    deck_spec: Dict[str, Any]
    mode: str = "powerpoint_mcp"  # "powerpoint_mcp" | "python_pptx"
    filename: Optional[str] = None


@router.get("/api/pitch/ppt-mcp/status")
def api_ppt_mcp_status() -> Dict[str, Any]:
    return probe_ppt_mcp_status()


@router.post("/api/pitch/generate-with-mode")
def api_pitch_generate_with_mode(req: PitchGenerateModeRequest) -> Dict[str, Any]:
    try:
        return generate_pitch_desk(req.deck_spec, mode=req.mode, filename=req.filename)
    except PowerPointMCPError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


# --- Offline AI Presentation Creator (Replaces Old Pitch Desk) ---
class AICreatePresentationRequest(BaseModel):
    prompt: str
    render_engine: str = "powerpoint_mcp"
    use_vault: bool = True
    template_id: Optional[str] = None


class AIRetryPresentationRequest(BaseModel):
    spec_path: str
    render_engine: str = "powerpoint_mcp"


class OpenPowerPointRequest(BaseModel):
    filepath: str


class ConversationalEditRequest(BaseModel):
    spec_path: str
    instruction: str = ""
    palette_desc: Optional[str] = None
    typography_desc: Optional[str] = None
    style_desc: Optional[str] = None


class SavePresetRequest(BaseModel):
    name: str
    design: Dict[str, Any]


@router.get("/api/presentations/templates")
def api_presentations_templates(
    category: str = "All Templates",
    q: str = "",
    sort_by: str = "name",
    offline_only: bool = False,
) -> Dict[str, Any]:
    return {
        "categories": TEMPLATE_CATEGORIES,
        "templates": list_templates(category=category, q=q, sort_by=sort_by, offline_only=offline_only),
    }


@router.get("/api/presentations/template-thumb/{template_id}")
def api_presentations_template_thumb(template_id: str) -> FileResponse:
    tpl = get_template(template_id)
    if not tpl or not tpl.get("thumbnail_path") or not Path(tpl["thumbnail_path"]).is_file():
        raise HTTPException(status_code=404, detail="Template thumbnail not found")
    return FileResponse(tpl["thumbnail_path"], media_type="image/png")


@router.post("/api/presentations/templates/upload")
async def api_presentations_upload_template(file: UploadFile = File(...)) -> Dict[str, Any]:
    try:
        raw = await file.read()
        return import_user_template(file.filename or "template.pptx", raw)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/api/presentations/edit")
def api_presentations_edit(req: ConversationalEditRequest) -> Any:
    try:
        return apply_conversational_edit(
            spec_path=req.spec_path,
            instruction=req.instruction,
            palette_desc=req.palette_desc,
            typography_desc=req.typography_desc,
            style_desc=req.style_desc,
        )
    except PowerPointMCPError as exc:
        return JSONResponse(status_code=503, content={"detail": str(exc), "spec_path": req.spec_path})
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/api/presentations/design-options")
def api_presentations_design_options() -> Dict[str, Any]:
    return {
        "palettes": list_palette_presets(),
        "typography": list_typography_presets(),
        "styles": list_visual_styles(),
        "saved_presets": list_design_presets(),
    }


@router.post("/api/presentations/presets")
def api_presentations_save_preset(req: SavePresetRequest) -> Dict[str, Any]:
    try:
        return save_design_preset(req.name, req.design)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/api/presentations/create")
def api_presentations_create(req: AICreatePresentationRequest) -> Any:
    try:
        return create_presentation_from_prompt(
            prompt=req.prompt,
            render_engine=req.render_engine,
            use_vault=req.use_vault,
            template_id=req.template_id,
        )
    except PowerPointMCPError as exc:
        return JSONResponse(
            status_code=503,
            content={
                "detail": str(exc),
                "spec_path": getattr(exc, "spec_path", None),
                "run_dir": getattr(exc, "run_dir", None),
                "report_download_url": getattr(exc, "report_download_url", None),
                "can_retry": bool(getattr(exc, "spec_path", None)),
            },
        )
    except OllamaOfflineError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/api/presentations/retry")
def api_presentations_retry(req: AIRetryPresentationRequest) -> Any:
    try:
        return retry_presentation_from_saved_spec(req.spec_path, render_engine=req.render_engine)
    except PowerPointMCPError as exc:
        return JSONResponse(
            status_code=503,
            content={
                "detail": str(exc),
                "spec_path": req.spec_path,
                "can_retry": True,
            },
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/api/presentations/open")
def api_presentations_open(req: OpenPowerPointRequest) -> Dict[str, Any]:
    try:
        return open_in_powerpoint(req.filepath)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except PowerPointMCPError as exc:
        raise HTTPException(status_code=503, detail=str(exc))


# --- NEC Battle Mode ---
class CommandCenterJudgeRequest(BaseModel):
    module: str = "case_battle"
    scenario_title: str
    scenario_prompt: str
    submission_text: str
    member_ids: Optional[List[str]] = None
    restriction_mode: str = "no_ai_no_internet"
    duration_seconds: int = 1800
    use_llm: bool = True


class CommandCenterTwistRequest(BaseModel):
    case_prompt: str
    use_llm: bool = False


class CommandCenterEcellOpsRequest(BaseModel):
    event_name: str
    expected_footfall: int = 2500
    ticket_price_inr: float = 299.0
    sponsorship_target_inr: float = 350000.0
    fixed_ops_cost_inr: float = 220000.0
    team_size: int = 18
    crisis_scenario: Optional[str] = None


class CommandCenterTeamSeedRequest(BaseModel):
    count: int = 18


class CommandCenterTeamRotateRequest(BaseModel):
    rotation_step: Optional[int] = None
    increment: bool = False


class CommandCenterTeamMemberRequest(BaseModel):
    member_id: Optional[str] = None
    name: str
    primary_role: str
    backup_role: str
    skills: Dict[str, int] = Field(default_factory=dict)
    is_backup: bool = False


class CommandCenterFinalsRequest(BaseModel):
    title: str
    restriction_mode: str = "no_device_pen_paper"
    member_ids: List[str] = Field(default_factory=list)
    round_submissions: List[Dict[str, Any]] = Field(default_factory=list)
    use_llm: bool = True


class CommandCenterVaultRequest(BaseModel):
    title: str
    content: str
    provenance: str = "historical_account"
    source_label: str = "Manual Entry"


@router.get("/api/nec/command-center/overview")
def api_nec_command_center_overview() -> Dict[str, Any]:
    members = list_members()
    step = get_persisted_rotation_step()
    role_info = allocate_and_rotate_roles() if members else None
    return {
        "restriction_modes": RESTRICTION_MODES,
        "arena_formats": ARENA_FORMATS,
        "roles_catalog": ROLES_CATALOG,
        "members": members,
        "rotation_step": step,
        "role_assignments": role_info,
        "dashboard": get_performance_dashboard(),
        "vault_entries": list_vault_entries(),
        "finals_runs": list_finals_runs(limit=15),
        "attempts": list_attempts(limit=25),
    }


@router.post("/api/nec/command-center/judge-evaluate")
def api_nec_command_center_judge(req: CommandCenterJudgeRequest) -> Dict[str, Any]:
    return evaluate_submission_with_judge(
        module=req.module,
        scenario_title=req.scenario_title,
        scenario_prompt=req.scenario_prompt,
        submission_text=req.submission_text,
        member_ids=req.member_ids,
        restriction_mode=req.restriction_mode,
        duration_seconds=req.duration_seconds,
        use_llm=req.use_llm,
    )


@router.post("/api/nec/command-center/twist")
def api_nec_command_center_twist(req: CommandCenterTwistRequest) -> Dict[str, Any]:
    return generate_surprise_twist(req.case_prompt, use_llm=req.use_llm)


@router.post("/api/nec/command-center/ecell-ops")
def api_nec_command_center_ecell_ops(req: CommandCenterEcellOpsRequest) -> Dict[str, Any]:
    return run_ecell_operations_plan(
        event_name=req.event_name,
        expected_footfall=req.expected_footfall,
        ticket_price_inr=req.ticket_price_inr,
        sponsorship_target_inr=req.sponsorship_target_inr,
        fixed_ops_cost_inr=req.fixed_ops_cost_inr,
        team_size=req.team_size,
        crisis_scenario=req.crisis_scenario,
    )


@router.post("/api/nec/command-center/team/seed")
def api_nec_command_center_team_seed(req: CommandCenterTeamSeedRequest) -> Dict[str, Any]:
    members = seed_team_roster(count=req.count)
    return {"count": len(members), "members": members}


@router.post("/api/nec/command-center/team/rotate")
def api_nec_command_center_team_rotate(req: CommandCenterTeamRotateRequest) -> Dict[str, Any]:
    return allocate_and_rotate_roles(rotation_step=req.rotation_step, increment=req.increment)


@router.post("/api/nec/command-center/team/member")
def api_nec_command_center_team_member(req: CommandCenterTeamMemberRequest) -> Dict[str, Any]:
    return upsert_member(
        name=req.name,
        primary_role=req.primary_role,
        backup_role=req.backup_role,
        skills=req.skills,
        is_backup=req.is_backup,
        member_id=req.member_id,
    )


@router.post("/api/nec/command-center/finals")
def api_nec_command_center_finals(req: CommandCenterFinalsRequest) -> Dict[str, Any]:
    return run_finals_simulation(
        title=req.title,
        restriction_mode=req.restriction_mode,
        member_ids=req.member_ids,
        round_submissions=req.round_submissions,
        use_llm=req.use_llm,
    )


@router.post("/api/nec/command-center/vault")
def api_nec_command_center_vault(req: CommandCenterVaultRequest) -> Dict[str, Any]:
    return ingest_nec_knowledge(
        title=req.title,
        content=req.content,
        provenance=req.provenance,
        source_label=req.source_label,
    )


# --- Knowledge Vault ---


# --- HTML Editorial Deck Export (human-designed single-file HTML) ---
from presentations.html_deck import render_html_deck  # noqa: E402


class HtmlDeckRequest(BaseModel):
    deck_spec: Dict[str, Any]
    filename: Optional[str] = None
    palette_id: Optional[str] = None


@router.post("/api/deck/html")
def api_deck_html(req: HtmlDeckRequest) -> Dict[str, Any]:
    return render_html_deck(req.deck_spec, filename=req.filename, palette_id=req.palette_id)


# --- Presentation Intelligence Engine V2 ---
from presentations.intelligence.orchestrator import run_intelligence_engine  # noqa: E402


class IntelligenceDeckRequest(BaseModel):
    prompt: str
    template_path: Optional[str] = None       # existing .pptx for Mode B editing
    editing_scope: Optional[str] = None       # e.g. "slides 3-8"
    render_engine: str = "powerpoint_mcp"     # powerpoint_mcp | python_pptx (explicit opt-in)
    slide_count: Optional[int] = None


@router.post("/api/presentations/intelligence")
def api_presentation_intelligence(req: IntelligenceDeckRequest) -> Dict[str, Any]:
    """V2 engine: research → evidence ledger → per-slide content → chart audit → render → report."""
    try:
        return run_intelligence_engine(
            req.prompt,
            template_path=req.template_path,
            editing_scope=req.editing_scope,
            render_engine=req.render_engine,
            slide_count=req.slide_count,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except PowerPointMCPError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Intelligence engine failed: {exc}")
