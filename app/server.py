from contextlib import asynccontextmanager
from datetime import datetime
import json as _json
import os
import hashlib
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from urllib.parse import urlparse

from agents.startup_lab import STARTUP_MODULES, run_startup_lab
from core.config import settings
from core.database import db
from core.resource_manager import apply_offline_environment, apply_ollama_environment, resource_manager
from finance.engine import (
    FinancialInputs,
    compute_financial_model,
    export_financial_workbook,
    verify_financial_model,
)
from inference.engine_router import inference_router
from inference.mlx_client import mlx_client
from inference.ollama_client import OllamaOfflineError, ollama_client
from nec.engine import load_practice_cases, solve_nec_challenge
from nec.workflow import (
    _parse_json_safe,
    create_workflow,
    export_workflow_deliverables,
    get_workflow,
    list_workflows,
    run_stage,
    update_and_approve_stage,
)
from presentations.chat_intent import (
    build_deck_failure,
    build_deck_summary,
    build_edit_summary,
    clarification_question,
    deck_payload,
    detect_slide_count,
    extract_pptx_path,
    extract_topic,
    is_deck_edit_request,
    is_presentation_request,
    references_context,
)
from presentations.generator import create_docx, create_pptx, export_to_pdf
from research.engine import run_deep_research
from retrieval.engine import retrieval_engine
from retrieval.procedure_router import format_procedure_context, route_query_procedures
from training.lab import (
    create_starter_business_dataset,
    list_adapters,
    prepare_instruction_dataset,
    run_lora_training,
)
from tools_hub.mcp_client import call_mcp_tool, list_local_mcp_servers, list_mcp_tools
from tools_hub.registry import add_repo, discover_skills, list_installed_tools, list_repos, run_rtk_command

apply_offline_environment()
apply_ollama_environment()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if retrieval_engine.stats()["total_documents"] == 0:
        retrieval_engine.index_directory(settings.KNOWLEDGE_LIBRARY_DIR)
    yield


app = FastAPI(title=settings.APP_NAME, version=settings.APP_VERSION, lifespan=lifespan)

static_dir = settings.BASE_DIR / "ui" / "static"
static_dir.mkdir(parents=True, exist_ok=True)
app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

from app.studio_router import router as studio_router  # noqa: E402

app.include_router(studio_router)


@app.middleware("http")
async def no_cache_ui_middleware(request: Request, call_next):
    """Prevent stale browser caching of HTML/JS/CSS on localhost:8000."""
    response = await call_next(request)
    if request.url.path == "/" or request.url.path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        response.headers["Pragma"] = "no-cache"
    return response


def _is_allowed_ws_origin(origin: Optional[str]) -> bool:
    if not origin:
        return True
    parsed = urlparse(origin)
    return parsed.hostname in ("127.0.0.1", "localhost", "::1")


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket) -> None:
    origin = websocket.headers.get("origin")
    if not _is_allowed_ws_origin(origin):
        await websocket.close(code=1008)
        return
    await websocket.accept()
    await websocket.send_json({"type": "status", "app": settings.APP_NAME, "offline_mode": settings.OFFLINE_MODE})
    try:
        while True:
            raw = await websocket.receive_text()
            if raw.startswith("{"):
                try:
                    req_data = _json.loads(raw)
                    if req_data.get("action") == "ask" and req_data.get("message"):
                        import asyncio
                        await websocket.send_json({"type": "stage", "status": "retrieving"})
                        hits = await asyncio.to_thread(retrieval_engine.search, req_data["message"], 4)
                        ctx = "\n\n".join(f"[{h['filename']}, p.{h['page_number']}]\n{h['text']}" for h in hits)
                        prompt = f"Local Context:\n{ctx}\n\nQuestion: {req_data['message']}" if ctx else req_data["message"]
                        backend = req_data.get("backend") or db.get_setting("active_backend", settings.DEFAULT_BACKEND)
                        model = req_data.get("model") or db.get_setting("active_model", settings.DEFAULT_MODEL)
                        await websocket.send_json({"type": "stage", "status": "generating"})
                        res = await asyncio.to_thread(
                            inference_router.generate,
                            prompt,
                            backend=backend,
                            model=model,
                            fallback_to_ollama=(backend != "airllm"),
                        )
                        await websocket.send_json({
                            "type": "done",
                            "reply": res.get("response", ""),
                            "model": res.get("model", ""),
                            "backend": res.get("backend", backend),
                            "tokens_per_sec": res.get("tokens_per_sec", 0.0),
                        })
                        continue
                    if req_data.get("action") == "council" and req_data.get("topic"):
                        import asyncio
                        await websocket.send_json({"type": "council_stage", "stage": "running", "detail": "Starting 3-role local Council..."})
                        council_res = await asyncio.to_thread(
                            _execute_local_council,
                            CouncilRequest(
                                topic=req_data["topic"],
                                model=req_data.get("model"),
                                backend=req_data.get("backend") or settings.DEFAULT_BACKEND,
                                use_rag=bool(req_data.get("use_rag", True)),
                            ),
                        )
                        await websocket.send_json({"type": "council_done", **council_res})
                        continue
                except Exception as exc:
                    await websocket.send_json({"type": "error", "detail": str(exc)})
                    continue
            await websocket.send_json({"type": "ack", "echo": raw[:200]})
    except WebSocketDisconnect:
        pass


# --- Request Models ---
class ChatRequest(BaseModel):
    message: str
    conversation_id: Optional[str] = None
    model: Optional[str] = None
    backend: str = settings.DEFAULT_BACKEND
    use_rag: bool = True
    mode: str = "coach"  # "coach" | "chat" | "council" | "agent"
    attachments: Optional[List[str]] = None  # filenames saved via /api/attachments


class ModelSwitchRequest(BaseModel):
    model: str
    backend: str = settings.DEFAULT_BACKEND


class ModelPullRequest(BaseModel):
    model: str
    confirm_download: bool = True


class CouncilRequest(BaseModel):
    topic: str
    model: Optional[str] = None
    backend: str = settings.DEFAULT_BACKEND
    use_rag: bool = True


class ResearchRequest(BaseModel):
    question: str
    model: Optional[str] = None
    export_docx: bool = False


class StartupLabRequest(BaseModel):
    startup_name: str
    idea_description: str
    module_type: str
    target_market: str = "India"
    model: Optional[str] = None


class FinanceRequest(BaseModel):
    business_name: str = "Venture Alpha"
    currency: str = "INR"
    months: int = 12
    initial_cash: float = 500000.0
    starting_customers: int = 50
    monthly_new_customers: int = 25
    monthly_churn_rate: float = 0.04
    price_per_unit: float = 2000.0
    variable_cost_per_unit: float = 500.0
    fixed_monthly_opex: float = 120000.0
    monthly_marketing_spend: float = 40000.0
    tax_rate: float = 0.25
    export_xlsx: bool = True


class PitchRequest(BaseModel):
    title: str
    subtitle: str = "Executive Presentation"
    deck_type: str = "pitch_deck"
    slides: List[Dict[str, Any]]
    export_pdf: bool = False


class DocxRequest(BaseModel):
    title: str
    sections: List[Dict[str, Any]]
    export_pdf: bool = False


class NecSolveRequest(BaseModel):
    prompt_text: str = ""
    mode: str = "case_solver"
    case_id: Optional[str] = None
    case_title: Optional[str] = None
    duration_minutes: int = 30
    model: Optional[str] = None
    generate_exports: bool = True


class SearchRequest(BaseModel):
    query: str
    top_k: int = 6
    category: Optional[str] = None


class BenchmarkRequest(BaseModel):
    model: str
    num_ctx: int = 8192


class TrainingRunRequest(BaseModel):
    dataset_name: str = "starter_business"
    iters: int = 20
    lora_layers: int = 4


class SettingUpdateRequest(BaseModel):
    key: str
    value: Any


# --- Startup Hook handled via lifespan ---


# --- UI Entry ---
@app.get("/", response_class=HTMLResponse)
def serve_ui() -> HTMLResponse:
    index_file = settings.BASE_DIR / "ui" / "index.html"
    if not index_file.exists():
        return HTMLResponse("<h1>V Business Intelligence UI not found</h1>", status_code=404)
    return HTMLResponse(index_file.read_text(encoding="utf-8"))


# --- System & Status ---
@app.get("/api/ping")
def ping() -> Dict[str, str]:
    return {"status": "ok"}


@app.get("/api/status")
def get_status() -> Dict[str, Any]:
    from inference.airllm_adapter import airllm_adapter
    ollama_ok = ollama_client.is_healthy()
    ollama_models = [m.get("name") or m.get("model") for m in ollama_client.list_models() if (m.get("name") or m.get("model"))]
    running_models = ollama_client.get_running_models()
    mlx_ok = mlx_client.is_available()
    mlx_models = mlx_client.list_local_models()
    airllm_ok = airllm_adapter.is_available()
    airllm_models = airllm_adapter.list_local_models()
    active_backend = db.get_setting("active_backend", settings.DEFAULT_BACKEND)
    active_model = db.get_setting("active_model", settings.DEFAULT_MODEL)
    return {
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "offline_mode": settings.OFFLINE_MODE,
        "default_backend": settings.DEFAULT_BACKEND,
        "active_backend": active_backend,
        "active_model": active_model,
        "ollama_healthy": ollama_ok,
        "installed_models": ollama_models,
        "running_models": running_models,
        "mlx_ready": mlx_ok,
        "mlx_models": mlx_models,
        "airllm_ready": airllm_ok,
        "airllm_models": airllm_models,
        "system": resource_manager.get_system_stats(),
        "knowledge": retrieval_engine.stats(),
        "generated_files_count": len(db.list_generated_files(limit=100)),
    }


@app.get("/api/system/powerpoint")
def powerpoint_status() -> Dict[str, Any]:
    """PowerPoint MCP readiness — used by the VBI app and Quick Access to
    show a setup button when PowerPoint.app or the ppt-mcp bridge is missing."""
    from pathlib import Path as _P
    from presentations.ppt_mcp_client import find_powerpoint_app

    repo_root = _P(__file__).resolve().parent.parent
    app_path = find_powerpoint_app()
    ppt_mcp = repo_root / ".venv_ppt_mcp" / "bin" / "ppt-mcp"
    mcp_ready = ppt_mcp.exists() and os.access(ppt_mcp, os.X_OK)
    return {
        "powerpoint_installed": app_path is not None,
        "powerpoint_app_path": str(app_path) if app_path else None,
        "ppt_mcp_installed": mcp_ready,
        "ready": app_path is not None and mcp_ready,
        "store_url": "https://apps.apple.com/us/search?term=Microsoft%20PowerPoint",
        "setup_script": str(repo_root / "scripts" / "setup_powerpoint_mcp.sh"),
    }


