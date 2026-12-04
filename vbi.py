#!/usr/bin/env python3
"""VBI CLI — terminal client for V Business Intelligence.

Talks to the local FastAPI server (default http://127.0.0.1:8001).
Shares the exact same database, knowledge base, conversations and trained
adapters as the web GUI — no separate state.

Usage:
    python vbi.py <command> [args]
    vbi status | doctor | ask "question" | models | model switch qwen3:14b ...
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, Optional

BASE_URL = os.environ.get("VBI_URL", "http://127.0.0.1:8001")
REPO_DIR = Path(__file__).resolve().parent
TIMEOUT = 600  # local model inference can be slow


class VBIError(RuntimeError):
    pass


def _request(method: str, path: str, payload: Optional[Dict[str, Any]] = None) -> Any:
    url = BASE_URL.rstrip("/") + path
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(
        url,
        data=data,
        method=method,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            body = resp.read().decode()
            return json.loads(body) if body else {}
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode()[:800]
        raise VBIError(f"HTTP {exc.code} {path}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise VBIError(
            f"Cannot reach VBI server at {BASE_URL} ({exc.reason}).\n"
            "Start it with:  python vbi.py serve   (or scripts/launch.sh)"
        ) from exc


def _get(path: str) -> Any:
    return _request("GET", path)


def _post(path: str, payload: Optional[Dict[str, Any]] = None) -> Any:
    return _request("POST", path, payload or {})


def _out(data: Any, as_json: bool = False) -> None:
    if as_json or not isinstance(data, (dict, list)):
        print(json.dumps(data, indent=2, ensure_ascii=False, default=str))
        return
    if isinstance(data, list):
        for item in data:
            if isinstance(item, dict):
                print(" • " + " | ".join(f"{k}: {v}" for k, v in item.items() if v not in (None, "", [])))
            else:
                print(f" • {item}")
        return
    for key, value in data.items():
        if isinstance(value, (dict, list)):
            print(f"{key}:")
            print("  " + json.dumps(value, ensure_ascii=False, default=str)[:2000])
        else:
            print(f"{key}: {value}")


def _require_server() -> None:
    try:
        _get("/api/status")
    except VBIError:
        raise


# ---------------------------------------------------------------- commands

def cmd_status(args: argparse.Namespace) -> None:
    _out(_get("/api/status"))


def cmd_doctor(args: argparse.Namespace) -> None:
    _out(_get("/api/offline/doctor"))


def cmd_backends(args: argparse.Namespace) -> None:
    _out(_get("/api/backends"))


def cmd_ask(args: argparse.Namespace) -> None:
    payload: Dict[str, Any] = {
        "message": args.message,
        "backend": args.backend,
        "use_rag": not args.no_rag,
    }
    if args.conversation:
        payload["conversation_id"] = args.conversation
    if args.model:
        payload["model"] = args.model
    res = _post("/api/ask", payload)
    if args.json:
        _out(res, as_json=True)
        return
    print(f"\n[{res.get('backend','?')} / {res.get('model','?')}]"
          f"  conv={res.get('conversation_id','?')}"
          f"  {res.get('tokens_per_sec', 0):.1f} tok/s")
    if res.get("citations"):
        print("\nSources:")
        for c in res["citations"]:
            print(f"  - {c}")
    print("\n" + (res.get("reply") or ""))


def cmd_conversations(args: argparse.Namespace) -> None:
    _out(_get("/api/conversations"))


def cmd_models(args: argparse.Namespace) -> None:
    if args.action == "switch":
        _out(_post("/api/models/switch", {"model": args.model, "backend": args.backend}))
    elif args.action == "pull":
        if not args.yes:
            print(f"This downloads '{args.model}' (~GBs) into local Ollama. Re-run with --yes to confirm.")
            return
        _out(_post("/api/models/pull", {"model": args.model, "confirm_download": True}))
    elif args.action == "unload":
        _out(_post("/api/models/unload", {}))
    elif args.action == "benchmark":
        _out(_post("/api/models/benchmark", {"model": args.model}))
    else:
        status = _get("/api/status")
        cookbook = _get("/api/models/cookbook")
        print(f"Active: {status.get('active_backend')} / {status.get('active_model')}")
        print("\nInstalled (ollama):")
        for m in status.get("installed_models", []):
            print(f"  - {m}")
        print("\nRunning:")
        for m in status.get("running_models", []):
            print(f"  - {m}")
        if cookbook:
            print("\nHardware cookbook:")
            _out(cookbook)


def cmd_research(args: argparse.Namespace) -> None:
    _out(_post("/api/research", {
        "question": args.question,
        "export_docx": args.docx,
    }))


def cmd_knowledge(args: argparse.Namespace) -> None:
    if args.action == "search":
        _out(_post("/api/knowledge/search", {"query": args.query, "top_k": args.top_k}))
    elif args.action == "docs":
        _out(_get("/api/knowledge/documents"))
    elif args.action == "reindex":
        _out(_post("/api/knowledge/reindex", {}))
    elif args.action == "upload":
        # multipart upload — use curl hint
        print(f"Upload via:  curl -F 'file=@{args.file}' {BASE_URL}/api/knowledge/upload")
    else:
        raise VBIError("knowledge action must be search|docs|reindex|upload")


def cmd_finance(args: argparse.Namespace) -> None:
    payload = {
        "business_name": args.name,
        "currency": args.currency,
        "months": args.months,
        "initial_cash": args.cash,
        "monthly_new_customers": args.new_customers,
        "price_per_unit": args.price,
        "variable_cost_per_unit": args.cost,
        "fixed_monthly_opex": args.opex,
        "monthly_marketing_spend": args.marketing,
    }
    _out(_post("/api/finance/model", payload))


def cmd_nec(args: argparse.Namespace) -> None:
    if args.action == "cases":
        _out(_get("/api/nec/cases"))
    elif args.action == "solve":
        _out(_post("/api/nec/solve", {
            "prompt_text": args.prompt,
            "mode": args.mode,
            "case_id": args.case,
            "duration_minutes": args.minutes,
            "generate_exports": not args.no_exports,
        }))
    elif args.action == "workflows":
        if args.workflow_action == "list" or not args.title:
            _out(_get("/api/nec/workflows"))
        else:
            _out(_post("/api/nec/workflows", {
                "title": args.title,
                "mode": args.mode or "case_solver",
                "prompt_text": args.prompt or "",
            }))
    elif args.action == "sessions":
        _out(_get("/api/nec/sessions"))
    else:
        raise VBIError("nec action must be cases|solve|workflows|sessions")


def cmd_training(args: argparse.Namespace) -> None:
    if args.action == "adapters":
        _out(_get("/api/training/adapters"))
    elif args.action == "prepare":
        _out(_post("/api/training/prepare-starter", {}))
    elif args.action == "run":
        if not args.yes:
            print("LoRA training runs locally on Ollama — can take a long time. Re-run with --yes.")
            return
        _out(_post("/api/training/run", {"dataset_name": args.dataset, "iters": args.iters}))
    else:
        raise VBIError("training action must be adapters|prepare|run")


def cmd_startup(args: argparse.Namespace) -> None:
    if args.action == "modules":
        _out(_get("/api/startup/modules"))
    else:
        _out(_post("/api/startup/run", {
            "startup_name": args.name,
            "idea_description": args.idea,
            "module_type": args.module,
            "target_market": args.market,
        }))


def cmd_hub(args: argparse.Namespace) -> None:
    if args.action == "overview":
        _out(_get("/api/hub/overview"))
    elif args.action == "repos":
        _out(_get("/api/hub/overview").get("repos", []))
    elif args.action == "rtk":
        _out(_post("/api/hub/rtk", {"command": args.command}))
    else:
        raise VBIError("hub action must be overview|repos|rtk")


def cmd_mcp(args: argparse.Namespace) -> None:
    if args.action == "servers":
        _out(_get("/api/mcp/servers"))
    elif args.action == "tools":
        _out(_post("/api/mcp/tools", {"server_name": args.server}))
    elif args.action == "call":
        _out(_post("/api/mcp/call", {
            "server_name": args.server,
            "tool_name": args.tool,
            "arguments": json.loads(args.args_json) if args.args_json else {},
        }))
    else:
        raise VBIError("mcp action must be servers|tools|call")


def cmd_tools(args: argparse.Namespace) -> None:
    if args.action == "calc":
        params = json.loads(args.params) if args.params else {}
        _out(_post("/api/tools/calc", {
            "formula_id": args.formula,
            "params": params,
            "inputs": params,
        }))
    else:
        _out(_get("/api/tools/calc"))


def cmd_settings(args: argparse.Namespace) -> None:
    if args.action == "set":
        try:
            value: Any = json.loads(args.value)
        except json.JSONDecodeError:
            value = args.value
        _out(_post("/api/settings", {"key": args.key, "value": value}))
    else:
        status = _get("/api/status")
        _out({
            "active_backend": status.get("active_backend"),
            "active_model": status.get("active_model"),
            "default_backend": status.get("default_backend"),
            "offline_mode": status.get("offline_mode"),
        })


def cmd_system(args: argparse.Namespace) -> None:
    if args.action == "optimize":
        _out(_post("/api/system/optimize", {}))
    elif args.action == "benchmark":
        _out(_post("/api/models/benchmark", {"model": args.model}))
    else:
        raise VBIError("system action must be optimize|benchmark")


def cmd_council(args: argparse.Namespace) -> None:
    _out(_post("/api/council/run", {"topic": args.topic}))


def cmd_serve(args: argparse.Namespace) -> None:
    port = args.port
    env = dict(os.environ)
    env.update({
        "VBI_OFFLINE_MODE": "true",
        "HF_HUB_OFFLINE": "1",
        "TRANSFORMERS_OFFLINE": "1",
        "HF_DATASETS_OFFLINE": "1",
        "ANONYMIZED_TELEMETRY": "False",
        "CHROMA_TELEMETRY": "False",
        "OLLAMA_FLASH_ATTENTION": "1",
        "OLLAMA_KV_CACHE_TYPE": "q8_0",
        "OLLAMA_KEEP_ALIVE": "5m",
    })
    cmd = [str(REPO_DIR / ".venv/bin/uvicorn"), "app.server:app",
           "--host", "127.0.0.1", "--port", str(port)]
    print(f"Starting VBI on http://127.0.0.1:{port}  (Ctrl+C to stop)")
    os.chdir(REPO_DIR)
    os.execvpe(cmd[0], cmd, env)


def cmd_gui(args: argparse.Namespace) -> None:
    gui = REPO_DIR / "gui.py"
    if not gui.exists():
        raise VBIError("gui.py not found in repo")
    venv_py = REPO_DIR / ".venv/bin/python"
    py = str(venv_py) if venv_py.exists() else sys.executable
    subprocess.run([py, str(gui), "--url", BASE_URL], check=False)


def cmd_api(args: argparse.Namespace) -> None:
    """Escape hatch: call ANY endpoint, e.g.
       vbi api GET /api/status
       vbi api POST /api/finance/model --json '{"business_name":"X"}'
    """
    payload = json.loads(args.json) if args.json else None
    _out(_request(args.method.upper(), args.path, payload))


# ---------------------------------------------------------------- parser

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="vbi",
        description="V Business Intelligence CLI — terminal client for the local VBI server.",
    )
    p.add_argument("--url", default=BASE_URL, help="VBI server base URL")
    sub = p.add_subparsers(dest="command", required=True)

    sub.add_parser("status", help="Server + system + knowledge status").set_defaults(fn=cmd_status)
    sub.add_parser("doctor", help="Offline readiness checks").set_defaults(fn=cmd_doctor)
    sub.add_parser("backends", help="List inference backends").set_defaults(fn=cmd_backends)

    ask = sub.add_parser("ask", help="Ask VBI a question (RAG + procedural routing)")
    ask.add_argument("message")
    ask.add_argument("--conversation", "-c", help="Resume conversation ID")
    ask.add_argument("--model", "-m")
    ask.add_argument("--backend", "-b", default="ollama")
    ask.add_argument("--no-rag", action="store_true")
    ask.add_argument("--json", action="store_true")
    ask.set_defaults(fn=cmd_ask)

    sub.add_parser("conversations", help="List saved conversations").set_defaults(fn=cmd_conversations)

    models = sub.add_parser("models", help="Models: list / switch / pull / unload / benchmark")
    models.add_argument("action", nargs="?", default="list",
                        choices=["list", "switch", "pull", "unload", "benchmark"])
    models.add_argument("model", nargs="?", default=None)
    models.add_argument("--backend", "-b", default="ollama")
    models.add_argument("--yes", "-y", action="store_true")
    models.set_defaults(fn=cmd_models)

    res = sub.add_parser("research", help="Deep research run")
    res.add_argument("question")
    res.add_argument("--docx", action="store_true", help="Also export DOCX")
    res.set_defaults(fn=cmd_research)

    kn = sub.add_parser("knowledge", help="Knowledge base: search/docs/reindex/upload")
    kn.add_argument("action", choices=["search", "docs", "reindex", "upload"])
    kn.add_argument("query", nargs="?", default="")
    kn.add_argument("--top-k", type=int, default=6)
    kn.add_argument("file", nargs="?", default=None)
    kn.set_defaults(fn=cmd_knowledge)

    fin = sub.add_parser("finance", help="Run financial model")
    fin.add_argument("--name", default="Venture Alpha")
    fin.add_argument("--currency", default="INR")
    fin.add_argument("--months", type=int, default=12)
    fin.add_argument("--cash", type=float, default=500000.0)
    fin.add_argument("--new-customers", type=int, default=25)
    fin.add_argument("--price", type=float, default=2000.0)
    fin.add_argument("--cost", type=float, default=500.0)
    fin.add_argument("--opex", type=float, default=120000.0)
    fin.add_argument("--marketing", type=float, default=40000.0)
    fin.set_defaults(fn=cmd_finance)

    nec = sub.add_parser("nec", help="NEC competition tools")
    nec.add_argument("action", choices=["cases", "solve", "workflows", "sessions"])
    nec.add_argument("prompt", nargs="?", default="")
    nec.add_argument("--mode", default="case_solver")
    nec.add_argument("--case", "-c", dest="case", default=None)
    nec.add_argument("--minutes", type=int, default=30)
    nec.add_argument("--no-exports", action="store_true")
    nec.add_argument("--title", default=None)
    nec.add_argument("--workflow-action", default="list")
    nec.set_defaults(fn=cmd_nec)

    tr = sub.add_parser("training", help="LoRA training: adapters/prepare/run")
    tr.add_argument("action", choices=["adapters", "prepare", "run"])
    tr.add_argument("--dataset", default="starter_business")
    tr.add_argument("--iters", type=int, default=20)
    tr.add_argument("--yes", "-y", action="store_true")
    tr.set_defaults(fn=cmd_training)

    st = sub.add_parser("startup", help="Startup lab: modules/run")
    st.add_argument("action", choices=["modules", "run"])
    st.add_argument("--name", default="")
    st.add_argument("--idea", default="")
    st.add_argument("--module", "-m", default="")
    st.add_argument("--market", default="India")
    st.set_defaults(fn=cmd_startup)

    hub = sub.add_parser("hub", help="Tools hub: overview/repos/rtk")
    hub.add_argument("action", choices=["overview", "repos", "rtk"])
    hub.add_argument("command", nargs="?", default="")
    hub.set_defaults(fn=cmd_hub)

    mcp = sub.add_parser("mcp", help="MCP servers: servers/tools/call")
    mcp.add_argument("action", choices=["servers", "tools", "call"])
    mcp.add_argument("server", nargs="?", default="")
    mcp.add_argument("tool", nargs="?", default="")
    mcp.add_argument("--args", dest="args_json", default=None)
    mcp.set_defaults(fn=cmd_mcp)

    tl = sub.add_parser("tools", help="Calculator tools: list / calc --formula ID --params JSON")
    tl.add_argument("action", choices=["list", "calc"])
    tl.add_argument("formula", nargs="?", default=None)
    tl.add_argument("--params", default="{}", help="JSON of numeric params, e.g. '{\"spend\":1000,\"customers\":50}'")
    tl.set_defaults(fn=cmd_tools)

    se = sub.add_parser("settings", help="Settings: show/set")
    se.add_argument("action", nargs="?", default="show", choices=["show", "set"])
    se.add_argument("key", nargs="?", default=None)
    se.add_argument("value", nargs="?", default=None)
    se.set_defaults(fn=cmd_settings)

    sy = sub.add_parser("system", help="System: optimize/benchmark")
    sy.add_argument("action", choices=["optimize", "benchmark"])
    sy.add_argument("model", nargs="?", default=None)
    sy.set_defaults(fn=cmd_system)

    co = sub.add_parser("council", help="Run council deliberation")
    co.add_argument("topic")
    co.set_defaults(fn=cmd_council)

    sv = sub.add_parser("serve", help="Start the VBI server (foreground)")
    sv.add_argument("--port", type=int, default=8001)
    sv.set_defaults(fn=cmd_serve)

    gu = sub.add_parser("gui", help="Launch the native GUI window")
    gu.set_defaults(fn=cmd_gui)

    ap = sub.add_parser("api", help="Call ANY endpoint directly")
    ap.add_argument("method", choices=["GET", "POST", "PUT", "DELETE"])
    ap.add_argument("path")
    ap.add_argument("--json", dest="json", default=None, help="JSON payload string")
    ap.set_defaults(fn=cmd_api)

    return p


def main(argv: Optional[list] = None) -> int:
    args = build_parser().parse_args(argv)
    global BASE_URL
    BASE_URL = args.url
    try:
        args.fn(args)
    except VBIError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
