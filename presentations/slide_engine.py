"""Native Editable PowerPoint Slide Design Engine, Versioning, and Multi-Format Exporter."""
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import fitz
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches, Pt

from core.config import settings
from core.database import db
from finance.engine import FinancialInputs, compute_financial_model, export_financial_workbook
from presentations.generator import create_docx, export_to_pdf
from presentations.ingestion import get_required_attributions
from presentations.matcher import assign_slide_layouts
from presentations.quality_checker import audit_presentation
from presentations.template_universe import THEME_BY_ID, THEMES, ThemeSpec


VERSIONS_DIR = settings.BASE_DIR / "presentations" / "versions"
PREVIEWS_DIR = settings.OUTPUTS_DIR / "previews"


def _rgb(hex_str: str) -> RGBColor:
    h = hex_str.lstrip("#")
    return RGBColor(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def _set_bg(slide, color: RGBColor) -> None:
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = color


def _add_card(slide, left: float, top: float, width: float, height: float, fill_hex: str, border_hex: Optional[str] = None):
    shape = slide.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE, Inches(left), Inches(top), Inches(width), Inches(height)
    )
    shape.fill.solid()
    shape.fill.fore_color.rgb = _rgb(fill_hex)
    if border_hex:
        shape.line.color.rgb = _rgb(border_hex)
        shape.line.width = Pt(1.2)
    else:
        shape.line.fill.background()
    return shape


def _render_funnel_chart(slide, labels: List[str], values: List[float], title: str, left: float, top: float, width: float, height: float) -> None:
    """Render an editable native PowerPoint funnel using tapered shapes + labels."""
    if title:
        ttb = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(0.35))
        tp = ttb.text_frame.paragraphs[0]
        tp.text = str(title)
        tp.font.name = "Calibri"
        tp.font.size = Pt(13)
        tp.font.bold = True
        tp.font.color.rgb = _rgb("#000000")
        top += 0.38
        height = max(1.8, height - 0.38)

    n = max(1, min(len(labels), 6))
    gap = 0.08
    tier_h = (height - gap * (n - 1)) / n
    fills = ["#1E3A8A", "#2563EB", "#3B82F6", "#60A5FA", "#93C5FD", "#BFDBFE"]
    for i in range(n):
        frac = 1.0 - (i * 0.55 / max(n - 1, 1)) if n > 1 else 1.0
        w = max(width * 0.38, width * frac)
        x = left + (width - w) / 2.0
        y = top + i * (tier_h + gap)
        shp = slide.shapes.add_shape(MSO_SHAPE.TRAPEZOID, Inches(x), Inches(y), Inches(w), Inches(tier_h))
        # Rotate trapezoid 180 deg so wider edge is on top (true funnel shape)
        shp.rotation = 180
        shp.fill.solid()
        shp.fill.fore_color.rgb = _rgb(fills[i % len(fills)])
        shp.line.color.rgb = _rgb("#FFFFFF")
        shp.line.width = Pt(1.0)
        # Overlay unrotated textbox so text reads upright
        lbl_tb = slide.shapes.add_textbox(Inches(x + 0.08), Inches(y + 0.04), Inches(w - 0.16), Inches(tier_h - 0.08))
        ltf = lbl_tb.text_frame
        ltf.word_wrap = True
        lp = ltf.paragraphs[0]
        lp.alignment = PP_ALIGN.CENTER
        val_txt = ""
        if i < len(values):
            v = values[i]
            val_txt = f": {int(v):,}" if abs(v - round(v)) < 1e-6 else f": {v:,.1f}"
            if i > 0 and values[i - 1] > 0:
                conv = (v / values[i - 1]) * 100.0
                val_txt += f" ({conv:.0f}%)"
            elif i == 0 and len(values) > 1 and v > 0:
                overall = (values[-1] / v) * 100.0
                val_txt += f" (100% -> {overall:.1f}% end)"
        lp.text = f"{labels[i]}{val_txt}"
        lp.font.name = "Calibri"
        lp.font.size = Pt(11)
        lp.font.bold = True
        lp.font.color.rgb = _rgb("#FFFFFF" if i < 3 else "#000000")