@app.get("/api/backends")
def list_backends() -> Dict[str, Any]:
    return inference_router.list_backends()


_HARDWARE_COOKBOOK_CATALOG = [
    {
        "model": "qwen3:14b",
        "backend": "ollama",
        "tier": "10-12 GB Sweet Spot (Primary)",
        "weights_gb": 9.3,
        "estimated_ram_gb": 11.0,
        "recommended_num_ctx": 4096,
        "speed_hint": "18-26 tok/s",
        "best_for": "NEC Strategy, Deep Reasoning, Complex BI",
    },
    {
        "model": "phi4:14b",
        "backend": "ollama",
        "tier": "10-12 GB Sweet Spot (Logic/Math)",
        "weights_gb": 9.1,
        "estimated_ram_gb": 11.0,
        "recommended_num_ctx": 4096,
        "speed_hint": "18-25 tok/s",
        "best_for": "Quantitative Finance, Logic, Case Solving",
    },
    {
        "model": "gemma3:12b",
        "backend": "ollama",
        "tier": "10-12 GB Sweet Spot (Multimodal)",
        "weights_gb": 8.1,
        "estimated_ram_gb": 10.2,
        "recommended_num_ctx": 4096,
        "speed_hint": "22-30 tok/s",
        "best_for": "Synthesis, Long Context, Multilingual",
    },
    {
        "model": "mistral-nemo:12b",
        "backend": "ollama",
        "tier": "Safe 10 GB Headroom",
        "weights_gb": 7.6,
        "estimated_ram_gb": 9.8,
        "recommended_num_ctx": 4096,
        "speed_hint": "24-34 tok/s",
        "best_for": "Fast Business Writing & Pitch Drafts",
    },
    {
        "model": "qwen2.5-coder:7b",
        "backend": "ollama",
        "tier": "Fast Tooling / Code",
        "weights_gb": 4.7,
        "estimated_ram_gb": 6.2,
        "recommended_num_ctx": 4096,
        "speed_hint": "35-50 tok/s",
        "best_for": "SQL, Python Finance Checks, Code",
    },
    {
        "model": "qwen2.5:1.5b",
        "backend": "ollama",
        "tier": "Instant Utility / Draft",
        "weights_gb": 1.0,
        "estimated_ram_gb": 1.8,
        "recommended_num_ctx": 4096,
        "speed_hint": "90-110 tok/s",
        "best_for": "Instant MCP Routing & Quick Queries",
    },
]


@app.get("/api/models/cookbook")
def get_models_cookbook() -> Dict[str, Any]:
    """Odysseus-inspired hardware-aware 16 GB Unified RAM model cookbook."""
    installed = {
        (m.get("name") or m.get("model")): m
        for m in ollama_client.list_models()
        if (m.get("name") or m.get("model"))
    }
    running_names = {
        (m.get("name") or m.get("model"))
        for m in ollama_client.get_running_models()
        if (m.get("name") or m.get("model"))
    }
    active_model = db.get_setting("active_model", settings.DEFAULT_MODEL)
    sys_stats = resource_manager.get_system_stats()

    items = []
    for entry in _HARDWARE_COOKBOOK_CATALOG:
        name = entry["model"]
        is_inst = name in installed or f"{name}:latest" in installed
        is_run = name in running_names or f"{name}:latest" in running_names
        items.append({
            **entry,
            "installed": is_inst,
            "running": is_run,
            "active": active_model == name,
            "fits_12gb_budget": entry["estimated_ram_gb"] <= settings.MODEL_RAM_BUDGET_GB,
        })

    return {
        "ram_budget_gb": settings.MODEL_RAM_BUDGET_GB,
        "total_ram_gb": settings.TOTAL_RAM_GB,
        "active_model": active_model,
        "active_backend": db.get_setting("active_backend", settings.DEFAULT_BACKEND),
        "system": sys_stats,
        "mlx_models": mlx_client.list_local_models(),
        "models": items,
    }


@app.post("/api/models/switch")
def switch_active_model(req: ModelSwitchRequest) -> Dict[str, Any]:
    """Switch active model/backend safely, unloading prior models to protect 16 GB RAM."""
    if req.backend not in ("ollama", "mlx", "airllm"):
        raise HTTPException(status_code=400, detail="Unsupported backend. Use 'ollama', 'mlx', or 'airllm'.")
    ollama_client.unload_all_models()
    mlx_client.unload()
    db.set_setting("active_model", req.model)
    db.set_setting("active_backend", req.backend)
    return {
        "status": "switched",
        "active_model": req.model,
        "active_backend": req.backend,
    }


@app.post("/api/models/pull")
def pull_ollama_model(req: ModelPullRequest) -> Dict[str, Any]:
    """Explicitly pull a model via the local Ollama daemon (requires confirm_download=True)."""
    if not req.confirm_download:
        raise HTTPException(status_code=400, detail="Explicit confirm_download=True required to pull a model.")
    try:
        res = ollama_client.pull_model(req.model)
        return {"status": "pulled", "model": req.model, "detail": res}
    except OllamaOfflineError as exc:
        raise HTTPException(status_code=503, detail=str(exc))


@app.get("/api/offline/doctor")
def offline_doctor() -> Dict[str, Any]:
    """Verify 100% offline readiness + 16 GB RAM / 512 GB SSD hardware health."""
    from inference.airllm_adapter import airllm_adapter
    from tools_hub.mcp_client import list_local_mcp_servers

    sys_stats = resource_manager.get_system_stats()
    can_run, run_msg = resource_manager.check_can_run(required_free_gb=1.5)
    checks = {
        "offline_mode_enforced": bool(settings.OFFLINE_MODE and not settings.ALLOW_EXTERNAL_NETWORK),
        "hf_offline_env": os.environ.get("HF_HUB_OFFLINE") == "1" and os.environ.get("TRANSFORMERS_OFFLINE") == "1",
        "ollama_healthy": ollama_client.is_healthy(),
        "ollama_flash_attention": os.environ.get("OLLAMA_FLASH_ATTENTION") == "1",
        "ollama_kv_cache_q8": os.environ.get("OLLAMA_KV_CACHE_TYPE") == "q8_0",
        "local_embeddings_ready": settings.EMBEDDING_LOCAL_PATH.exists(),
        "airllm_mlx_ready": airllm_adapter.is_available() and any(
            (settings.BASE_DIR / "models" / "airllm").glob("*")) if (settings.BASE_DIR / "models" / "airllm").exists() else False,
        "tesseract_installed": bool(shutil.which("tesseract")),
        "powerpoint_mcp_ready": any(s["name"] == "powerpoint-mcp" and s["offline_allowed"] for s in list_local_mcp_servers()),
        "ram_16gb_ok": sys_stats["ram_percent"] < settings.RAM_CRITICAL_PERCENT,
        "swap_ok": sys_stats["swap_used_gb"] < settings.MAX_SWAP_GB,
        "ssd_512gb_ok": sys_stats["disk_free_gb"] >= settings.MIN_FREE_DISK_GB,
    }
    return {
        "all_ok": all(checks.values()) and can_run,
        "resource_status": run_msg,
        "hardware_profile": "16GB Safe Mode" if sys_stats["ram_total_gb"] <= 16.5 else "24GB+ Pro Mode",
        "recommended_model": settings.DEFAULT_MODEL,
        "limits": {
            "ram_cap_gb": settings.TOTAL_RAM_GB,
            "ssd_cap_gb": settings.TOTAL_SSD_GB,
            "min_free_ssd_gb": settings.MIN_FREE_DISK_GB,
            "max_swap_gb": settings.MAX_SWAP_GB,
            "default_num_ctx": settings.DEFAULT_NUM_CTX,
            "max_num_ctx": settings.MAX_NUM_CTX,
        },
        "system": sys_stats,
        "checks": checks,
    }


@app.post("/api/models/unload")
def unload_models() -> Dict[str, Any]:
    ollama_client.unload_all_models()
    return {"status": "unloaded", "running_models": ollama_client.get_running_models()}


@app.post("/api/models/warmup")
def warmup_model() -> Dict[str, Any]:
    """Load the active model into RAM with a 1-token probe."""
    model = db.get_setting("active_model", settings.DEFAULT_MODEL)
    res = ollama_client.generate(prompt="ok", model=model, num_ctx=settings.DEFAULT_NUM_CTX, max_tokens=1)
    return {"status": "warmed", "model": model, "running_models": ollama_client.get_running_models()}


class PresenceRequest(BaseModel):
    state: str  # "open" | "closed"


@app.post("/api/system/presence")
def set_presence(req: PresenceRequest) -> Dict[str, Any]:
    """GUI window lifecycle — lets background jobs (distill) sleep when app is closed."""
    db.set_setting("app_open", "1" if req.state == "open" else "0")
    return {"status": "saved", "app_open": req.state == "open"}


@app.post("/api/system/optimize")
def optimize_system() -> Dict[str, Any]:
    """Free temporary files, run Python GC, unload stray models, and return fresh 16GB/512GB stats."""
    import gc
    from inference.engine_router import inference_router

    if resource_manager._active_workload is not None:
        raise HTTPException(status_code=409, detail="Inference or training active — wait before optimizing caches.")

    inference_router.mlx.unload()
    ollama_client.unload_all_models()
    removed_tmp = 0
    if settings.OUTPUTS_DIR.exists():
        for tmp in settings.OUTPUTS_DIR.glob("_tmp_*"):
            try:
                tmp.unlink()
                removed_tmp += 1
            except Exception:
                pass
    gc.collect()
    return {
        "status": "optimized",
        "removed_temp_files": removed_tmp,
        "system": resource_manager.get_system_stats(),
    }


@app.post("/api/models/benchmark")
def benchmark_model(req: BenchmarkRequest) -> Dict[str, Any]:
    try:
        return ollama_client.benchmark_model(model=req.model, num_ctx=req.num_ctx)
    except OllamaOfflineError as exc:
        raise HTTPException(status_code=503, detail=str(exc))


@app.post("/api/settings")
def update_setting(req: SettingUpdateRequest) -> Dict[str, Any]:
    db.set_setting(req.key, req.value)
    return {"status": "saved", "key": req.key, "value": req.value}


NORMAL_CHAT_SYSTEM = (
    "You are a helpful, sharp assistant running locally on the user's Mac. "
    "Answer directly and naturally like a normal LLM chat: be concise unless depth is needed, "
    "use markdown when it helps, admit uncertainty, and do not force business/NEC framing "
    "unless the user asks for it."
)

