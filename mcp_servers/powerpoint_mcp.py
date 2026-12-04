"""100% Offline PowerPoint (.pptx) MCP Server (stdio JSON-RPC 2.0) for V Business Intelligence."""
import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from pptx import Presentation  # noqa: E402
from pptx.util import Inches, Pt  # noqa: E402

from core.config import settings  # noqa: E402
from presentations.generator import (  # noqa: E402
    ED_BG,
    ED_DIVIDER,
    ED_TEXT,
    check_pptx_overflow,
    create_pptx,
    export_to_pdf,
    _apply_click_entrance_animation,
    _apply_slide_transition,
    _set_slide_bg,
)

TOOLS_SPEC: List[Dict[str, Any]] = [
    {
        "name": "pptx_list_decks",
        "description": "List all .pptx presentation files in VBI outputs/.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "pptx_create_deck",
        "description": "Create a new offline .pptx deck (editorial_light or dark_slate) with slides, charts, or tables.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "subtitle": {"type": "string", "default": "Executive Presentation"},
                "slides": {"type": "array", "items": {"type": "object"}},
                "theme": {"type": "string", "enum": ["editorial_light", "sequoia_ivory", "mckinsey_navy", "dark_slate"], "default": "editorial_light"},
                "filename": {"type": "string"},
            },
            "required": ["title", "slides"],
        },
    },
    {
        "name": "pptx_inspect_deck",
        "description": "Inspect an existing .pptx file: slide count, titles, bullets, speaker notes, and overflow warnings.",
        "inputSchema": {
            "type": "object",
            "properties": {"filepath": {"type": "string"}},
            "required": ["filepath"],
        },
    },
    {
        "name": "pptx_add_slide",
        "description": "Append a new slide with title, bullets, and optional speaker notes to an existing .pptx deck.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "filepath": {"type": "string"},
                "title": {"type": "string"},
                "bullets": {"type": "array", "items": {"type": "string"}},
                "notes": {"type": "string", "default": ""},
            },
            "required": ["filepath", "title", "bullets"],
        },
    },
    {
        "name": "pptx_update_slide",
        "description": "Update an existing slide (1-based slide_index) title, bullets, or speaker notes in-place.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "filepath": {"type": "string"},
                "slide_index": {"type": "integer", "minimum": 1},
                "title": {"type": "string"},
                "bullets": {"type": "array", "items": {"type": "string"}},
                "notes": {"type": "string"},
            },
            "required": ["filepath", "slide_index"],
        },
    },
    {
        "name": "pptx_export_pdf",
        "description": "Export a .pptx deck to .pdf 100% offline.",
        "inputSchema": {
            "type": "object",
            "properties": {"filepath": {"type": "string"}},
            "required": ["filepath"],
        },
    },
    {
        "name": "pptx_open_in_powerpoint",
        "description": "Open a .pptx file in Microsoft PowerPoint (or default macOS viewer).",
        "inputSchema": {
            "type": "object",
            "properties": {"filepath": {"type": "string"}},
            "required": ["filepath"],
        },
    },
]


def _resolve_pptx_path(filepath: str) -> Path:
    p = Path(filepath).expanduser()
    if not p.is_absolute():
        p = settings.OUTPUTS_DIR / p
    p = p.resolve()
    if p.suffix.lower() != ".pptx" or not p.exists():
        raise FileNotFoundError(f"PPTX file not found: {p}")
    return p