def _render_waterfall_chart(slide, labels: List[str], values: List[float], title: str, left: float, top: float, width: float, height: float) -> None:
    """Render an editable native PowerPoint waterfall bridge chart."""
    if title:
        ttb = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(0.35))
        tp = ttb.text_frame.paragraphs[0]
        tp.text = str(title)
        tp.font.name = "Calibri"
        tp.font.size = Pt(13)
        tp.font.bold = True
        tp.font.color.rgb = _rgb("#000000")
        top += 0.38
        height = max(1.8, height - 0.38)

    n = min(len(labels), len(values), 8)
    if n == 0:
        return
    running = []
    cur = 0.0
    for i in range(n):
        v = float(values[i])
        if i == 0:
            running.append((0.0, v))
            cur = v
        else:
            running.append((cur, cur + v))
            cur += v
    lo = min(0.0, *(min(a, b) for a, b in running))
    hi = max(1.0, *(max(a, b) for a, b in running))
    span = max(hi - lo, 1e-6)
    plot_h = height - 0.45
    base_y = top + 0.2 + plot_h * (hi / span)

    # Zero baseline
    zline = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(left), Inches(base_y), Inches(width), Inches(0.012))
    zline.fill.solid()
    zline.fill.fore_color.rgb = _rgb("#94A3B8")
    zline.line.fill.background()

    slot_w = width / n
    bar_w = slot_w * 0.62
    for i in range(n):
        a, b = running[i]
        y_top = top + 0.2 + plot_h * ((hi - max(a, b)) / span)
        y_bot = top + 0.2 + plot_h * ((hi - min(a, b)) / span)
        bh = max(0.06, y_bot - y_top)
        bx = left + i * slot_w + (slot_w - bar_w) / 2.0
        bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(bx), Inches(y_top), Inches(bar_w), Inches(bh))
        bar.fill.solid()
        if i == 0:
            bar.fill.fore_color.rgb = _rgb("#1E3A8A")
        elif values[i] >= 0:
            bar.fill.fore_color.rgb = _rgb("#2563EB")
        else:
            bar.fill.fore_color.rgb = _rgb("#DC2626")
        bar.line.fill.background()

        # Value label
        vtb = slide.shapes.add_textbox(Inches(bx - 0.08), Inches(max(top, y_top - 0.22)), Inches(bar_w + 0.16), Inches(0.22))
        vp = vtb.text_frame.paragraphs[0]
        vp.alignment = PP_ALIGN.CENTER
        v = values[i]
        vp.text = f"{int(v):+d}" if i > 0 and abs(v - round(v)) < 1e-6 else (f"{int(v):,}" if abs(v - round(v)) < 1e-6 else f"{v:,.1f}")
        vp.font.name = "Calibri"
        vp.font.size = Pt(9)
        vp.font.bold = True
        vp.font.color.rgb = _rgb("#000000")

        # Category label
        ctb = slide.shapes.add_textbox(Inches(bx - 0.1), Inches(top + plot_h + 0.22), Inches(bar_w + 0.2), Inches(0.28))
        ctf = ctb.text_frame
        ctf.word_wrap = True
        cp = ctf.paragraphs[0]
        cp.alignment = PP_ALIGN.CENTER
        cp.text = str(labels[i])[:16]
        cp.font.name = "Calibri"
        cp.font.size = Pt(9)
        cp.font.color.rgb = _rgb("#334155")


def _add_native_chart(slide, chart_spec: Dict[str, Any], theme: ThemeSpec, left: float, top: float, width: float, height: float) -> None:
    labels = [str(x) for x in chart_spec.get("labels", ["Q1", "Q2", "Q3", "Q4"])]
    values = [float(x) for x in chart_spec.get("values", [10, 25, 45, 70])]
    series_name = str(chart_spec.get("unit") or chart_spec.get("series_name") or "Value")
    ctype_key = str(chart_spec.get("chart_type", "column_clustered")).lower()

    if ctype_key in ("funnel", "pyramid_funnel"):
        _render_funnel_chart(slide, labels, values, str(chart_spec.get("title", "Conversion Funnel")), left, top, width, height)
        return
    if ctype_key == "waterfall":
        _render_waterfall_chart(slide, labels, values, str(chart_spec.get("title", "Bridge Analysis")), left, top, width, height)
        return

    chart_data = CategoryChartData()
    chart_data.categories = labels
    series_list = chart_spec.get("series")
    if isinstance(series_list, list) and series_list:
        for idx, sr in enumerate(series_list):
            if isinstance(sr, dict) and sr.get("values"):
                chart_data.add_series(str(sr.get("name") or f"Series {idx + 1}"), [float(v) for v in sr["values"]])
    else:
        chart_data.add_series(series_name, values)

    chart_map = {
        "column": XL_CHART_TYPE.COLUMN_CLUSTERED,
        "column_clustered": XL_CHART_TYPE.COLUMN_CLUSTERED,
        "column_stacked": XL_CHART_TYPE.COLUMN_STACKED,
        "bar": XL_CHART_TYPE.BAR_CLUSTERED,
        "bar_clustered": XL_CHART_TYPE.BAR_CLUSTERED,
        "bar_stacked": XL_CHART_TYPE.BAR_STACKED,
        "line": XL_CHART_TYPE.LINE_MARKERS,
        "line_markers": XL_CHART_TYPE.LINE_MARKERS,
        "area": XL_CHART_TYPE.AREA,
        "area_stacked": XL_CHART_TYPE.AREA_STACKED,
        "pie": XL_CHART_TYPE.PIE,
        "pie_clean": XL_CHART_TYPE.PIE,
        "doughnut": XL_CHART_TYPE.DOUGHNUT,
        "doughnut_kpi": XL_CHART_TYPE.DOUGHNUT,
        "scatter": XL_CHART_TYPE.XY_SCATTER,
        "scatter_lines": XL_CHART_TYPE.XY_SCATTER_LINES_NO_MARKERS,
        "radar": XL_CHART_TYPE.RADAR,
    }
    xl_type = chart_map.get(ctype_key, XL_CHART_TYPE.COLUMN_CLUSTERED)
    chart_frame = slide.shapes.add_chart(xl_type, Inches(left), Inches(top), Inches(width), Inches(height), chart_data)
    chart = chart_frame.chart
    chart.has_title = True
    chart.chart_title.text_frame.text = str(chart_spec.get("title", "Projected Performance"))
    chart.chart_title.text_frame.paragraphs[0].font.size = Pt(13)
    chart.chart_title.text_frame.paragraphs[0].font.color.rgb = _rgb(theme.text_hex)
    multi_series = isinstance(series_list, list) and len(series_list) > 1
    chart.has_legend = multi_series or ctype_key in ("pie", "pie_clean", "doughnut", "doughnut_kpi", "radar", "scatter", "scatter_lines")
    if chart.has_legend:
        chart.legend.position = XL_LEGEND_POSITION.BOTTOM
    try:
        plot = chart.plots[0]
        plot.has_data_labels = True
        dl = plot.data_labels
        dl.font.size = Pt(9)
        dl.font.color.rgb = _rgb(theme.text_hex)
    except Exception:
        pass

    # Apply theme primary color to series
    try:
        plot = chart.plots[0]
        if plot.series:
            plot.series[0].format.fill.solid()
            plot.series[0].format.fill.fore_color.rgb = _rgb(theme.primary_hex)
    except Exception:
        pass