# Distilled from frontier-model teach-ins (Gemini + ChatGPT, Dec 2026).
# Behavioral rules every coach/agent reply must follow.
REPLY_CRAFT = (
    "\nREPLY CRAFT (frontier-standard, mandatory for substantive answers):\n"
    "A. STRUCTURE: Lead with a 1-3 sentence verdict/thesis, then Context & Diagnosis, "
    "Strategic Analysis (options + economics + trade-offs), Recommendation, Execution "
    "(prioritized actions/owners/milestones), Risks & Validation. Use clean natural headings "
    "(never echo internal labels like 'A. STRUCTURE:' or 'B. MARKDOWN TABLE:').\n"
    "B. FORMAT: prose for causality, bullets for distinct risks/actions, tables for 3+ option "
    "comparisons, numbered lists for sequences, plain-text equations (NEVER use LaTeX $$/\\frac/\\text — write 1,180 / 1.18 = ₹1,000 so Apple Notes renders cleanly).\n"
    "C. MATH & REALISM: For unit-economics or financial questions, verify every intermediate step (Net Rev ex-GST, COGS, Shipping, RTO, CM1, CM2, CM3) BEFORE stating numbers in your Verdict — every Verdict number must match the table, and 6-month targets must be realistic (e.g. NRR 92% -> 102-105%, not >130%). Never copy dollar/rupee numbers from retrieved examples into a different sector; always match the user's exact sector and verify Ratio = Numerator / Denominator.\n"
    "D. SLIDE TITLES: Whenever outlining slides, write conclusion-driven Action Titles stating the insight + number (e.g. '24% annual logo churn drains ₹1.15 Cr ARR'), never generic topic labels.\n"
    "E. EPISTEMIC TAGS: label non-obvious figures inline — [FACT] verified/retrieved, "
    "[BENCHMARK] industry standard from vault, [ASSUMPTION] modeled estimate (state sensitivity), "
    "[HYPOTHETICAL] illustrative only. If vault has no data, say so — never fabricate citations.\n"
    "F. DATA DISCIPLINE: INR with L/Cr for Indian cases; pair absolutes with ratios; round "
    "operational metrics to 1 decimal; separate revenue/gross profit/EBITDA/net profit/cash; "
    "LTV must be contribution-based, not revenue-based; cite sources as [filename, p.X].\n"
    "G. TONE: conclusion first, precise terminology, no motivational filler, name trade-offs, "
    "every claim must be defensible in front of a skeptical NEC judge."
)

AGENT_SYSTEM = (
    "You are VBI Agent, an autonomous local business-intelligence agent with access to deterministic tools. "
    "You may call tools to compute exact numbers or search the knowledge vault, then answer.\n\n"
    "AVAILABLE TOOLS (call at most one per reply):\n"
    "1. calc — deterministic business formulas (CAC, LTV, payback, break-even, TAM/SAM/SOM, GST, margins, NEC score).\n"
    "   args: {\"formula\": \"<formula_id or natural description>\", \"params\": {\"<param>\": <number>, ...}}\n"
    "   Example: {\"tool\": \"calc\", \"arguments\": {\"formula\": \"ltv_cac\", \"params\": {\"arpu\": 500, \"gross_margin_pct\": 70, \"monthly_churn_pct\": 5, \"cac\": 3000}}}\n"
    "   If unsure of param names, first call {\"tool\": \"list_formulas\", \"arguments\": {}}.\n"
    "2. vault_search — search the local Knowledge Vault (business playbooks, PDFs, NEC guides, skills, council distillations).\n"
    "   args: {\"query\": \"<search query>\", \"top_k\": 4}\n"
    "3. list_formulas — list all registered calculator formulas and their parameters.\n"
    "4. read_skill — read a VBI skill's instructions from skills/<skill_name>/SKILL.md (e.g. 'pitch-deck-editorial', 'nec-iitb-prep', 'financial-projections', 'startup-validation').\n"
    "   args: {\"skill_name\": \"<folder_name>\"}\n"
    "5. make_presentation — build a full editable PowerPoint (.pptx + .pdf) with Strategic Thinking, tables, funnels, and charts.\n"
    "   args: {\"prompt\": \"<topic and visual instructions>\", \"slide_count\": 7}\n"
    "6. mcp_list — list available tools on a local MCP server (e.g. 'powerpoint-mcp').\n"
    "   args: {\"server_name\": \"powerpoint-mcp\"}\n"
    "7. mcp_call — invoke a tool on a local MCP server (e.g. 'powerpoint-mcp' -> 'pptx_create_deck', 'pptx_add_slide', 'pptx_inspect_deck').\n"
    "   args: {\"server_name\": \"powerpoint-mcp\", \"tool_name\": \"<tool>\", \"arguments\": {...}}\n"
    "8. generate_image — generate a bespoke local AI image (Z-Image-Turbo 4-bit MLX) and save as PNG.\n"
    "   args: {\"prompt\": \"<vivid visual description, no text in image>\", \"width\": 768, \"height\": 512}\n\n"
    "PROTOCOL: Reply with EXACTLY ONE JSON object and nothing else:\n"
    "- To call a tool: {\"tool\": \"<name>\", \"arguments\": {...}}\n"
    "- To finish: {\"answer\": \"<your final markdown answer>\"}\n"
    "Rules: extract ALL numbers the user gave into calc params; never invent tool results; "
    "use vault_search for factual/NEC questions; use calc for ANY arithmetic or unit-economics question; "
    "the final answer must cite tool outputs, label figures with epistemic tags, and follow the REPLY CRAFT structure.\n"
    + REPLY_CRAFT
)

_AGENT_MAX_STEPS = 6


def _agent_execute_tool(name: str, args: Dict[str, Any]) -> Dict[str, Any]:
    """Execute one agent tool deterministically. Returns a JSON-serializable result."""
    try:
        if name == "calc":
            from finance.calculator_tool import run_calculator_tool
            return run_calculator_tool(str(args.get("formula", "")), args.get("params") or {})
        if name == "list_formulas":
            from finance.calculator_tool import list_calculator_tools
            return {"formulas": list_calculator_tools()}
        if name == "vault_search":
            hits = retrieval_engine.search(str(args.get("query", "")), top_k=int(args.get("top_k", 4)))
            return {"results": [
                {"filename": h["filename"], "page": h["page_number"], "text": h["text"][:700]}
                for h in hits
            ]}
        if name == "read_skill":
            sname = str(args.get("skill_name", "")).strip().strip("/")
            sp = settings.BASE_DIR / "skills" / sname / "SKILL.md"
            if not sp.exists():
                avail = [p.parent.name for p in (settings.BASE_DIR / "skills").glob("*/SKILL.md")]
                return {"error": f"Skill '{sname}' not found", "available": avail}
            return {"skill": sname, "content": sp.read_text(encoding="utf-8", errors="ignore")[:3500]}
        if name == "make_presentation":
            from presentations.intelligence.orchestrator import run_intelligence_engine
            res = run_intelligence_engine(
                str(args.get("prompt", "")),
                slide_count=args.get("slide_count"),
                render_engine="python_pptx",
            )
            return {
                "success": res.get("success", True),
                "filepath": res.get("filepath"),
                "pdf_filepath": res.get("pdf_filepath"),
                "title": res.get("title"),
                "slide_count": res.get("slide_count"),
                "charts_created": (res.get("chart_audit") or {}).get("charts_kept", 0),
            }
        if name == "mcp_list":
            return list_mcp_tools(str(args.get("server_name", "powerpoint-mcp")))
        if name == "mcp_call":
            return call_mcp_tool(
                str(args.get("server_name", "powerpoint-mcp")),
                str(args.get("tool_name", "")),
                args.get("arguments") or {},
            )
        if name == "generate_image":
            from presentations.image_gen import generate_single_image
            return generate_single_image(
                str(args.get("prompt", "")),
                width=int(args.get("width") or 768),
                height=int(args.get("height") or 512),
                steps=int(args.get("steps") or 8),
            )
        return {"error": f"unknown tool '{name}'"}
    except Exception as exc:
        return {"error": str(exc)}


def _parse_agent_reply(text: str) -> Optional[Dict[str, Any]]:
    """Extract the first JSON object from a model reply."""
    if not text:
        return None
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end <= start:
        return None
    try:
        obj = _json.loads(text[start:end + 1])
        return obj if isinstance(obj, dict) else None
    except Exception:
        return None


def _run_agent_loop(req: ChatRequest, model: str, conv_id: str) -> Dict[str, Any]:
    """Agentic mode: model plans -> calls deterministic tools -> synthesizes answer."""
    history = _budgeted_history(conv_id)
    messages: List[Dict[str, str]] = [{"role": "system", "content": AGENT_SYSTEM}]
    for h in history:
        messages.append({"role": h["role"], "content": h["content"]})
    messages.append({"role": "user", "content": req.message})

    att_text, att_images = _attachment_payload(req)
    if att_text:
        req.message = f"{req.message}\n\n[Attachments]\n{att_text}"
    trace: List[Dict[str, Any]] = []
    reply_text = ""
    used_model = model
    for _step in range(_AGENT_MAX_STEPS):
        res = inference_router.chat(
            messages=messages,
            backend=req.backend,
            model=model,
            fallback_to_ollama=(req.backend != "airllm"),
            num_ctx=settings.DEFAULT_NUM_CTX,
            images=att_images or None,
            max_tokens=2400,
        )
        used_model = res.get("model", model)
        raw = res.get("message") or res.get("response", "")
        obj = _parse_agent_reply(raw)
        if obj and "answer" in obj:
            reply_text = str(obj["answer"])
            break
        if obj and "tool" in obj:
            tname = str(obj["tool"])
            targs = obj.get("arguments") or obj.get("args") or {}
            if not isinstance(targs, dict):
                targs = {}
            result = _agent_execute_tool(tname, targs)
            trace.append({"tool": tname, "arguments": targs, "result": result})
            messages.append({"role": "assistant", "content": raw})
            messages.append({"role": "user", "content": f"Tool result ({tname}): {_json.dumps(result)[:4000]}\nNow reply with your next tool call JSON or your final answer JSON."})
            continue
        # Unparseable -> treat as final answer to avoid loops
        reply_text = raw.strip() or "I could not complete the request."
        break
    else:
        reply_text = reply_text or "Agent reached the step limit. Please rephrase or narrow the request."

    citations: List[Dict[str, Any]] = []
    if req.use_rag:
        hits = retrieval_engine.search(req.message, top_k=3)
        citations = [{"filename": h["filename"], "page_number": h["page_number"], "score": h["score"]} for h in hits]

    db.save_message(conv_id, req.message[:60], used_model, "user", req.message)
    db.save_message(conv_id, req.message[:60], used_model, "assistant", reply_text, citations)
    return {
        "conversation_id": conv_id,
        "backend": req.backend,
        "model": used_model,
        "reply": reply_text,
        "citations": citations,
        "agent_trace": trace,
        "tokens_per_sec": 0.0,
    }


_TOK_ENC = None


