from contextlib import asynccontextmanager
import json as _json
import os
import shutil
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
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
from presentations.generator import create_docx, create_pptx, export_to_pdf
from research.engine import run_deep_research
from retrieval.engine import retrieval_engine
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
        "airllm_mlx_ready": airllm_adapter.is_available(),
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
        "recommended_model": "vbi-nec-coach:latest" if (sys_stats["ram_total_gb"] <= 16.5 or sys_stats["swap_used_gb"] >= settings.MAX_SWAP_GB) else settings.DEFAULT_MODEL,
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


# --- Ask V (Chat + Local RAG) ---
@app.post("/api/ask")
def ask_v(req: ChatRequest) -> Dict[str, Any]:
    conv_id = req.conversation_id or str(uuid.uuid4())
    model = req.model or db.get_setting("active_model", settings.DEFAULT_MODEL)

    citations = []
    context_block = ""
    if req.use_rag:
        hits = retrieval_engine.search(req.message, top_k=5)
        citations = [{"filename": h["filename"], "page_number": h["page_number"], "score": h["score"]} for h in hits]
        if hits:
            context_block = "\n\n".join(
                f"[{h['filename']}, p.{h['page_number']}]\n{h['text']}" for h in hits
            )

    history = db.get_messages(conv_id)[-6:]
    messages = [
        {
            "role": "system",
            "content": (
                "You are V Business Intelligence, an offline-first specialist business, startup, finance, "
                "and NEC competition analyst. Cite local sources as [filename, p.X] when provided. "
                "Never claim live internet access."
            ),
        }
    ]
    for h in history:
        messages.append({"role": h["role"], "content": h["content"]})

    user_content = req.message
    if context_block:
        user_content = f"Local Knowledge Context:\n{context_block}\n\nUser Question: {req.message}"
    messages.append({"role": "user", "content": user_content})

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
            model=chosen_model,
            fallback_to_ollama=(req.backend != "airllm"),
            num_ctx=settings.DEFAULT_NUM_CTX,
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
    context_block = ""
    citations = []
    if req.use_rag:
        hits = retrieval_engine.search(req.message, top_k=5)
        citations = [{"filename": h["filename"], "page_number": h["page_number"], "score": h["score"]} for h in hits]
        if hits:
            context_block = "\n\n".join(f"[{h['filename']}, p.{h['page_number']}]\n{h['text']}" for h in hits)

    prompt = f"Local Knowledge Context:\n{context_block}\n\nUser Question: {req.message}" if context_block else req.message
    system = (
        "You are V Business Intelligence, an offline-first specialist business, startup, finance, "
        "and NEC competition analyst. Cite local sources as [filename, p.X] when provided."
    )

    def _event_gen():
        yield f"data: {_json.dumps({'type': 'citations', 'citations': citations})}\n\n"
        try:
            for chunk in ollama_client.generate_stream(prompt=prompt, model=model, system=system):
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


# --- Hermes 5-Skill Router, Deterministic Calc Tool & NEC Simulators ---
class CalcToolRequest(BaseModel):
    formula_id: str
    params: Dict[str, float] = {}
    inputs: Dict[str, float] = {}


class BattlePackRequest(BaseModel):
    title: str = "NEC Venture Battle Pack"
    prompt: str
    track: str = "advanced"
    model: Optional[str] = None


class HermesRouteRequest(BaseModel):
    query: str
    params: Dict[str, Any] = {}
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


@app.post("/api/hermes/route")
def api_hermes_route(req: HermesRouteRequest) -> Dict[str, Any]:
    from agents.hermes_router import execute_hermes_skill
    try:
        return execute_hermes_skill(req.query, req.params, req.model)
    except Exception as exc:
        raise HTTPException(status_code=503, detail=str(exc))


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