def _render_cover(
    slide,
    title: str,
    subtitle: str,
    theme: ThemeSpec,
    logo_path: Optional[str] = None,
    cover_image_path: Optional[str] = None,
) -> None:
    _set_bg(slide, _rgb(theme.bg_hex))
    has_hero = bool(cover_image_path and Path(cover_image_path).exists())

    # Subtle vertical accent bar on left
    accent = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, Inches(0.65), Inches(1.8), Inches(0.1), Inches(3.6)
    )
    accent.fill.solid()
    accent.fill.fore_color.rgb = _rgb(theme.primary_hex)
    accent.line.fill.background()

    text_w = 6.2 if has_hero else 11.4
    tb = slide.shapes.add_textbox(Inches(0.95), Inches(1.85), Inches(text_w), Inches(2.3))
    tf = tb.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = title
    p.font.name = theme.title_font
    p.font.size = Pt(34 if has_hero else 38)
    p.font.bold = True
    p.font.color.rgb = _rgb(theme.text_hex)

    if subtitle:
        stb = slide.shapes.add_textbox(Inches(0.95), Inches(4.25), Inches(text_w), Inches(1.3))
        stf = stb.text_frame
        stf.word_wrap = True
        sp = stf.paragraphs[0]
        sp.text = subtitle
        sp.font.name = theme.body_font
        sp.font.size = Pt(16 if has_hero else 18)
        sp.font.color.rgb = _rgb(theme.muted_hex)

    if has_hero:
        try:
            slide.shapes.add_picture(
                str(cover_image_path),
                Inches(7.45),
                Inches(0.75),
                width=Inches(5.35),
                height=Inches(6.0),
            )
        except Exception:
            pass

    if logo_path and Path(logo_path).exists():
        try:
            slide.shapes.add_picture(logo_path, Inches(0.95), Inches(0.45), height=Inches(0.55))
        except Exception:
            pass


def _render_header(slide, title: str, theme: ThemeSpec, slide_num: int, attribution: str = "") -> None:
    _set_bg(slide, _rgb(theme.bg_hex))

    hdr = slide.shapes.add_textbox(Inches(0.7), Inches(0.42), Inches(11.9), Inches(0.72))
    htf = hdr.text_frame
    htf.word_wrap = True
    hp = htf.paragraphs[0]
    hp.text = title
    hp.font.name = theme.title_font
    hp.font.size = Pt(23)
    hp.font.bold = True
    hp.font.color.rgb = _rgb(theme.text_hex)

    line = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.7), Inches(1.2), Inches(11.9), Inches(0.018))
    line.fill.solid()
    line.fill.fore_color.rgb = _rgb(theme.primary_hex)
    line.line.fill.background()

    if attribution:
        atb = slide.shapes.add_textbox(Inches(0.7), Inches(6.95), Inches(10.5), Inches(0.35))
        ap = atb.text_frame.paragraphs[0]
        ap.text = attribution[:110]
        ap.font.name = theme.body_font
        ap.font.size = Pt(10)
        ap.font.color.rgb = _rgb(theme.muted_hex)

    ntb = slide.shapes.add_textbox(Inches(12.0), Inches(6.95), Inches(0.65), Inches(0.35))
    np = ntb.text_frame.paragraphs[0]
    np.text = str(slide_num)
    np.alignment = PP_ALIGN.RIGHT
    np.font.name = theme.body_font
    np.font.size = Pt(10)
    np.font.color.rgb = _rgb(theme.muted_hex)