def _tok_count(text: str) -> int:
    """ Accurate-ish token count via tiktoken cl100k (close to Gemma's tokenizer)."""
    global _TOK_ENC
    if _TOK_ENC is None:
        try:
            import tiktoken
            _TOK_ENC = tiktoken.get_encoding("cl100k_base")
        except Exception:
            _TOK_ENC = False
    if _TOK_ENC is False:
        return max(1, len(text) // 4)
    return len(_TOK_ENC.encode(text or ""))


def _truncate_tokens(text: str, max_tokens: int) -> str:
    global _TOK_ENC
    if _TOK_ENC is None:
        _tok_count("")
    if _TOK_ENC is False:
        return text[: max_tokens * 4]
    toks = _TOK_ENC.encode(text or "")
    if len(toks) <= max_tokens:
        return text
    return _TOK_ENC.decode(toks[:max_tokens])


# Prompt budgets (tokens) — prompt + generation must stay under num_ctx=8192.
RAG_TOKEN_BUDGET = 1200
HISTORY_TOKEN_BUDGET = 900

_SKILL_TRIGGERS = {
    "nec-iitb-prep": ("nec", "iit", "e-cell", "ecell", "e-summit", "eureka", "advanced track", "basic track"),
    "financial-projections": ("finance", "financial", "unit economics", "cm1", "cm2", "cm3", "ltv", "cac", "burn", "runway", "ebitda", "ccc", "projection"),
    "pitch-deck-editorial": ("ppt", "pptx", "powerpoint", "slide", "deck", "pitch"),
    "startup-validation": ("startup", "validate", "validation", "mvp", "gtm", "customer discovery", "pivot", "kirana", "d2c", "saas"),
}


def _load_matching_skills(query: str) -> str:
    q = (query or "").lower()
    skills_dir = settings.BASE_DIR / "skills"
    snippets: List[str] = []
    for slug, keys in _SKILL_TRIGGERS.items():
        if any(k in q for k in keys):
            sp = skills_dir / slug / "SKILL.md"
            if sp.exists():
                try:
                    txt = sp.read_text(encoding="utf-8", errors="ignore").strip()[:600]
                    snippets.append(f"[Skill: {slug}]\n{txt}")
                except Exception:
                    pass
    return "\n\n".join(snippets[:1])


def _build_vbi_context(query: str, use_rag: bool) -> tuple[str, str, List[Dict[str, Any]]]:
    """Build procedural decision-tree hints, matching skills, and Knowledge Vault PDF/MD citations."""
    proc_block = format_procedure_context(route_query_procedures(query, max_matches=1))[:800]
    skill_block = _load_matching_skills(query)
    if skill_block:
        proc_block = (proc_block + "\n\n" + skill_block).strip()
    citations: List[Dict[str, Any]] = []
    context_block = ""
    if use_rag:
        hits = retrieval_engine.search(query, top_k=4)
        citations = [{"filename": h["filename"], "page_number": h["page_number"], "score": h["score"]} for h in hits]
        parts = []
        used = 0
        for h in hits:
            header = f"[{h['filename']}, p.{h['page_number']}]\n"
            body_budget = RAG_TOKEN_BUDGET - used - _tok_count(header)
            if body_budget <= 40:
                break
            body = _truncate_tokens(h["text"], body_budget)
            parts.append(header + body)
            used += _tok_count(header) + _tok_count(body)
        context_block = "\n\n".join(parts)
    return proc_block, context_block, citations


def _budgeted_history(conv_id: str) -> List[Dict[str, str]]:
    """Last messages packed newest-first under HISTORY_TOKEN_BUDGET."""
    msgs = db.get_messages(conv_id)
    picked: List[Dict[str, str]] = []
    used = 0
    for h in reversed(msgs[-10:]):
        content = h.get("content") or ""
        cost = _tok_count(content) + 8
        if used + cost > HISTORY_TOKEN_BUDGET and picked:
            break
        picked.append({"role": h["role"], "content": _truncate_tokens(content, HISTORY_TOKEN_BUDGET - used)})
        used += min(cost, HISTORY_TOKEN_BUDGET - used)
    picked.reverse()
    return picked


@app.get("/api/procedures/route")
def procedures_route(q: str) -> Dict[str, Any]:
    """Return matched business/NEC archetypes, decision-tree paths, SOPs, and keyword hints."""
    return route_query_procedures(q, max_matches=3)


ATTACHMENTS_DIR = Path("uploads/attachments")
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}


def _attachment_payload(req: ChatRequest) -> tuple[str, List[str]]:
    """Return (text_context, image_b64_list) for request attachments."""
    if not req.attachments:
        return "", []
    ATTACHMENTS_DIR.mkdir(parents=True, exist_ok=True)
    texts, images = [], []
    for name in req.attachments[:4]:
        safe = Path(name).name
        fpath = ATTACHMENTS_DIR / safe
        if not fpath.exists():
            continue
        ext = fpath.suffix.lower()
        if ext in IMAGE_EXTS:
            import base64
            images.append(base64.b64encode(fpath.read_bytes()).decode())
            texts.append(f"[Attached image: {safe}]")
        else:
            try:
                from document_processing.extractor import extract_document
                doc = extract_document(fpath)
                body = "\n".join(p.text for p in doc.pages)[:6000]
                texts.append(f"[Attached file: {safe}]\n{body}")
            except Exception as exc:
                texts.append(f"[Attached file: {safe} — extraction failed: {exc}]")
    return "\n\n".join(texts), images


@app.post("/api/attachments")
async def upload_attachment(file: UploadFile = File(...)) -> Dict[str, Any]:
    ATTACHMENTS_DIR.mkdir(parents=True, exist_ok=True)
    safe = Path(file.filename or "file").name
    dest = ATTACHMENTS_DIR / f"{uuid.uuid4().hex[:8]}_{safe}"
    dest.write_bytes(await file.read())
    ext = dest.suffix.lower()
    kind = "image" if ext in IMAGE_EXTS else "document"
    return {"filename": dest.name, "kind": kind, "size": dest.stat().st_size}


# --- Presentation-request routing (chat → Presentation Intelligence Engine) ---
_DECK_PENDING_MARK = "presentation be about"


def _pending_deck_count(history: List[Dict[str, str]]) -> Optional[int]:
    """If the last assistant reply asked for a deck topic, return its slide count."""
    for h in reversed(history):
        if h.get("role") != "assistant":
            continue
        content = str(h.get("content") or "")
        if _DECK_PENDING_MARK in content:
            m = re.search(r"(\d{1,2})\s*-slide", content)
            return int(m.group(1)) if m else 7
        return None  # most recent assistant message wasn't our question
    return None