def _handle_tool_call(name: str, args: Dict[str, Any]) -> Dict[str, Any]:
    if name == "pptx_list_decks":
        settings.OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
        files = sorted(settings.OUTPUTS_DIR.glob("*.pptx"), key=lambda x: x.stat().st_mtime, reverse=True)
        return {
            "count": len(files),
            "decks": [{"filename": f.name, "filepath": str(f), "size_bytes": f.stat().st_size} for f in files],
        }

    if name == "pptx_create_deck":
        return create_pptx(
            title=args["title"],
            subtitle=args.get("subtitle", "Executive Presentation"),
            slides_spec=args["slides"],
            theme=args.get("theme", "editorial_light"),
            filename=args.get("filename"),
        )

    if name == "pptx_inspect_deck":
        p = _resolve_pptx_path(args["filepath"])
        prs = Presentation(str(p))
        slides_info = []
        for idx, slide in enumerate(prs.slides, start=1):
            texts = [sh.text_frame.text.strip() for sh in slide.shapes if sh.has_text_frame and sh.text_frame.text.strip()]
            notes_txt = ""
            if slide.has_notes_slide and slide.notes_slide.notes_text_frame:
                notes_txt = slide.notes_slide.notes_text_frame.text.strip()
            slides_info.append({
                "slide_index": idx,
                "title": texts[0] if texts else "",
                "text_blocks": texts[1:],
                "notes": notes_txt,
            })
        return {
            "filepath": str(p),
            "slide_count": len(prs.slides),
            "overflow_warnings": check_pptx_overflow(prs),
            "slides": slides_info,
        }

    if name == "pptx_add_slide":
        p = _resolve_pptx_path(args["filepath"])
        prs = Presentation(str(p))
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        _set_slide_bg(slide, ED_BG)

        hdr = slide.shapes.add_textbox(Inches(0.8), Inches(0.45), Inches(11.7), Inches(0.85))
        hp = hdr.text_frame.paragraphs[0]
        hp.text = args["title"]
        hp.font.name = "Helvetica Neue"
        hp.font.size = Pt(24)
        hp.font.bold = True
        hp.font.color.rgb = ED_TEXT

        line = slide.shapes.add_shape(1, Inches(0.8), Inches(1.25), Inches(11.7), Inches(0.02))
        line.fill.solid()
        line.fill.fore_color.rgb = ED_DIVIDER
        line.line.fill.background()

        body = slide.shapes.add_textbox(Inches(0.8), Inches(1.65), Inches(11.7), Inches(5.0))
        btf = body.text_frame
        btf.word_wrap = True
        for i, b in enumerate(args.get("bullets", [])[:7]):
            bp = btf.paragraphs[0] if i == 0 else btf.add_paragraph()
            bp.text = f"—  {b}"
            bp.font.name = "Helvetica Neue"
            bp.font.size = Pt(17)
            bp.font.color.rgb = ED_TEXT
            bp.space_after = Pt(14)

        if args.get("notes"):
            slide.notes_slide.notes_text_frame.text = str(args["notes"])
        if args.get("transition"):
            _apply_slide_transition(slide, str(args["transition"]))
        if args.get("animate_bullets"):
            _apply_click_entrance_animation(slide, body.shape_id)

        prs.save(str(p))
        return {"filepath": str(p), "slide_count": len(prs.slides), "added_title": args["title"]}

    if name == "pptx_update_slide":
        p = _resolve_pptx_path(args["filepath"])
        prs = Presentation(str(p))
        idx = int(args["slide_index"]) - 1
        if idx < 0 or idx >= len(prs.slides):
            raise IndexError(f"slide_index must be between 1 and {len(prs.slides)}")
        slide = prs.slides[idx]
        text_shapes = [sh for sh in slide.shapes if sh.has_text_frame]
        if args.get("title") is not None and len(text_shapes) >= 1:
            text_shapes[0].text_frame.paragraphs[0].text = str(args["title"])
        if args.get("bullets") is not None and len(text_shapes) >= 2:
            tf = text_shapes[1].text_frame
            tf.clear()
            for i, b in enumerate(args["bullets"][:7]):
                bp = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
                bp.text = f"—  {b}"
                bp.font.name = "Helvetica Neue"
                bp.font.size = Pt(17)
                bp.font.color.rgb = ED_TEXT
        if args.get("notes") is not None:
            slide.notes_slide.notes_text_frame.text = str(args["notes"])
        prs.save(str(p))
        return {"filepath": str(p), "updated_slide": args["slide_index"]}

    if name == "pptx_export_pdf":
        p = _resolve_pptx_path(args["filepath"])
        return export_to_pdf(p)

    if name == "pptx_open_in_powerpoint":
        p = _resolve_pptx_path(args["filepath"])
        app_path = Path("/Applications/Microsoft PowerPoint.app")
        cmd = ["open", "-a", str(app_path), str(p)] if app_path.exists() else ["open", str(p)]
        subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return {"opened": str(p), "app": "Microsoft PowerPoint" if app_path.exists() else "Default Viewer"}

    raise ValueError(f"Unknown tool: {name}")


def main() -> None:
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            continue
        req_id = req.get("id")
        method = req.get("method", "")
        params = req.get("params") or {}

        if method == "notifications/initialized":
            continue

        try:
            if method == "initialize":
                result = {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "powerpoint-mcp", "version": "1.0.0"},
                }
            elif method == "tools/list":
                result = {"tools": TOOLS_SPEC}
            elif method == "tools/call":
                tool_name = params.get("name", "")
                tool_args = params.get("arguments") or {}
                out = _handle_tool_call(tool_name, tool_args)
                result = {"content": [{"type": "text", "text": json.dumps(out, indent=2)}]}
            else:
                raise ValueError(f"Unsupported method: {method}")
            resp = {"jsonrpc": "2.0", "id": req_id, "result": result}
        except Exception as exc:
            resp = {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32000, "message": str(exc)}}

        if req_id is not None:
            sys.stdout.write(json.dumps(resp) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