def _style_table_cell_xml(cell, *, is_header: bool, is_last_row: bool, right_align: bool) -> None:
    """Consultant-grade table borders: zero vertical borders, thin horizontal #CBD5E1 dividers only."""
    from pptx.oxml import parse_xml
    from pptx.oxml.ns import nsdecls

    cell.margin_left = Inches(0.12)
    cell.margin_right = Inches(0.12)
    cell.margin_top = Inches(0.07)
    cell.margin_bottom = Inches(0.07)
    if cell.text_frame.paragraphs:
        cell.text_frame.paragraphs[0].alignment = PP_ALIGN.RIGHT if right_align else PP_ALIGN.LEFT

    tcPr = cell._tc.get_or_add_tcPr()
    for tag in ("a:lnL", "a:lnR", "a:lnT", "a:lnB"):
        existing = tcPr.find(f"{{{tcPr.nsmap['a']}}}{tag.split(':')[1]}")
        if existing is not None:
            tcPr.remove(existing)
    no_line = lambda side: parse_xml(f'<a:{side} {nsdecls("a")} w="0"><a:noFill/></a:{side}>')
    tcPr.append(no_line("lnL"))
    tcPr.append(no_line("lnR"))
    tcPr.append(no_line("lnT"))
    if is_header:
        tcPr.append(parse_xml(f'<a:lnB {nsdecls("a")} w="12700"><a:solidFill><a:srgbClr val="000000"/></a:solidFill></a:lnB>'))
    else:
        col = "BFBFBF" if is_last_row else "D9D9D9"
        w = "12700" if is_last_row else "6350"
        tcPr.append(parse_xml(f'<a:lnB {nsdecls("a")} w="{w}"><a:solidFill><a:srgbClr val="{col}"/></a:solidFill></a:lnB>'))


def _render_bullets_box(slide, bullets: List[str], theme: ThemeSpec, left: float, top: float, width: float, height: float, font_size: int = 15) -> None:
    tb = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = tb.text_frame
    tf.word_wrap = True
    for i, b in enumerate(bullets[:6]):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.space_after = Pt(12)
        if ":" in b and len(b.split(":", 1)[0]) <= 48:
            lead, rest = b.split(":", 1)
            r1 = p.add_run()
            r1.text = f"•  {lead.strip()}: "
            r1.font.name = theme.body_font
            r1.font.size = Pt(font_size)
            r1.font.bold = True
            r1.font.color.rgb = _rgb(theme.text_hex)
            r2 = p.add_run()
            r2.text = rest.strip()
            r2.font.name = theme.body_font
            r2.font.size = Pt(font_size)
            r2.font.bold = False
            r2.font.color.rgb = _rgb("#334155")
        else:
            p.text = f"•  {b}"
            p.font.name = theme.body_font
            p.font.size = Pt(font_size)
            p.font.color.rgb = _rgb(theme.text_hex)


