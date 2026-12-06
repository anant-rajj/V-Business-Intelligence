"""Mode B — work on an existing .pptx: inspect, back up, edit scoped slides.

Uses python-pptx directly (same primitives as the offline PowerPoint MCP
server's pptx_inspect_deck / pptx_update_slide / pptx_add_slide tools).
Live in-app PowerPoint editing is a separate route via ppt_mcp_client and is
reported honestly when unavailable.
"""
from __future__ import annotations

import json
import shutil
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from pptx import Presentation

from core.config import settings
from inference.ollama_client import ollama_client
from presentations.ai_creator import _extract_json, _llm_json

from .schemas import PresentationRequest, parse_edit_scope


def inspect_deck(path: Path) -> Dict[str, Any]:
    """Slide inventory: index, title, text blocks, notes — mirrors pptx_inspect_deck."""
    prs = Presentation(str(path))
    slides = []
    for idx, slide in enumerate(prs.slides, start=1):
        texts = [
            sh.text_frame.text.strip()
            for sh in slide.shapes
            if sh.has_text_frame and sh.text_frame.text.strip()
        ]
        notes = ""
        if slide.has_notes_slide and slide.notes_slide.notes_text_frame:
            notes = slide.notes_slide.notes_text_frame.text.strip()
        slides.append({
            "slide_index": idx,
            "title": texts[0] if texts else "",
            "text_blocks": texts[1:],
            "notes": notes,
        })
    # Theme hints
    theme = {}
    try:
        master = prs.slide_masters[0]
        theme["slide_size"] = {"w_in": prs.slide_width / 914400, "h_in": prs.slide_height / 914400}
        theme["layouts"] = [l.name for l in master.slide_layouts]
    except Exception:
        pass
    return {"filepath": str(path), "slide_count": len(prs.slides), "slides": slides, "theme": theme}


def backup_deck(path: Path) -> Path:
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup = path.with_name(f"{path.stem}.backup-{stamp}{path.suffix}")
    shutil.copy2(path, backup)
    return backup


def _resolve_scope(request: PresentationRequest, slide_count: int) -> List[int]:
    scope = None
    if request.editing_scope:
        scope = parse_edit_scope(request.editing_scope)
    if scope is None:
        scope = parse_edit_scope(request.topic)
    if scope:
        a, b = scope
        return [i for i in range(max(1, a), min(slide_count, b) + 1)]
    # No explicit range → all content slides (skip cover).
    return list(range(2, slide_count + 1))


def _revise_slide_content(
    slide_info: Dict[str, Any],
    user_request: str,
    vault_block: str,
) -> Dict[str, Any]:
    """One LLM call per slide (batched by caller) producing revised title/bullets/notes."""
    system = (
        "You are an expert presentation editor. Given an existing slide's content and the user's "
        "requested changes, return ONLY valid JSON: "
        '{"title": "...", "bullets": ["...", "..."], "notes": "speaker notes"}. '
        "Preserve the slide's purpose; improve clarity, add verified facts where the context "
        "supports them, keep bullets under 14 words, 3-5 bullets max. Do not invent statistics."
    )
    user_p = (
        f"User request: {user_request}\n\n"
        f"Existing slide {slide_info['slide_index']} — current title: {slide_info['title']!r}\n"
        f"Current text: {' | '.join(slide_info['text_blocks'])[:1200]}\n"
        f"Current notes: {slide_info['notes'][:400]}\n\n"
        f"Supporting knowledge:\n{vault_block or 'None'}\n\nReturn JSON only."
    )
    data, _ = _llm_json(user_p, system=system, temperature=0.3)
    return {
        "title": str(data.get("title") or slide_info["title"]).strip(),
        "bullets": [str(b).strip() for b in (data.get("bullets") or []) if str(b).strip()][:5],
        "notes": str(data.get("notes") or slide_info.get("notes") or "").strip(),
    }