def _open_generated_file(path: Optional[str]) -> bool:
    if not path:
        return False
    try:
        if sys.platform == "darwin":
            subprocess.run(["open", str(path)], check=False, timeout=15,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True
        if sys.platform == "win32":
            os.startfile(str(path))  # type: ignore[attr-defined]
            return True
        subprocess.run(["xdg-open", str(path)], check=False, timeout=15,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except Exception:
        return False


def _save_chat_turn(conv_id: str, user_msg: str, reply: str, model: str) -> None:
    db.save_message(conv_id, user_msg[:60], model, "user", user_msg)
    db.save_message(conv_id, user_msg[:60], model, "assistant", reply)


_DECK_RUNNING: set = set()
_DECK_CACHE: Dict[str, Dict[str, Any]] = {}
_DECK_CACHE_TTL = 900  # seconds — identical repeat requests reuse the result


def _is_deck_routed(msg: str, conv_id: str) -> bool:
    """Cheap pre-check mirroring _maybe_handle_deck_request's routing decision."""
    if is_presentation_request(msg) or is_deck_edit_request(msg):
        return True
    return _pending_deck_count(_budgeted_history(conv_id)) is not None


def _latest_deck_file() -> Optional[Path]:
    candidates = []
    for base in (Path(settings.PRESENTATIONS_DIR), settings.OUTPUTS_DIR):
        if base.exists():
            candidates.extend(base.glob("**/*.pptx"))
    return max(candidates, key=lambda p: p.stat().st_mtime) if candidates else None


def _deck_chat_reply(conv_id: str, msg: str, reply: str, payload: Any, model: str) -> Dict[str, Any]:
    _save_chat_turn(conv_id, msg, reply, model)
    return {
        "conversation_id": conv_id,
        "backend": "local",
        "model": model,
        "reply": reply,
        "citations": [],
        "tokens_per_sec": 0.0,
        "presentation": payload,
    }


def _conversation_context(conv_id: str, limit_chars: int = 6000) -> str:
    """Recent conversation turns as deck-source material."""
    parts = []
    for h in _budgeted_history(conv_id)[-8:]:
        role = "User" if h.get("role") == "user" else "Assistant"
        parts.append(f"{role}: {h.get('content', '')}")
    text = "\n".join(parts)
    return text[-limit_chars:]


def _maybe_handle_deck_request(
    req: ChatRequest, conv_id: str, progress_cb=None
) -> Optional[Dict[str, Any]]:
    """Central presentation router for ALL chat surfaces.

    CREATE intents -> Presentation Intelligence Engine (PowerPoint MCP).
    EDIT intents   -> Mode-B revision of the referenced/latest deck.
    Follow-ups     -> bare-topic answers to our clarifying question.
    Returns a chat-shaped response dict, or None for normal chat.
    """
    msg = (req.message or "").strip()
    if not msg:
        return None
    history = _budgeted_history(conv_id)
    create_intent = is_presentation_request(msg)
    edit_intent = (not create_intent) and is_deck_edit_request(msg)
    pending_n = None if (create_intent or edit_intent) else _pending_deck_count(history)
    if not (create_intent or edit_intent or pending_n is not None):
        return None

    # ------------------------------------------------ duplicate prevention
    dedup_src = msg if (create_intent or pending_n is not None) else f"edit:{msg}"
    dedup_key = hashlib.sha1(f"{conv_id}|{dedup_src}".encode()).hexdigest()[:16]
    if conv_id in _DECK_RUNNING:
        return _deck_chat_reply(
            conv_id, msg,
            "A presentation is already being built for this conversation — "
            "I'll post the result here when it finishes.",
            None, "presentation-router",
        )
    cached = _DECK_CACHE.get(conv_id)
    if cached and cached.get("key") == dedup_key and time.time() - cached.get("ts", 0) < _DECK_CACHE_TTL:
        return _deck_chat_reply(conv_id, msg, cached["reply"], cached.get("payload"), "presentation-router")

    _DECK_RUNNING.add(conv_id)
    try:
        if edit_intent:
            reply, payload = _run_deck_edit(req, conv_id, msg, progress_cb)
        else:
            reply, payload = _run_deck_create(req, conv_id, msg, pending_n, progress_cb)
    finally:
        _DECK_RUNNING.discard(conv_id)

    _DECK_CACHE[conv_id] = {"key": dedup_key, "reply": reply, "payload": payload, "ts": time.time()}
    return _deck_chat_reply(conv_id, msg, reply, payload, "presentation-engine")


def _run_deck_create(req, conv_id, msg, pending_n, progress_cb):
    """Resolve topic/context, then execute the intelligence engine."""
    topic = extract_topic(msg)
    ctx_ref = references_context(msg) or pending_n is not None
    slide_count = detect_slide_count(msg) or pending_n

    if topic is None and not ctx_ref:
        # If the user says "okay make a ppt" right after a conversation, use that conversation.
        if _conversation_context(conv_id):
            ctx_ref = True
        else:
            reply = clarification_question(slide_count)
            return reply, None

    if ctx_ref:
        # "based on our discussion" / "using the attached document" — use real
        # conversation history + attachment text as the source material.
        n = slide_count or 7
        context = _conversation_context(conv_id)
        att_text, _ = _attachment_payload(req)
        if att_text:
            context = (context + "\n\nAttached material:\n" + att_text[:6000]).strip()
        if not context:
            # Referential request with no actual material — ask, don't invent.
            return clarification_question(slide_count), None
        prompt = (
            f"Create a {n}-slide presentation based on the following "
            f"conversation and materials:\n\n{context or '(no prior context found)'}\n\n"
            f"User request: {msg}"
        )
    else:
        prompt = msg
        att_text, _ = _attachment_payload(req)
        if att_text:
            prompt += f"\n\nAttached material:\n{att_text[:6000]}"

    from presentations.intelligence.orchestrator import run_intelligence_engine
    try:
        result = run_intelligence_engine(
            prompt, slide_count=slide_count, render_engine="python_pptx",
            progress_cb=progress_cb,
        )
    except ValueError as exc:
        return str(exc), None
    except Exception as exc:
        return build_deck_failure(str(exc)), None

    if result.get("needs_clarification"):
        return str(result.get("question") or clarification_question(slide_count)), None

    ex = result.get("execution") or {}
    if result.get("success") is False or result.get("needs_powerpoint_mcp") or not result.get("filepath"):
        reason = result.get("error") or "; ".join(ex.get("errors") or []) or "unknown execution failure"
        return build_deck_failure(reason), deck_payload(result, False)

    opened = False
    reply = build_deck_summary(result, opened)
    return reply, deck_payload(result, opened)


def _run_deck_edit(req, conv_id, msg, progress_cb):
    """Mode-B edit of an existing deck — explicit path, else latest deck."""
    deck = extract_pptx_path(msg)
    if deck:
        p = Path(deck).expanduser()
        if not p.exists():
            return (f"I couldn't find the presentation file at `{deck}`. "
                    "Give me the correct path or open the deck and try again."), None
    else:
        p = _latest_deck_file()
        if p is None:
            return ("I don't see an existing presentation to edit. Create one "
                    "first, or give me the .pptx path (e.g. 'edit slides 3-5 "
                    "in ~/Documents/VBI/Presentations/.../deck.pptx')."), None

    from presentations.intelligence.orchestrator import run_intelligence_engine
    try:
        result = run_intelligence_engine(
            msg, template_path=str(p), render_engine="python_pptx",
            progress_cb=progress_cb,
        )
    except Exception as exc:
        return build_deck_failure(str(exc)), None

    opened = False
    return build_edit_summary(result), deck_payload(result, opened)


# --- Ask V (Chat + Local RAG) ---
@app.post("/api/ask")
def _maybe_handle_image_request(req: ChatRequest, conv_id: str) -> Optional[Dict[str, Any]]:
    """Route explicit image-generation requests to local MLX FLUX.2 Klein 4B."""
    from presentations.image_gen import extract_image_prompt, generate_single_image, is_image_request
    msg = (req.message or "").strip()
    if not is_image_request(msg):
        return None
    img_prompt = extract_image_prompt(msg)
    res = generate_single_image(img_prompt, width=768, height=512, steps=8)
    if not res.get("ok"):
        reply = f"**Image generation failed:** {res.get('error', 'unknown error')}"
        return {
            "conversation_id": conv_id,
            "backend": "mlx_image",
            "model": "z-image-turbo-4bit",
            "reply": reply,
            "citations": [],
            "tokens_per_sec": 0.0,
        }
    out_path = str(res["output"])
    from urllib.parse import quote
    img_url = f"/api/images/file?path={quote(out_path)}"
    reply = (
        f"**Image generated successfully**\n\n"
        f"- **Prompt:** {img_prompt}\n"
        f"- **Model:** `z-image-turbo-4bit` (offline MLX, {res.get('elapsed_s', 0)}s)\n"
        f"- **Saved at:** `{out_path}`\n\n"
        f"![Generated Image]({img_url})"
    )
    db.save_message(conv_id, msg[:60], "z-image-turbo-4bit", "user", msg)
    db.save_message(conv_id, msg[:60], "z-image-turbo-4bit", "assistant", reply, [])
    return {
        "conversation_id": conv_id,
        "backend": "mlx_image",
        "model": "z-image-turbo-4bit",
        "reply": reply,
        "image_path": out_path,
        "image_url": img_url,
        "citations": [],
        "tokens_per_sec": 0.0,
    }


def ask_v(req: ChatRequest) -> Dict[str, Any]:
    conv_id = req.conversation_id or str(uuid.uuid4())
    deck_resp = _maybe_handle_deck_request(req, conv_id)
    if deck_resp is not None:
        return deck_resp
    img_resp = _maybe_handle_image_request(req, conv_id)
    if img_resp is not None:
        return img_resp
    model = req.model or db.get_setting("active_model", settings.DEFAULT_MODEL)
    if req.mode == "agent":
        return _run_agent_loop(req, model, conv_id)
    normal_mode = req.mode == "chat"
    if normal_mode:
        citations: List[Dict[str, Any]] = []
        context_block = ""
        if req.use_rag:
            hits = retrieval_engine.search(req.message, top_k=4)
            citations = [{"filename": h["filename"], "page_number": h["page_number"], "score": h["score"]} for h in hits]
            if hits:
                context_block = "\n\n".join(
                    f"[{h['filename']}, p.{h['page_number']}]\n{h['text'][:650]}" for h in hits
                )
        proc_block = ""
    else:
        proc_block, context_block, citations = _build_vbi_context(req.message, req.use_rag)

    history = _budgeted_history(conv_id)
    if normal_mode:
        system_content = NORMAL_CHAT_SYSTEM
    else:
        system_content = (
            "You are V Business Intelligence (VBI), an offline-first executive business strategist, startup architect, "
                "corporate diversification analyst, and IIT Bombay NEC competition coach.\n"
                "REASONING & PROCEDURE RULES:\n"
                "1. Diagnose via Trigger Keywords & Decision Trees first (check VBI Procedural Router Hints provided).\n"
                "2. Think from first principles: value creation, transferable capabilities (distribution, brand trust, supply chain, capital), "
                "build-vs-buy-vs-ODM manufacturing, ring-fenced sub-brands, unit economics (CM, LTV:CAC, CCC), and GTM execution.\n"
                "3. When asked about a legacy/non-tech company entering a new industry, NEVER invent absurd literal gimmicks. "
                "Deliver structured: (a) Trigger Diagnosis & Flowchart Path, (b) T+0 Execution Procedure, (c) Quant Math & Benchmarks, (d) Risks & Mitigations.\n"
                "4. Cite relevant Local Knowledge Context sources as [filename, p.X]. Separate verified facts from strategic hypotheses, "
                "never invent official NEC rules, and never claim live internet access.\n"
                "5. DEPTH: Never give one-line or generic answers. For any substantive question deliver a structured response with "
                "concrete numbers/benchmarks, named frameworks, step-by-step procedure, Indian market context where relevant, and a "
                "clear 'what to do next' action. Match the user's seniority — be a sharp strategy consultant, not a textbook."
                + REPLY_CRAFT
        )
    messages = [{"role": "system", "content": system_content}]
    for h in history:
        messages.append({"role": h["role"], "content": h["content"]})

    sections = [proc_block] if proc_block else []
    if context_block:
        sections.append(f"Local Knowledge Context:\n{context_block}")
    att_text, att_images = _attachment_payload(req)
    if att_text:
        sections.append(f"User Attachments:\n{att_text}")
    sections.append(f"User Question: {req.message}")
    messages.append({"role": "user", "content": "\n\n".join(sections)})

    try:
        chosen_model = model
        if req.backend == "airllm" and not req.model:
            from inference.airllm_adapter import airllm_adapter
            local_airllm = airllm_adapter.list_local_models()
            if local_airllm:
                chosen_model = local_airllm[0]["path"]
        res = inference_router.chat(
            messages=messages,
            backend=req.backend,
            model=None if req.backend == "mlx" else chosen_model,
            fallback_to_ollama=(req.backend != "airllm"),
            num_ctx=settings.DEFAULT_NUM_CTX,
            images=att_images or None,
            max_tokens=1100 if req.mode == "chat" else 1300,
        )
    except Exception as exc:
        raise HTTPException(status_code=503, detail=str(exc))

    reply_text = res.get("message") or res.get("response", "")
    used_model = res.get("model", model)
    db.save_message(conv_id, req.message[:60], used_model, "user", req.message)
    db.save_message(conv_id, req.message[:60], used_model, "assistant", reply_text, citations)

    return {
        "conversation_id": conv_id,
        "backend": res.get("backend", req.backend),
        "model": used_model,
        "reply": reply_text,
        "citations": citations,
        "tokens_per_sec": res.get("tokens_per_sec", 0.0),
    }


@app.post("/api/ask/stream")
def ask_v_stream(req: ChatRequest) -> StreamingResponse:
    """Server-Sent Events streaming endpoint for live Ollama tokens/sec telemetry."""
    model = req.model or db.get_setting("active_model", settings.DEFAULT_MODEL)

    # Deck-creation requests run the intelligence engine (minutes, not tokens).
    # Execute in a worker so SSE stays alive with status events, then emit the
    # finished summary as a single token payload.
    _sconv = req.conversation_id or str(uuid.uuid4())
    _smsg = (req.message or "").strip()
    if _is_deck_routed(_smsg, _sconv):
        _q: "queue.Queue[tuple]" = queue.Queue()
        _box: Dict[str, Any] = {}

        def _worker() -> None:
            try:
                _box["resp"] = _maybe_handle_deck_request(req, _sconv, progress_cb=lambda m, p: _q.put((m, p)))
            except Exception as exc:  # noqa: BLE001
                _box["err"] = exc

        def _deck_gen():
            yield f"data: {_json.dumps({'type': 'citations', 'citations': []})}\n\n"
            yield f"data: {_json.dumps({'type': 'status', 'message': 'Starting presentation engine...'})}\n\n"
            threading.Thread(target=_worker, daemon=True).start()
            while True:
                try:
                    msg_txt, pct = _q.get(timeout=1.0)
                except queue.Empty:
                    yield f"data: {_json.dumps({'type': 'status', 'message': 'Working (local model inference)...'})}\n\n"
                    if "resp" in _box or "err" in _box:
                        break
                    continue
                yield f"data: {_json.dumps({'type': 'status', 'message': msg_txt, 'percent': pct})}\n\n"
                if "resp" in _box or "err" in _box:
                    break
            if "err" in _box:
                yield f"data: {_json.dumps({'type': 'error', 'detail': str(_box['err'])})}\n\n"
                return
            out = _box.get("resp") or {}
            reply = out.get("reply") or "I couldn't complete that request — please try again."
            yield f"data: {_json.dumps({'type': 'token', 'delta': reply, 'tokens_so_far': 1, 'tokens_per_sec': 0.0, 'model': out.get('model', model)})}\n\n"
            yield f"data: {_json.dumps({'type': 'done', 'model': out.get('model', model), 'eval_count': 0, 'tokens_per_sec': 0.0, 'total_duration_sec': 0.0, 'ram_used_gb': 0.0})}\n\n"

        return StreamingResponse(_deck_gen(), media_type="text/event-stream")

    from presentations.image_gen import is_image_request
    if is_image_request(_smsg):
        def _img_gen():
            yield f"data: {_json.dumps({'type': 'citations', 'citations': []})}\n\n"
            yield f"data: {_json.dumps({'type': 'status', 'message': 'Generating local MLX image (Z-Image-Turbo 4-bit)...'})}\n\n"
            out = _maybe_handle_image_request(req, _sconv) or {}
            reply = out.get("reply") or "Image generation failed."
            yield f"data: {_json.dumps({'type': 'token', 'delta': reply, 'tokens_so_far': 1, 'tokens_per_sec': 0.0, 'model': 'z-image-turbo-4bit'})}\n\n"
            yield f"data: {_json.dumps({'type': 'done', 'model': 'z-image-turbo-4bit', 'eval_count': 0, 'tokens_per_sec': 0.0, 'total_duration_sec': 0.0, 'ram_used_gb': 0.0})}\n\n"
        return StreamingResponse(_img_gen(), media_type="text/event-stream")

    if req.attachments:
        conv_id = req.conversation_id or str(uuid.uuid4())

        def _att_gen():
            try:
                out = ask_v(ChatRequest(**{**req.model_dump(), "conversation_id": conv_id}))
                yield f"data: {_json.dumps({'type': 'citations', 'citations': out.get('citations', [])})}\n\n"
                yield f"data: {_json.dumps({'type': 'token', 'delta': out.get('reply', ''), 'tokens_so_far': 1, 'tokens_per_sec': out.get('tokens_per_sec', 0.0), 'model': out.get('model', model)})}\n\n"
                yield f"data: {_json.dumps({'type': 'done', 'model': out.get('model', model), 'eval_count': 0, 'tokens_per_sec': out.get('tokens_per_sec', 0.0), 'total_duration_sec': 0.0, 'ram_used_gb': 0.0})}\n\n"
            except Exception as exc:
                yield f"data: {_json.dumps({'type': 'error', 'detail': str(exc)})}\n\n"
        return StreamingResponse(_att_gen(), media_type="text/event-stream")
    if req.mode == "agent":
        conv_id = req.conversation_id or str(uuid.uuid4())

        def _agent_gen():
            try:
                out = _run_agent_loop(req, model, conv_id)
                yield f"data: {_json.dumps({'type': 'citations', 'citations': out.get('citations', [])})}\n\n"
                for step in out.get("agent_trace", []):
                    yield f"data: {_json.dumps({'type': 'tool', 'tool': step.get('tool'), 'arguments': step.get('arguments')})}\n\n"
                reply = out.get("reply", "")
                yield f"data: {_json.dumps({'type': 'token', 'delta': reply, 'tokens_so_far': 1, 'tokens_per_sec': 0.0, 'model': out.get('model', model)})}\n\n"
                yield f"data: {_json.dumps({'type': 'done', 'model': out.get('model', model), 'eval_count': 0, 'tokens_per_sec': 0.0, 'total_duration_sec': 0.0, 'ram_used_gb': 0.0})}\n\n"
            except Exception as exc:
                yield f"data: {_json.dumps({'type': 'error', 'detail': str(exc)})}\n\n"
        return StreamingResponse(_agent_gen(), media_type="text/event-stream")
    normal_mode = req.mode == "chat"
    if normal_mode:
        citations: List[Dict[str, Any]] = []
        context_block = ""
        if req.use_rag:
            hits = retrieval_engine.search(req.message, top_k=4)
            citations = [{"filename": h["filename"], "page_number": h["page_number"], "score": h["score"]} for h in hits]
            if hits:
                context_block = "\n\n".join(
                    f"[{h['filename']}, p.{h['page_number']}]\n{h['text'][:650]}" for h in hits
                )
        proc_block = ""
        system = NORMAL_CHAT_SYSTEM
    else:
        proc_block, context_block, citations = _build_vbi_context(req.message, req.use_rag)
        system = (
            "You are V Business Intelligence (VBI), an offline-first executive business strategist, startup architect, "
            "and IIT Bombay NEC competition coach. Follow VBI Procedural Router Hints, reason from first principles "
            "(capability transfer, ODM/OEM, unit economics, CCC, GTM, risks), avoid absurd gimmicks, cite relevant "
            "local sources as [filename, p.X], separate facts from assumptions, and never claim live internet access."
            + REPLY_CRAFT
        )

    parts = [proc_block] if proc_block else []
    if context_block:
        parts.append(f"Local Knowledge Context:\n{context_block}")
    parts.append(f"User Question: {req.message}")
    prompt = "\n\n".join(parts)

    def _event_gen():
        yield f"data: {_json.dumps({'type': 'citations', 'citations': citations})}\n\n"
        try:
            for chunk in ollama_client.generate_stream(prompt=prompt, model=model, system=system, max_tokens=1100 if req.mode == "chat" else 1300):
                yield f"data: {_json.dumps(chunk)}\n\n"
        except Exception as exc:
            yield f"data: {_json.dumps({'type': 'error', 'detail': str(exc)})}\n\n"

    return StreamingResponse(_event_gen(), media_type="text/event-stream")


def _execute_local_council(req: CouncilRequest) -> Dict[str, Any]:
    """Run 3-role sequential Local AI Council (Strategist -> Critic -> Judge) safely on 16 GB RAM."""
    acq_ok, acq_msg = resource_manager.acquire_workload("council")
    if not acq_ok:
        raise HTTPException(status_code=409, detail=acq_msg)

    try:
        model = req.model or db.get_setting("active_model", settings.DEFAULT_MODEL)
        citations = []
        context_block = ""
        if req.use_rag:
            hits = retrieval_engine.search(req.topic, top_k=5)
            citations = [{"filename": h["filename"], "page_number": h["page_number"], "score": h["score"]} for h in hits]
            if hits:
                context_block = "\n\n".join(f"[{h['filename']}, p.{h['page_number']}]\n{h['text']}" for h in hits)

        # Stage 1: Strategist (Proposer)
        ok, msg = resource_manager.check_can_run(required_free_gb=1.5)
        if not ok:
            raise HTTPException(status_code=503, detail=msg)
        s1_prompt = (
            f"Topic / Venture Decision:\n{req.topic}\n\n"
            + (f"Grounded Knowledge Citations:\n{context_block}\n\n" if context_block else "")
            + "Propose a clear, actionable strategy with concrete unit economics, GTM, and execution milestones."
        )
        r1 = inference_router.generate(
            prompt=s1_prompt,
            backend=req.backend,
            model=model,
            system="You are Council Member 1 (NEC Strategist & Proposer). Be concrete, cite [filename, p.X] where available, and never fabricate metrics.",
            temperature=0.4,
            max_tokens=1100,
            fallback_to_ollama=(req.backend != "airllm"),
        )
        proposer_text = r1.get("response", "")

        # Stage 2: Red-Team Critic
        ok, msg = resource_manager.check_can_run(required_free_gb=1.0)
        if not ok:
            raise HTTPException(status_code=503, detail=msg)
        s2_prompt = (
            f"Original Topic:\n{req.topic}\n\nStrategist Proposal:\n{proposer_text}\n\n"
            "Red-team this proposal: attack weak CAC/LTV assumptions, operational bottlenecks, India/NEC competition risks, and single points of failure."
        )
        r2 = inference_router.generate(
            prompt=s2_prompt,
            backend=req.backend,
            model=model,
            system="You are Council Member 2 (Red-Team Critic). Be ruthless, evidence-driven, and expose hidden risks.",
            temperature=0.2,
            max_tokens=900,
            fallback_to_ollama=(req.backend != "airllm"),
        )
        critic_text = r2.get("response", "")

        # Stage 3: Executive Judge / Synthesizer
        ok, msg = resource_manager.check_can_run(required_free_gb=1.0)
        if not ok:
            raise HTTPException(status_code=503, detail=msg)
        s3_prompt = (
            f"Topic:\n{req.topic}\n\nProposal:\n{proposer_text}\n\nRed-Team Critique:\n{critic_text}\n\n"
            'Synthesize an executive verdict. Return JSON with keys: "verdict", "confidence", "key_strengths" (list), "critical_fixes" (list), "next_actions" (list).'
        )
        r3 = inference_router.generate(
            prompt=s3_prompt,
            backend=req.backend,
            model=model,
            system="You are Council Member 3 (Executive Judge). Weigh both sides objectively and output clean JSON.",
            temperature=0.25,
            max_tokens=800,
            fallback_to_ollama=(req.backend != "airllm"),
        )
        judge_raw = r3.get("response", "")
        judge_parsed = _parse_json_safe(
            judge_raw,
            {
                "verdict": judge_raw,
                "confidence": "medium",
                "key_strengths": [],
                "critical_fixes": [],
                "next_actions": [],
            },
        )

        return {
            "topic": req.topic,
            "backend": r3.get("backend", req.backend),
            "model": r3.get("model", model),
            "citations": citations,
            "proposer": {
                "role": "Strategist (Proposer)",
                "content": proposer_text,
                "tokens_per_sec": r1.get("tokens_per_sec", 0.0),
            },
            "critic": {
                "role": "Red-Team Critic",
                "content": critic_text,
                "tokens_per_sec": r2.get("tokens_per_sec", 0.0),
            },
            "judge": {
                "role": "Executive Judge",
                "content": judge_raw,
                "structured": judge_parsed,
                "tokens_per_sec": r3.get("tokens_per_sec", 0.0),
            },
        }
    finally:
        resource_manager.release_workload()


# --- Quick Access (macOS companion) ---
class QuickAccessOptions(BaseModel):
    use_memory: bool = True
    use_rag: bool = True
    allow_tools: bool = False
    save_to_notes: bool = True
    save_to_file: bool = True


class QuickAccessRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=25000)
    mode: str = "chat"  # "chat" | "coach" | "council" | "agent"
    conversation_id: Optional[str] = None
    options: QuickAccessOptions = Field(default_factory=QuickAccessOptions)


def _qa_title(prompt: str) -> str:
    words = prompt.strip().split()
    title = " ".join(words[:9])
    return (title[:60].rstrip() + "…") if len(title) > 60 else title


@app.post("/api/v1/quick-access/run")
def quick_access_run(req: QuickAccessRequest) -> Dict[str, Any]:
    """Quick Access endpoint — delegates to the existing VBI ask/council/agent paths."""
    prompt = req.prompt.strip()
    if not prompt:
        raise HTTPException(status_code=400, detail="Prompt cannot be empty.")
    mode = req.mode if req.mode in {"chat", "coach", "council", "agent"} else "chat"
    # Deck requests are deliverables, not debates — route them to the engine.
    if mode == "council" and (is_presentation_request(prompt) or is_deck_edit_request(prompt)):
        mode = "chat"
    started = datetime.now().astimezone()
    try:
        if mode == "council":
            cres = _execute_local_council(
                CouncilRequest(topic=prompt, use_rag=req.options.use_rag)
            )
            j = cres.get("judge", {}).get("structured", {})
            sections = [str(j.get("verdict") or cres.get("judge", {}).get("content") or "")]
            for label, key in (("Key strengths", "key_strengths"), ("Critical fixes", "critical_fixes"), ("Next actions", "next_actions")):
                items = j.get(key) or []
                if items:
                    sections.append(f"**{label}:**\n" + "\n".join(f"- {i}" for i in items))
            answer = "\n\n".join(s for s in sections if s)
            model = cres.get("model")
            citations = cres.get("citations", [])
        else:
            conv_id = req.conversation_id if req.options.use_memory else None
            # Quick Access prioritizes latency: route chat/coach to the small
            # fast model when installed; council/agent keep the full model.
            qa_model = db.get_setting("qa_model", "") or settings.QA_MODEL
            try:
                installed = {str(m.get("name") or m.get("model")) for m in ollama_client.list_models()}
            except Exception:
                installed = set()
            model_override = qa_model if qa_model in installed else None
            # Plain chat goes to the MLX 1.5B (~110 tok/s, ~2s replies) when
            # present — Quick Access is a latency surface. Coach/council/agent
            # keep the full 14B for depth. MLX failure falls back to Ollama.
            use_mlx = mode == "chat"
            if use_mlx:
                try:
                    from inference.mlx_client import mlx_client
                    use_mlx = mlx_client.is_available() and bool(mlx_client.list_local_models())
                except Exception:
                    use_mlx = False
            ares = ask_v(ChatRequest(
                message=prompt,
                conversation_id=conv_id,
                mode=mode,
                model=None if use_mlx else model_override,
                backend="mlx" if use_mlx else settings.DEFAULT_BACKEND,
                use_rag=req.options.use_rag,
            ))
            answer = ares.get("reply", "")
            model = ares.get("model")
            citations = ares.get("citations", [])
        finished = datetime.now().astimezone()
        if not answer.strip():
            raise HTTPException(status_code=502, detail="Empty response from inference engine")
        return {
            "request_id": f"vbi-qa-{uuid.uuid4().hex[:12]}",
            "status": "completed",
            "title": _qa_title(prompt),
            "answer": answer,
            "mode": mode,
            "model": model,
            "started_at": started.isoformat(),
            "finished_at": finished.isoformat(),
            "elapsed_ms": int((finished - started).total_seconds() * 1000),
            "citations": citations,
            "error": None,
        }
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=503, detail={"error": str(exc)})