def _render_content_slide(slide, spec: Dict[str, Any], theme: ThemeSpec, slide_num: int, attribution: str = "") -> None:
    if spec.get("role") == "section_divider":
        _set_bg(slide, _rgb(theme.bg_hex))
        bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.85), Inches(2.5), Inches(0.12), Inches(2.0))
        bar.fill.solid()
        bar.fill.fore_color.rgb = _rgb(theme.primary_hex)
        bar.line.fill.background()
        tb = slide.shapes.add_textbox(Inches(1.2), Inches(2.6), Inches(10.9), Inches(2.0))
        tf = tb.text_frame
        tf.word_wrap = True
        p = tf.paragraphs[0]
        p.text = spec.get("title", f"Section {slide_num}")
        p.font.name = theme.title_font
        p.font.size = Pt(34)
        p.font.bold = True
        p.font.color.rgb = _rgb(theme.text_hex)
        if spec.get("notes"):
            slide.notes_slide.notes_text_frame.text = str(spec["notes"])
        return

    _render_header(slide, spec.get("title", f"Slide {slide_num}"), theme, slide_num, attribution=attribution)
    layout_id = spec.get("layout_id", "executive_summary__classic")
    family = layout_id.split("__")[0]
    variant = layout_id.split("__")[1] if "__" in layout_id else "classic"
    bullets = [str(x).strip() for x in (spec.get("bullets") or []) if str(x).strip()]
    # Fallback: if diagram_steps was populated instead of bullets, render those cleanly so no slide is blank.
    if not bullets and isinstance(spec.get("diagram_steps"), list):
        for ds_item in spec["diagram_steps"]:
            if isinstance(ds_item, dict):
                st = str(ds_item.get("step") or "").strip()
                dt = str(ds_item.get("detail") or "").strip()
                if st and dt:
                    bullets.append(f"{st}: {dt}")
                elif st or dt:
                    bullets.append(st or dt)
    table_data = spec.get("table")
    chart_data = spec.get("chart")
    kpis = spec.get("kpis", [])

    if spec.get("notes"):
        slide.notes_slide.notes_text_frame.text = str(spec["notes"])

    # Clean lead paragraph + KPI strip at top (never drop lead_paragraph when KPIs exist)
    top_y = 1.38
    lead_para = str(spec.get("lead_paragraph") or "").strip()
    if lead_para:
        lead_h = 0.72 if kpis else 0.85
        ltb = slide.shapes.add_textbox(Inches(0.7), Inches(top_y), Inches(11.9), Inches(lead_h))
        ltf = ltb.text_frame
        ltf.word_wrap = True
        lp = ltf.paragraphs[0]
        lp.text = lead_para[:380]
        lp.font.name = theme.body_font
        lp.font.size = Pt(12.5)
        lp.font.color.rgb = _rgb(theme.text_hex)
        top_y += lead_h + 0.08

    if kpis:
        k_count = min(len(kpis), 4)
        kw = (11.9 - 0.25 * (k_count - 1)) / k_count
        for ki, kpi in enumerate(kpis[:k_count]):
            kx = 0.7 + ki * (kw + 0.25)
            kc = _add_card(slide, kx, top_y, kw, 0.98, theme.surface_hex, "#CBD5E1")
            ktf = kc.text_frame
            ktf.word_wrap = True
            kp1 = ktf.paragraphs[0]
            kp1.text = str(kpi.get("value", "--"))
            kp1.font.name = theme.title_font
            kp1.font.size = Pt(20)
            kp1.font.bold = True
            kp1.font.color.rgb = _rgb(theme.primary_hex)
            kp2 = ktf.add_paragraph()
            kp2.text = str(kpi.get("label", ""))
            kp2.font.name = theme.body_font
            kp2.font.size = Pt(10.5)
            kp2.font.color.rgb = _rgb(theme.muted_hex)
        top_y += 1.12

    # 1. Native Editable Table (+ insight bullets so table slides always have explanatory text)
    if table_data and len(table_data) > 0:
        rows_n, cols_n = len(table_data), len(table_data[0])
        if bullets and cols_n <= 4:
            _render_bullets_box(slide, bullets[:4], theme, 0.7, top_y + 0.1, 4.1, 6.4 - top_y, font_size=13)
            tbl_left, tbl_top, tbl_w = 5.05, top_y, 7.55
            tbl_h = min(4.8, max(1.6, 0.55 * rows_n))
        elif bullets:
            _render_bullets_box(slide, bullets[:2], theme, 0.7, top_y, 11.9, 1.35, font_size=13)
            tbl_left, tbl_top, tbl_w = 0.7, top_y + 1.45, 11.9
            tbl_h = min(3.8, max(1.5, 0.5 * rows_n))
        else:
            tbl_left, tbl_top, tbl_w = 0.7, top_y, 11.9
            tbl_h = min(5.0, max(1.6, 0.55 * rows_n))
        tbl = slide.shapes.add_table(rows_n, cols_n, Inches(tbl_left), Inches(tbl_top), Inches(tbl_w), Inches(tbl_h)).table
        # Auto-size columns proportionally to max text length so columns stay cleanly arranged
        col_weights = [
            max([len(str(table_data[r][c])) for r in range(rows_n)] + [6])
            for c in range(cols_n)
        ]
        total_w = sum(col_weights) or 1
        for c_i, w_score in enumerate(col_weights):
            tbl.columns[c_i].width = Inches(max(0.85, tbl_w * (w_score / total_w)))
        for r_i, row in enumerate(table_data):
            for c_i, val in enumerate(row):
                cell = tbl.cell(r_i, c_i)
                cell.fill.solid()
                if r_i == 0:
                    cell.fill.fore_color.rgb = _rgb("#F2F2F2")
                else:
                    cell.fill.fore_color.rgb = _rgb("#FFFFFF")
                cp = cell.text_frame.paragraphs[0]
                s_val = str(val)
                cp.text = s_val
                cp.font.name = "Calibri"
                cp.font.size = Pt(12 if r_i > 0 else 13)
                cp.font.bold = (r_i == 0)
                cp.font.color.rgb = _rgb("#000000")
                is_num = r_i > 0 and any(ch.isdigit() for ch in s_val) and len(s_val) < 22
                _style_table_cell_xml(cell, is_header=(r_i == 0), is_last_row=(r_i == rows_n - 1), right_align=is_num)
        return

    # 2. Native Editable Chart (bar/column/line/area/pie/doughnut/scatter/radar/funnel/waterfall) + Bullets
    if chart_data:
        if variant == "chart_left":
            _add_native_chart(slide, chart_data, theme, 0.7, top_y, 6.2, 6.6 - top_y)
            if bullets:
                _render_bullets_box(slide, bullets, theme, 7.2, top_y + 0.15, 5.4, 6.4 - top_y, font_size=15)
        else:
            if bullets:
                _render_bullets_box(slide, bullets, theme, 0.7, top_y + 0.15, 5.4, 6.4 - top_y, font_size=15)
            _add_native_chart(slide, chart_data, theme, 6.4 if bullets else 0.7, top_y, 6.2 if bullets else 11.9, 6.6 - top_y)
        return

    # 2b. Funnel / Pyramid visual from diagram_steps or bullets
    vtype = str(spec.get("visual_type") or "").lower()
    dsteps = spec.get("diagram_steps") or []
    if vtype == "pyramid_funnel" or family == "pyramid_funnel":
        step_labels = [
            f"{d.get('step', '')} — {d.get('detail', '')}".strip(" —")
            for d in dsteps if isinstance(d, dict) and (d.get("step") or d.get("detail"))
        ] or bullets[:5]
        if step_labels:
            if bullets and dsteps:
                _render_bullets_box(slide, bullets[:4], theme, 0.7, top_y + 0.15, 5.1, 6.4 - top_y, font_size=14)
                _render_funnel_chart(slide, step_labels, [], "", 6.1, top_y + 0.1, 6.5, 6.4 - top_y)
            else:
                _render_funnel_chart(slide, step_labels, [], "", 2.0, top_y + 0.1, 9.3, 6.4 - top_y)
            return

    # 2c. Bespoke AI-generated Editorial Visual Split (when slide has an image_path)
    img_path = spec.get("image_path")
    if img_path and Path(str(img_path)).exists():
        img_h = min(4.35, max(2.8, 6.5 - top_y))
        if bullets:
            _render_bullets_box(slide, bullets, theme, 0.7, top_y + 0.1, 6.3, 6.5 - top_y, font_size=14)
            try:
                slide.shapes.add_picture(str(img_path), Inches(7.35), Inches(top_y + 0.1), width=Inches(5.25), height=Inches(img_h))
            except Exception:
                pass
        else:
            try:
                slide.shapes.add_picture(str(img_path), Inches(1.5), Inches(top_y + 0.1), width=Inches(10.3), height=Inches(img_h))
            except Exception:
                pass
        return

    # 3. Clean 2-Column Split (separated by a thin vertical divider, NO chunky boxes)
    if (family == "before_after" or variant in ("split_left", "split_right") or vtype == "two_column_cards") and len(bullets) >= 2:
        mid = len(bullets) // 2
        _render_bullets_box(slide, bullets[:mid], theme, 0.7, top_y + 0.1, 5.6, 6.5 - top_y, font_size=15)
        vdiv = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(6.62), Inches(top_y + 0.1), Inches(0.015), Inches(4.8))
        vdiv.fill.solid()
        vdiv.fill.fore_color.rgb = _rgb("#CBD5E1")
        vdiv.line.fill.background()
        _render_bullets_box(slide, bullets[mid:], theme, 6.95, top_y + 0.1, 5.65, 6.5 - top_y, font_size=15)
        return

    # 4. Clean Step/Timeline Track (subtle hairline border, no loud alternating colors)
    if (vtype in ("diagram_flow", "timeline_roadmap") or family in ("process_diagram", "roadmap_timeline", "gantt_schedule")) and (dsteps or bullets):
        step_items = [
            f"{d.get('step', '')}: {d.get('detail', '')}".strip(": ")
            for d in dsteps if isinstance(d, dict) and (d.get("step") or d.get("detail"))
        ][:5] or bullets[:5]
        n = len(step_items)
        w = (11.9 - 0.2 * (n - 1)) / n if n else 0.0
        track_h = 2.6 if (dsteps and bullets) else 3.4
        for i, txt in enumerate(step_items):
            x = 0.7 + i * (w + 0.2)
            card = _add_card(slide, x, top_y + 0.15, w, track_h, "#F8FAFC", "#CBD5E1")
            tf = card.text_frame
            tf.word_wrap = True
            p0 = tf.paragraphs[0]
            p0.text = f"0{i+1}"
            p0.font.name = theme.title_font
            p0.font.size = Pt(14)
            p0.font.bold = True
            p0.font.color.rgb = _rgb(theme.primary_hex)
            p1 = tf.add_paragraph()
            p1.text = txt
            p1.font.name = theme.body_font
            p1.font.size = Pt(12)
            p1.font.color.rgb = _rgb(theme.text_hex)
            p1.space_before = Pt(6)
        if dsteps and bullets:
            _render_bullets_box(slide, bullets[:3], theme, 0.7, top_y + track_h + 0.35, 11.9, max(1.4, 6.6 - (top_y + track_h + 0.35)), font_size=13)
        return

    # 5. Default Clean Human-Made Content Slide: borderless bullets directly on white canvas
    if bullets:
        _render_bullets_box(slide, bullets, theme, 0.7, top_y + 0.1, 11.9, 6.5 - top_y, font_size=16)
    elif spec.get("subtitle"):
        _render_bullets_box(slide, [str(spec["subtitle"])], theme, 0.7, top_y + 0.1, 11.9, 6.5 - top_y, font_size=16)