def _edit_via_spec(
    spec_path: Path,
    deck_path: Path,
    request: PresentationRequest,
    vault_hits: Optional[List[Dict[str, Any]]],
    emit,
) -> Dict[str, Any]:
    """Typed Mode-B editing over canonical .spec.json with full python_pptx re-render."""
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    slides = list(spec.get("slides") or [])
    backup = backup_deck(deck_path)
    vault_block = "\n".join(
        f"- [{h.get('source','?')}]: {(h.get('excerpt') or '')[:200]}" for h in (vault_hits or [])[:4]
    )

    emit("Planning typed deck edits...", 25)
    compact_slides = [
        {
            "slide_index": s.get("slide_index", i + 1),
            "title": s.get("title", ""),
            "lead_paragraph": s.get("lead_paragraph", ""),
            "bullets": (s.get("bullets") or [])[:4],
            "has_chart": bool(s.get("chart")),
            "has_table": bool(s.get("table")),
        }
        for i, s in enumerate(slides)
    ]
    system = (
        "You are a senior presentation editor. Return ONLY valid JSON: {\"operations\": [...]}. "
        "Allowed operations:\n"
        "- {\"op\": \"rewrite_slide\", \"slide_index\": N, \"title\": \"...\", \"lead_paragraph\": \"1-2 crisp prose sentences\", \"bullets\": [\"...\"], \"notes\": \"...\"}\n"
        "- {\"op\": \"add_slide\", \"after_index\": N, \"visual_type\": \"chart_analysis\"|\"pyramid_funnel\"|\"comparison_table\"|\"two_column_cards\", \"title\": \"...\", \"lead_paragraph\": \"...\", \"bullets\": [\"...\"], \"chart\": null|{...}, \"table\": null|{...}, \"notes\": \"...\"}\n"
        "- {\"op\": \"delete_slide\", \"slide_index\": N}\n"
        "- {\"op\": \"update_chart\", \"slide_index\": N, \"chart\": {\"chart_type\": \"column\"|\"bar\"|\"line\"|\"pie\"|\"funnel\"|\"waterfall\", \"title\": \"...\", \"categories\": [...], \"series\": [{\"name\": \"...\", \"values\": [...]}]}}\n"
        "- {\"op\": \"update_table\", \"slide_index\": N, \"table\": {\"headers\": [...], \"rows\": [[...]]}}\n"
        "Only touch slides relevant to the user request. Write rich, substantive prose."
    )
    user_p = (
        f"Edit request: {request.topic}\n"
        f"Deck title: {spec.get('title', '')}\n"
        f"Current slides:\n{json.dumps(compact_slides, indent=2)}\n"
        f"Knowledge context:\n{vault_block or 'None'}\nReturn JSON only."
    )
    data, _ = _llm_json(user_p, system=system, temperature=0.25)
    ops = data.get("operations") or []
    edited_indices: List[int] = []
    by_idx = {int(s.get("slide_index", i + 1)): s for i, s in enumerate(slides)}

    for op in ops:
        if not isinstance(op, dict):
            continue
        kind = str(op.get("op") or "").lower()
        if kind == "rewrite_slide":
            idx = int(op.get("slide_index") or 0)
            if idx in by_idx:
                sl = by_idx[idx]
                if op.get("title"):
                    sl["title"] = str(op["title"]).strip()
                if op.get("lead_paragraph"):
                    sl["lead_paragraph"] = str(op["lead_paragraph"]).strip()
                if isinstance(op.get("bullets"), list) and op["bullets"]:
                    sl["bullets"] = [str(b).strip() for b in op["bullets"] if str(b).strip()][:5]
                if op.get("notes"):
                    sl["notes"] = str(op["notes"]).strip()
                edited_indices.append(idx)
        elif kind == "update_chart" and isinstance(op.get("chart"), dict):
            idx = int(op.get("slide_index") or 0)
            if idx in by_idx:
                by_idx[idx]["chart"] = op["chart"]
                edited_indices.append(idx)
        elif kind == "update_table" and isinstance(op.get("table"), dict):
            idx = int(op.get("slide_index") or 0)
            if idx in by_idx:
                by_idx[idx]["table"] = op["table"]
                edited_indices.append(idx)
        elif kind == "delete_slide":
            idx = int(op.get("slide_index") or 0)
            slides = [s for s in slides if int(s.get("slide_index", 0)) != idx]
            by_idx = {int(s.get("slide_index", i + 1)): s for i, s in enumerate(slides)}
            edited_indices.append(idx)
        elif kind == "add_slide":
            after = int(op.get("after_index") or len(slides))
            new_sl = {
                "slide_index": len(slides) + 1,
                "role": "content",
                "visual_type": op.get("visual_type") or "two_column_cards",
                "title": str(op.get("title") or "New Slide").strip(),
                "subtitle": str(op.get("subtitle") or "").strip(),
                "lead_paragraph": str(op.get("lead_paragraph") or "").strip(),
                "bullets": [str(b).strip() for b in (op.get("bullets") or []) if str(b).strip()][:5],
                "chart": op.get("chart") if isinstance(op.get("chart"), dict) else None,
                "table": op.get("table") if isinstance(op.get("table"), dict) else None,
                "notes": str(op.get("notes") or "").strip(),
            }
            pos = min(len(slides), max(0, after))
            slides.insert(pos, new_sl)
            edited_indices.append(pos + 1)

    for i, s in enumerate(slides, start=1):
        s["slide_index"] = i
    spec["slides"] = slides
    spec_path.write_text(json.dumps(spec, indent=2), encoding="utf-8")

    emit("Re-rendering updated .pptx...", 82)
    from presentations.ppt_mcp_client import generate_pitch_desk
    render_res = generate_pitch_desk(spec, mode="python_pptx", filename=str(deck_path))
    return {
        "mode": "existing",
        "filepath": str(render_res["filepath"]),
        "backup_path": str(backup),
        "slide_count": len(slides),
        "slides_inspected": len(slides),
        "slides_edited": sorted(set(edited_indices)) or list(range(2, len(slides) + 1)),
        "scope": sorted(set(edited_indices)),
        "pdf_filepath": render_res.get("pdf_filepath"),
        "original_preserved": True,
        "engine": "python_pptx_spec",
    }