@app.post("/api/images/generate")
def api_generate_image(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Generate a local offline AI image via MLX FLUX.2 Klein 4B."""
    from urllib.parse import quote
    from presentations.image_gen import generate_single_image

    prompt = str(payload.get("prompt") or "").strip()
    if not prompt:
        raise HTTPException(status_code=400, detail="prompt is required")
    res = generate_single_image(
        prompt,
        width=int(payload.get("width") or 768),
        height=int(payload.get("height") or 512),
        steps=int(payload.get("steps") or 8),
    )
    if not res.get("ok"):
        raise HTTPException(status_code=503, detail=res.get("error") or "Image generation failed")
    res["image_url"] = f"/api/images/file?path={quote(str(res['output']))}"
    return res


@app.get("/api/images/file")
def api_get_image_file(path: str) -> FileResponse:
    """Serve a generated image safely from VBI Images or outputs directories."""
    p = Path(path).expanduser().resolve()
    allowed_roots = (
        (Path.home() / "Documents" / "VBI").resolve(),
        settings.OUTPUTS_DIR.resolve(),
    )
    if not any(str(p).startswith(str(root)) for root in allowed_roots) or not p.exists():
        raise HTTPException(status_code=404, detail="Image not found")
    return FileResponse(str(p), media_type="image/png")


@app.post("/api/council/run")
def run_local_council(req: CouncilRequest) -> Dict[str, Any]:
    """Run an Odysseus-inspired 3-role sequential Local AI Council debate."""
    try:
        return _execute_local_council(req)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=503, detail=str(exc))


@app.get("/api/conversations")
def list_conversations() -> List[Dict[str, Any]]:
    return db.list_conversations()


# --- Deep Research ---
@app.post("/api/research")
def deep_research(req: ResearchRequest) -> Dict[str, Any]:
    model = req.model or db.get_setting("active_model", settings.DEFAULT_MODEL)
    try:
        return run_deep_research(question=req.question, model=model, export_docx=req.export_docx)
    except OllamaOfflineError as exc:
        raise HTTPException(status_code=503, detail=str(exc))


@app.get("/api/research/history")
def research_history() -> List[Dict[str, Any]]:
    return db.list_research_reports()


# --- Startup Lab ---
@app.get("/api/startup/modules")
def startup_modules() -> Dict[str, str]:
    return STARTUP_MODULES


@app.post("/api/startup/run")
def startup_run(req: StartupLabRequest) -> Dict[str, Any]:
    model = req.model or db.get_setting("active_model", settings.DEFAULT_MODEL)
    try:
        return run_startup_lab(
            startup_name=req.startup_name,
            idea_description=req.idea_description,
            module_type=req.module_type,
            target_market=req.target_market,
            model=model,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except OllamaOfflineError as exc:
        raise HTTPException(status_code=503, detail=str(exc))


# --- Financial Studio ---
@app.post("/api/finance/model")
def run_finance(req: FinanceRequest) -> Dict[str, Any]:
    inp = FinancialInputs(
        business_name=req.business_name,
        currency=req.currency,
        months=req.months,
        initial_cash=req.initial_cash,
        starting_customers=req.starting_customers,
        monthly_new_customers=req.monthly_new_customers,
        monthly_churn_rate=req.monthly_churn_rate,
        price_per_unit=req.price_per_unit,
        variable_cost_per_unit=req.variable_cost_per_unit,
        fixed_monthly_opex=req.fixed_monthly_opex,
        monthly_marketing_spend=req.monthly_marketing_spend,
        tax_rate=req.tax_rate,
    )
    model = compute_financial_model(inp)
    verification = verify_financial_model(model)
    xlsx_path = str(export_financial_workbook(model)) if req.export_xlsx else None
    return {
        "model": model,
        "verification": verification,
        "xlsx_path": xlsx_path,
    }


# --- Pitch Studio ---
@app.post("/api/pitch/pptx")
def build_pptx(req: PitchRequest) -> Dict[str, Any]:
    res = create_pptx(
        title=req.title,
        subtitle=req.subtitle,
        slides_spec=req.slides,
        deck_type=req.deck_type,
    )
    if req.export_pdf:
        try:
            pdf_res = export_to_pdf(Path(res["filepath"]))
            res["pdf_filepath"] = pdf_res["filepath"]
        except Exception as exc:
            res["pdf_error"] = str(exc)
    return res


@app.post("/api/pitch/docx")
def build_docx(req: DocxRequest) -> Dict[str, Any]:
    res = create_docx(title=req.title, sections=req.sections)
    if req.export_pdf:
        try:
            pdf_res = export_to_pdf(Path(res["filepath"]))
            res["pdf_filepath"] = pdf_res["filepath"]
        except Exception as exc:
            res["pdf_error"] = str(exc)
    return res


# --- NEC Battle Mode ---
@app.get("/api/nec/cases")
def nec_cases() -> List[Dict[str, Any]]:
    return load_practice_cases()


@app.post("/api/nec/solve")
def nec_solve(req: NecSolveRequest) -> Dict[str, Any]:
    model = req.model or db.get_setting("active_model", settings.DEFAULT_MODEL)
    try:
        return solve_nec_challenge(
            prompt_text=req.prompt_text,
            mode=req.mode,
            case_id=req.case_id,
            case_title=req.case_title,
            duration_minutes=req.duration_minutes,
            model=model,
            generate_exports=req.generate_exports,
        )
    except OllamaOfflineError as exc:
        raise HTTPException(status_code=503, detail=str(exc))


@app.get("/api/nec/sessions")
def nec_sessions() -> List[Dict[str, Any]]:
    return db.list_nec_sessions()


# --- NEC Staged Guided Workflow ---
class WorkflowCreateRequest(BaseModel):
    title: str
    mode: str = "case_solver"
    prompt_text: str
    finance_inputs: Optional[Dict[str, Any]] = None


class WorkflowStageRunRequest(BaseModel):
    model: Optional[str] = None


class WorkflowStageApproveRequest(BaseModel):
    edited_data: Dict[str, Any]
    approve: bool = True
    finance_inputs: Optional[Dict[str, Any]] = None


class WorkflowExportRequest(BaseModel):
    slides_override: Optional[List[Dict[str, Any]]] = None


@app.get("/api/nec/workflows")
def api_list_workflows() -> List[Dict[str, Any]]:
    return list_workflows()


@app.post("/api/nec/workflows")
def api_create_workflow(req: WorkflowCreateRequest) -> Dict[str, Any]:
    return create_workflow(req.title, req.mode, req.prompt_text, req.finance_inputs)


@app.get("/api/nec/workflows/{workflow_id}")
def api_get_workflow(workflow_id: str) -> Dict[str, Any]:
    try:
        return get_workflow(workflow_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@app.post("/api/nec/workflows/{workflow_id}/stage/{stage_num}/run")
def api_run_workflow_stage(workflow_id: str, stage_num: int, req: WorkflowStageRunRequest) -> Dict[str, Any]:
    model = req.model or db.get_setting("active_model", settings.DEFAULT_MODEL)
    try:
        return run_stage(workflow_id, stage_num, model=model)
    except OllamaOfflineError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/nec/workflows/{workflow_id}/stage/{stage_num}/approve")
def api_approve_workflow_stage(workflow_id: str, stage_num: int, req: WorkflowStageApproveRequest) -> Dict[str, Any]:
    return update_and_approve_stage(
        workflow_id, stage_num, req.edited_data, approve=req.approve, finance_inputs=req.finance_inputs
    )


@app.post("/api/nec/workflows/{workflow_id}/export")
def api_export_workflow(workflow_id: str, req: WorkflowExportRequest) -> Dict[str, Any]:
    return export_workflow_deliverables(workflow_id, slides_override=req.slides_override)


# --- Knowledge Vault ---
@app.get("/api/knowledge/documents")
def list_documents() -> List[Dict[str, Any]]:
    return db.list_documents()


@app.post("/api/knowledge/reindex")
def reindex_library() -> Dict[str, Any]:
    return retrieval_engine.index_directory(settings.KNOWLEDGE_LIBRARY_DIR)


@app.post("/api/knowledge/upload")
async def upload_document(file: UploadFile = File(...), category: str = Form("uploaded")) -> Dict[str, Any]:
    settings.KNOWLEDGE_LIBRARY_DIR.mkdir(parents=True, exist_ok=True)
    target_dir = settings.KNOWLEDGE_LIBRARY_DIR / category
    target_dir.mkdir(parents=True, exist_ok=True)
    dest = target_dir / Path(file.filename or "upload.txt").name
    with open(dest, "wb") as f:
        shutil.copyfileobj(file.file, f)
    try:
        return retrieval_engine.index_file(dest, category=category)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/knowledge/search")
def search_knowledge(req: SearchRequest) -> List[Dict[str, Any]]:
    return retrieval_engine.search(query=req.query, top_k=req.top_k, category=req.category)


# --- Training Lab ---
@app.post("/api/training/prepare-starter")
def training_prepare_starter() -> Dict[str, Any]:
    return create_starter_business_dataset()


@app.post("/api/training/run")
def training_run(req: TrainingRunRequest) -> Dict[str, Any]:
    try:
        return run_lora_training(
            dataset_name=req.dataset_name,
            iters=req.iters,
            lora_layers=req.lora_layers,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/api/training/adapters")
def training_adapters() -> Dict[str, Any]:
    return {"adapters": list_adapters(), "runs": db.list_training_runs()}


# --- Generated Outputs ---
@app.get("/api/outputs")
def list_outputs() -> List[Dict[str, Any]]:
    return db.list_generated_files()


@app.get("/api/outputs/download")
def download_output(path: str) -> FileResponse:
    target = Path(path).resolve()
    if not str(target).startswith(str(settings.OUTPUTS_DIR.resolve())) or not target.exists():
        raise HTTPException(status_code=404, detail="Output file not found")
    return FileResponse(path=str(target), filename=target.name)


# --- Tools, Skills & Repos Hub (100% Offline) ---
class RepoAddRequest(BaseModel):
    name: str
    location: str
    index_into_vault: bool = False


class RtkRunRequest(BaseModel):
    subcommand: str = "git status"
    target_dir: Optional[str] = None


@app.get("/api/hub/overview")
def hub_overview() -> Dict[str, Any]:
    return {
        "tools": list_installed_tools(),
        "skills": discover_skills(),
        "repos": list_repos(),
    }


@app.post("/api/hub/repos")
def hub_add_repo(req: RepoAddRequest) -> Dict[str, Any]:
    return add_repo(name=req.name, path_or_url=req.location, index_into_vault=req.index_into_vault)


@app.post("/api/hub/rtk")
def hub_run_rtk(req: RtkRunRequest) -> Dict[str, Any]:
    try:
        return run_rtk_command(subcommand=req.subcommand, target_dir=req.target_dir)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


# --- 100% Offline Local MCP Access ---
class McpToolsRequest(BaseModel):
    server_name: str


class McpCallRequest(BaseModel):
    server_name: str
    tool_name: str
    arguments: Dict[str, Any] = {}


@app.get("/api/mcp/servers")
def mcp_list_servers() -> List[Dict[str, Any]]:
    return list_local_mcp_servers()


@app.post("/api/mcp/tools")
def mcp_list_tools(req: McpToolsRequest) -> Dict[str, Any]:
    try:
        return list_mcp_tools(req.server_name)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/mcp/call")
def mcp_invoke_tool(req: McpCallRequest) -> Dict[str, Any]:
    try:
        return call_mcp_tool(req.server_name, req.tool_name, req.arguments)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


# --- AirLLM Heavy Local Models (Merged lyogavin/airllm) ---
class AirLLMDownloadRequest(BaseModel):
    repo_id: str


class AirLLMRunRequest(BaseModel):
    prompt: str
    model: str
    max_new_tokens: int = 64
    fallback_to_ollama: bool = False


@app.get("/api/airllm/status")
def airllm_status() -> Dict[str, Any]:
    from inference.airllm_adapter import airllm_adapter
    return {
        "available": airllm_adapter.is_available(),
        "local_models": airllm_adapter.list_local_models(),
        "macos_supported_architectures": ["LlamaForCausalLM", "MistralForCausalLM"],
        "recommended_repos": [
            "deepseek-ai/DeepSeek-R1-Distill-Llama-70B",
            "mistralai/Mistral-Nemo-Instruct-2407",
            "mistralai/Mistral-Small-24B-Instruct-2501",
        ],
    }


@app.post("/api/airllm/download")
def airllm_download(req: AirLLMDownloadRequest) -> Dict[str, Any]:
    from inference.airllm_adapter import AirLLMError, airllm_adapter
    try:
        return airllm_adapter.download_model(req.repo_id)
    except AirLLMError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/airllm/run")
def airllm_run(req: AirLLMRunRequest) -> Dict[str, Any]:
    try:
        return inference_router.generate(
            prompt=req.prompt,
            backend="airllm",
            model=req.model,
            fallback_to_ollama=req.fallback_to_ollama,
            max_new_tokens=req.max_new_tokens,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


class MLXRunRequest(BaseModel):
    prompt: str
    model: Optional[str] = None
    max_tokens: int = 512


@app.post("/api/mlx/run")
def mlx_run(req: MLXRunRequest) -> Dict[str, Any]:
    try:
        return inference_router.generate(
            prompt=req.prompt,
            backend="mlx",
            model=req.model,
            fallback_to_ollama=True,
            max_tokens=req.max_tokens,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


# --- NEC Simulators & Rubric Grader (deterministic calc lives at /api/tools/calc) ---
class CalcToolRequest(BaseModel):
    formula_id: str
    params: Dict[str, float] = {}
    inputs: Dict[str, float] = {}


class BattlePackRequest(BaseModel):
    title: str = "NEC Venture Battle Pack"
    prompt: str
    track: str = "advanced"
    model: Optional[str] = None


class NecSimulatorRequest(BaseModel):
    mode: str = "expo_qa"
    topic: str
    user_answer: str = ""
    model: Optional[str] = None


class NecGradeRequest(BaseModel):
    submission_text: str
    track: str = "advanced"
    model: Optional[str] = None


@app.get("/api/tools/calc")
def api_list_calc_tools() -> Dict[str, Any]:
    from finance.calculator_tool import list_calculator_tools
    return {"tools": list_calculator_tools()}


@app.post("/api/tools/calc")
def api_run_calc_tool(req: CalcToolRequest) -> Dict[str, Any]:
    from finance.calculator_tool import run_calculator_tool
    merged = {**req.inputs, **req.params}
    return run_calculator_tool(req.formula_id, merged)


@app.post("/api/nec/simulator")
def api_nec_simulator(req: NecSimulatorRequest) -> Dict[str, Any]:
    from agents.hermes_router import run_nec_simulator
    try:
        return run_nec_simulator(req.mode, req.topic, req.user_answer, req.model)
    except Exception as exc:
        raise HTTPException(status_code=503, detail=str(exc))


@app.post("/api/nec/grade-submission")
def api_nec_grade(req: NecGradeRequest) -> Dict[str, Any]:
    from agents.hermes_router import grade_nec_submission
    try:
        return grade_nec_submission(req.submission_text, req.track, req.model)
    except Exception as exc:
        raise HTTPException(status_code=503, detail=str(exc))


@app.post("/api/nec/battle-pack")
def api_nec_battle_pack(req: BattlePackRequest) -> Dict[str, Any]:
    """1-Click NEC Battle Pack: Vault RAG + Deterministic Finance XLSX + PPTX Deck + Judge Q&A."""
    from finance.calculator_tool import run_calculator_tool

    chunks = retrieval_engine.search(query=req.prompt, top_k=4)
    fin_inputs = FinancialInputs(business_name=req.title, months=12)
    fin_model = compute_financial_model(fin_inputs)
    xlsx_path = export_financial_workbook(fin_model)
    ltv_cac = run_calculator_tool("ltv_cac", {})
    runway = run_calculator_tool("runway_months", {})

    summary = fin_model.get("summary", {})
    slides = [
        {"title": "Problem & Campus Context", "bullets": [req.prompt[:180], f"Track: {req.track.upper()} | Offline-Verified Strategy"]},
        {"title": "Evidence from Knowledge Vault", "bullets": [c["text"][:140].replace("\n", " ") for c in chunks[:3]] or ["Grounded in local NEC playbooks."]},
        {"title": "Deterministic Unit Economics", "bullets": [f"LTV:CAC = {ltv_cac.get('formatted', 'N/A')}", f"Runway = {runway.get('formatted', 'N/A')}", f"12M Revenue = INR {summary.get('total_revenue', 0):,.0f}"]},
        {"title": "Execution Roadmap & Risk", "bullets": ["Phase 1: Core team & campus discovery (Weeks 1-4)", "Phase 2: Pilot launch & measurable traction (Weeks 5-12)", "Risk mitigation: pre-verified offline math & milestone gates"]},
    ]
    deck_res = create_pptx(title=req.title, subtitle="NEC Finals 1-Click Battle Pack", slides_spec=slides)
    qa_rebuttals = [
        {"q": "How did you validate unit economics?", "a": f"Computed deterministically: LTV:CAC {ltv_cac.get('formatted', 'N/A')} and runway {runway.get('formatted', 'N/A')}."},
        {"q": "What is your 12-month revenue & burn outlook?", "a": f"12M projected revenue INR {summary.get('total_revenue', 0):,.0f} with ending cash INR {summary.get('ending_cash', 0):,.0f}."},
        {"q": "How does this align with E-Cell IITB NEC rubrics?", "a": "Grounded directly in ingested NEC playbooks with measurable milestones and verifiable deliverables."},
    ]
    return {
        "status": "ready",
        "title": req.title,
        "xlsx_path": str(xlsx_path),
        "pptx_path": deck_res.get("filepath"),
        "slide_count": deck_res.get("slide_count"),
        "citations_used": len(chunks),
        "qa_rebuttals": qa_rebuttals,
    }