def render_themed_pptx(
    deck_spec: Dict[str, Any],
    filename: Optional[str] = None,
) -> Dict[str, Any]:
    """Render a full themed, layout-diverse, editable PPTX from a deck specification."""
    settings.OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
    raw_tid = str(deck_spec.get("theme_id") or "mckinsey_navy")
    theme_id = raw_tid[3:] if raw_tid.startswith("ds_") and raw_tid[3:] in THEME_BY_ID else raw_tid
    base_theme = THEME_BY_ID.get(theme_id, THEME_BY_ID.get("mckinsey_navy", THEMES[0]))
    ds_ovr = deck_spec.get("design") or {}
    is_dark = bool(ds_ovr.get("bg_hex", "").upper() not in ("", "#FFFFFF", "#FAFAFA", "#F8FAFC", "#FAF8F4") and base_theme.is_dark)

    # Apply optional user typography/color overrides without mutating global theme
    overrides = deck_spec.get("theme_overrides") or {}
    theme = ThemeSpec(
        id=base_theme.id,
        name=base_theme.name,
        category=base_theme.category,
        visual_system=base_theme.visual_system,
        bg_hex=overrides.get("bg_hex", base_theme.bg_hex),
        surface_hex=overrides.get("surface_hex", base_theme.surface_hex),
        primary_hex=overrides.get("primary_hex", base_theme.primary_hex),
        accent_hex=overrides.get("accent_hex", base_theme.accent_hex),
        text_hex=overrides.get("text_hex", base_theme.text_hex),
        muted_hex=overrides.get("muted_hex", base_theme.muted_hex),
        title_font=overrides.get("title_font", base_theme.title_font),
        body_font=overrides.get("body_font", base_theme.body_font),
        cover_style=base_theme.cover_style,
        header_style=base_theme.header_style,
        is_dark=is_dark,
        formality=base_theme.formality,
        chart_palette=base_theme.chart_palette,
    )

    slides = assign_slide_layouts(deck_spec.get("slides", []), content_density=deck_spec.get("density", "medium"))
    # Keep slides 100% clean & human-made: no theme-name or AI attribution footers.
    attr_footer = ""

    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]

    cover = prs.slides.add_slide(blank)
    _render_cover(
        cover,
        title=deck_spec.get("title", "Presentation"),
        subtitle=deck_spec.get("subtitle", "V Business Intelligence"),
        theme=theme,
        logo_path=deck_spec.get("logo_path"),
        cover_image_path=deck_spec.get("cover_image_path"),
    )

    for idx, s in enumerate(slides, start=2):
        sl = prs.slides.add_slide(blank)
        _render_content_slide(sl, s, theme, idx, attribution=attr_footer if idx == len(slides) + 1 else "")

    safe = (filename or f"deck_{uuid.uuid4().hex[:6]}").rstrip(".pptx")
    out_path = settings.OUTPUTS_DIR / f"{safe}.pptx"
    prs.save(str(out_path))

    quality = audit_presentation(str(out_path), deck_spec={"theme_id": theme.id, "slides": slides})
    size_bytes = out_path.stat().st_size if out_path.exists() else 0
    db.register_generated_file(
        file_id=str(uuid.uuid4()),
        title=deck_spec.get("title", safe),
        file_type="pptx",
        module="presentation_universe",
        filepath=str(out_path),
        size_bytes=size_bytes,
        validated=size_bytes > 0,
    )
    return {
        "filepath": str(out_path),
        "theme_id": theme.id,
        "theme_name": theme.name,
        "slide_count": len(prs.slides),
        "size_bytes": size_bytes,
        "quality": quality,
        "layouts_used": [s.get("layout_id") for s in slides],
    }