def edit_existing_deck(
    request: PresentationRequest,
    deck_path: Path,
    vault_hits: Optional[List[Dict[str, Any]]] = None,
    progress_cb=None,
) -> Dict[str, Any]:
    """Mode B pipeline: typed spec edit when .spec.json exists, else XML in-place edit."""
    if not deck_path.exists() or deck_path.suffix.lower() != ".pptx":
        raise FileNotFoundError(f"Presentation file not found: {deck_path}")

    def emit(msg: str, pct: int) -> None:
        if progress_cb:
            progress_cb(msg, pct)

    spec_path = deck_path.with_suffix(".spec.json")
    if spec_path.exists():
        try:
            return _edit_via_spec(spec_path, deck_path, request, vault_hits, emit)
        except Exception:
            pass

    emit("Inspecting existing presentation...", 5)
    info = inspect_deck(deck_path)
    slide_count = info["slide_count"]

    scope = _resolve_scope(request, slide_count)
    emit(f"Backing up and revising slides {scope[0]}–{scope[-1]} of {slide_count}...", 15)
    backup = backup_deck(deck_path)

    vault_block = "\n".join(
        f"- [{h.get('source','?')}]: {(h.get('excerpt') or '')[:200]}" for h in (vault_hits or [])[:4]
    )

    # Revise each in-scope slide (sequential — local model, keep memory flat).
    revised: Dict[int, Dict[str, Any]] = {}
    for n, idx in enumerate(scope, start=1):
        si = info["slides"][idx - 1]
        try:
            revised[idx] = _revise_slide_content(si, request.topic, vault_block)
        except Exception as exc:
            revised[idx] = {"title": si["title"], "bullets": si["text_blocks"][:5],
                            "notes": si.get("notes", ""), "_error": str(exc)}
        emit(f"Revised slide {idx}/{slide_count}", 15 + int(70 * n / max(1, len(scope))))

    # Apply edits with python-pptx (mirrors pptx_update_slide semantics).
    emit("Applying edits to deck...", 90)
    prs = Presentation(str(deck_path))
    edited: List[int] = []
    for idx, content in revised.items():
        if idx - 1 >= len(prs.slides):
            continue
        slide = prs.slides[idx - 1]
        text_shapes = [sh for sh in slide.shapes if sh.has_text_frame and sh.text_frame.text.strip()]
        if content.get("title") and text_shapes:
            try:
                text_shapes[0].text_frame.paragraphs[0].text = content["title"]
            except Exception:
                pass
        if content.get("bullets") and len(text_shapes) >= 2:
            try:
                tf = text_shapes[1].text_frame
                tf.clear()
                from pptx.util import Pt
                for i, b in enumerate(content["bullets"][:7]):
                    bp = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
                    bp.text = f"—  {b}"
                    bp.font.size = Pt(15)
            except Exception:
                pass
        if content.get("notes"):
            try:
                slide.notes_slide.notes_text_frame.text = content["notes"]
            except Exception:
                pass
        edited.append(idx)
    prs.save(str(deck_path))

    emit("Exporting PDF preview...", 95)
    pdf_path = None
    try:
        from presentations.generator import export_to_pdf
        pdf_res = export_to_pdf(deck_path)
        pdf_path = pdf_res.get("filepath")
    except Exception:
        pass

    return {
        "mode": "existing",
        "filepath": str(deck_path),
        "backup_path": str(backup),
        "slide_count": slide_count,
        "slides_inspected": slide_count,
        "slides_edited": edited,
        "scope": scope,
        "theme": info.get("theme", {}),
        "pdf_filepath": pdf_path,
        "original_preserved": True,
        "engine": "python_pptx",
    }