def render_handout_pdf(pptx_path: Path, deck_spec: Dict[str, Any]) -> Path:
    """Create a 2-slides-per-page PDF handout with speaker notes."""
    pdf_res = export_to_pdf(pptx_path)
    slides_pdf = fitz.open(pdf_res["filepath"])
    handout = fitz.open()
    slides_meta = deck_spec.get("slides", [])

    for i in range(0, len(slides_pdf), 2):
        page = handout.new_page(width=595, height=842)
        for slot in range(2):
            idx = i + slot
            if idx >= len(slides_pdf):
                break
            y_top = 36 + slot * 395
            rect = fitz.Rect(36, y_top, 370, y_top + 190)
            page.show_pdf_page(rect, slides_pdf, idx)
            notes = ""
            if idx == 0:
                notes = f"Cover: {deck_spec.get('title', '')}"
            elif idx - 1 < len(slides_meta):
                s = slides_meta[idx - 1]
                notes = s.get("notes") or "\n".join(str(b) for b in s.get("bullets", [])[:4])
            page.insert_textbox(
                fitz.Rect(382, y_top, 560, y_top + 200),
                f"Slide {idx + 1} Notes:\n{notes[:450]}",
                fontsize=9,
                color=(0.15, 0.15, 0.2),
                fontname="helv",
            )

    handout_path = pptx_path.with_name(f"{pptx_path.stem}_handout.pdf")
    handout.save(str(handout_path))
    handout.close()
    slides_pdf.close()
    return handout_path


def render_slide_previews(pdf_path: Path, deck_id: str) -> List[str]:
    """Render each page of the exported PDF to a preview PNG."""
    PREVIEWS_DIR.mkdir(parents=True, exist_ok=True)
    doc = fitz.open(str(pdf_path))
    paths: List[str] = []
    for idx, page in enumerate(doc, start=1):
        pix = page.get_pixmap(dpi=110)
        out_img = PREVIEWS_DIR / f"{deck_id}_slide_{idx}.png"
        pix.save(str(out_img))
        paths.append(str(out_img))
    doc.close()
    return paths


def export_full_presentation_bundle(
    deck_spec: Dict[str, Any],
    filename: Optional[str] = None,
    finance_inputs: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Export PPTX, PDF slides, PDF handouts, slide preview PNGs, DOCX report, and XLSX workbook."""
    deck_id = deck_spec.get("deck_id") or uuid.uuid4().hex[:8]
    pptx_res = render_themed_pptx(deck_spec, filename=filename or f"universe_{deck_id}")
    pptx_path = Path(pptx_res["filepath"])
    pdf_res = export_to_pdf(pptx_path)
    handout_path = render_handout_pdf(pptx_path, deck_spec)
    previews = render_slide_previews(Path(pdf_res["filepath"]), deck_id=deck_id)

    sections = [
        {"heading": s.get("title", "Slide"), "bullets": [str(b) for b in s.get("bullets", [])], "body": s.get("notes", "")}
        for s in deck_spec.get("slides", [])
    ]
    docx_res = create_docx(title=deck_spec.get("title", "Supporting Report"), sections=sections, filename=f"{pptx_path.stem}_report")

    fin_inp = FinancialInputs(**{k: v for k, v in (finance_inputs or {}).items() if k in FinancialInputs.__dataclass_fields__})
    fin_model = compute_financial_model(fin_inp)
    xlsx_path = export_financial_workbook(fin_model, filename=f"{pptx_path.stem}_financials")

    return {
        "deck_id": deck_id,
        "pptx": pptx_res,
        "pdf": pdf_res,
        "handout_pdf": str(handout_path),
        "previews": previews,
        "docx": docx_res,
        "xlsx": str(xlsx_path),
    }


# --- Deck Versioning ---
def save_deck_version(deck_id: str, deck_spec: Dict[str, Any], note: str = "Saved version") -> Dict[str, Any]:
    VERSIONS_DIR.mkdir(parents=True, exist_ok=True)
    vfile = VERSIONS_DIR / f"{deck_id}.json"
    history: List[Dict[str, Any]] = json.loads(vfile.read_text(encoding="utf-8")) if vfile.exists() else []
    version_num = len(history) + 1
    entry = {
        "version": version_num,
        "note": note,
        "saved_at": datetime.now(timezone.utc).isoformat(),
        "spec": deck_spec,
    }
    history.append(entry)
    vfile.write_text(json.dumps(history, indent=2), encoding="utf-8")
    return {"deck_id": deck_id, "version": version_num, "total_versions": len(history)}


def list_deck_versions(deck_id: str) -> List[Dict[str, Any]]:
    vfile = VERSIONS_DIR / f"{deck_id}.json"
    if not vfile.exists():
        return []
    return json.loads(vfile.read_text(encoding="utf-8"))
