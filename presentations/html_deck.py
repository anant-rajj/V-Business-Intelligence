"""Single-file HTML slide deck renderer — human-designed, editorial minimal.

Adapted design principles from open-source deck skills (guizang-ppt-skill,
high-quality-slides): semantic color tokens, one accent, serif display type,
hairline rules, viewport-locked 16:9 canvas, keyboard navigation.
No external assets, fonts, or build step — one self-contained .html file.
"""
from __future__ import annotations

import html
import json
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from core.config import settings
from core.database import db
from presentations.template_universe import THEME_BY_ID, THEMES


# Curated editorial palettes (paper / ink / single accent / muted / line).
# Values verified for WCAG-grade contrast, inspired by magazine-style deck systems.
_PALETTES: Dict[str, Dict[str, str]] = {
    "ink_classic": {
        "paper": "#F1EFEA", "ink": "#0A0A0B", "accent": "#111111",
        "muted": "#6B6862", "line": "#D8D4CC", "surface": "#FFFFFF",
        "accent_on": "#F1EFEA",
    },
    "indigo_porcelain": {
        "paper": "#F1F3F5", "ink": "#0A1F3D", "accent": "#315D93",
        "muted": "#5A6B80", "line": "#D5DCE4", "surface": "#FFFFFF",
        "accent_on": "#F1F3F5",
    },
    "forest_ink": {
        "paper": "#F5F1E8", "ink": "#1A2E1F", "accent": "#2E6B4F",
        "muted": "#6B7A6E", "line": "#DDD6C4", "surface": "#FFFFFF",
        "accent_on": "#F5F1E8",
    },
    "kraft_paper": {
        "paper": "#F3EBDD", "ink": "#3A2E23", "accent": "#8A5A2B",
        "muted": "#7D6F5E", "line": "#E0D5C0", "surface": "#FBF7EE",
        "accent_on": "#F3EBDD",
    },
}

# Map VBI universe theme ids -> editorial palette. Light themes get the closest
# paper/ink system; dark themes get an ink-dark variant of indigo.
_THEME_TO_PALETTE = {
    "paper_ink": "ink_classic",
    "swiss_alabaster": "ink_classic",
    "mckinsey_navy": "indigo_porcelain",
    "ivory_bain": "kraft_paper",
    "burgundy_board": "kraft_paper",
    "warm_terracotta": "kraft_paper",
    "obsidian_emerald": "indigo_porcelain",
    "slate_monolith": "indigo_porcelain",
    "graphite_platinum": "indigo_porcelain",
    "nordic_ice": "indigo_porcelain",
}
_DARK_PALETTES = {
    "ink_dark": {
        "paper": "#111214", "ink": "#F1EFEA", "accent": "#C8BFA8",
        "muted": "#9A948A", "line": "#2A2B2E", "surface": "#18191C",
        "accent_on": "#111214",
    }
}

_DISPLAY_FONT = "Georgia, 'Times New Roman', serif"
_BODY_FONT = "-apple-system, 'Helvetica Neue', 'Segoe UI', Arial, sans-serif"
_MONO_FONT = "'SF Mono', Menlo, Consolas, monospace"


def _palette_for(theme_id: str, is_dark: bool) -> Dict[str, str]:
    if is_dark:
        return _DARK_PALETTES["ink_dark"]
    return _PALETTES.get(_THEME_TO_PALETTE.get(theme_id, "ink_classic"), _PALETTES["ink_classic"])


def _esc(s: Any) -> str:
    return html.escape(str(s), quote=True)


def _nice_num(v: float) -> str:
    if abs(v) >= 1e6:
        return f"{v/1e6:g}M"
    if abs(v) >= 1e3:
        return f"{v/1e3:g}k"
    return f"{v:g}"


def _arc_path(cx: float, cy: float, r: float, a0: float, a1: float) -> str:
    import math
    x0, y0 = cx + r * math.cos(a0), cy + r * math.sin(a0)
    x1, y1 = cx + r * math.cos(a1), cy + r * math.sin(a1)
    large = 1 if (a1 - a0) > math.pi else 0
    return f"M {cx} {cy} L {x0:.1f} {y0:.1f} A {r:.1f} {r:.1f} 0 {large} 1 {x1:.1f} {y1:.1f} Z"


def _chart_svg(chart: Dict[str, Any], pal: Dict[str, str]) -> str:
    """Inline-SVG charts — flat color, no gradients. Supports column, bar,
    line, area, pie, doughnut, scatter, radar."""
    import math
    labels = [str(x) for x in chart.get("labels", chart.get("categories", []))]
    ctype = str(chart.get("chart_type") or "column").lower()
    series = chart.get("series") or []
    if not series and chart.get("values"):
        series = [{"name": chart.get("unit", ""), "values": chart["values"]}]
    if not labels or not series:
        return ""
    w, h, pad_l, pad_b, pad_t = 760, 320, 48, 34, 20
    pal_colors = [pal["accent"], pal["ink"], pal["muted"], "#78716C", "#A8A29E"]
    out = [f'<svg viewBox="0 0 {w} {h}" width="100%" role="img" style="max-height:340px">']

    def vals_of(s):
        try:
            return [float(v) for v in s.get("values", [])]
        except (TypeError, ValueError):
            return []

    if ctype in ("pie", "doughnut", "pie_exploded"):
        vals = vals_of(series[0])[: len(labels)]
        total = sum(vals) or 1
        cx, cy, r, r2 = w / 2, h / 2 + 6, min(w, h) / 2 - 46, min(w, h) / 2 - 46
        if ctype == "doughnut":
            r2 = r * 0.58
        a = -math.pi / 2
        for i, v in enumerate(vals):
            sweep = (v / total) * 2 * math.pi
            col = pal_colors[i % len(pal_colors)]
            if ctype == "doughnut":
                x0o, y0o = cx + r * math.cos(a), cy + r * math.sin(a)
                x1o, y1o = cx + r * math.cos(a + sweep), cy + r * math.sin(a + sweep)
                x0i, y0i = cx + r2 * math.cos(a + sweep), cy + r2 * math.sin(a + sweep)
                x1i, y1i = cx + r2 * math.cos(a), cy + r2 * math.sin(a)
                large = 1 if sweep > math.pi else 0
                d = (f"M {x0o:.1f} {y0o:.1f} A {r} {r} 0 {large} 1 {x1o:.1f} {y1o:.1f} "
                     f"L {x0i:.1f} {y0i:.1f} A {r2} {r2} 0 {large} 0 {x1i:.1f} {y1i:.1f} Z")
                out.append(f'<path d="{d}" fill="{col}"/>')
            else:
                out.append(f'<path d="{_arc_path(cx, cy, r, a, a + sweep)}" fill="{col}"/>')
            if sweep > 0.12:
                mid = a + sweep / 2
                lx, ly = cx + (r + 14 if ctype != "doughnut" else (r + r2) / 2 + 14) * math.cos(mid), cy + (r + 14 if ctype != "doughnut" else (r + r2) / 2 + 14) * math.sin(mid)
                out.append(f'<text x="{lx:.0f}" y="{ly:.0f}" text-anchor="middle" font-size="12" fill="{pal["ink"]}" font-family="{_BODY_FONT}">{_nice_num(v)} {_esc(labels[i])}</text>')
            a += sweep
        # legend column on right
        ly = pad_t + 8
        for i, v in enumerate(vals):
            out.append(f'<rect x="{w-150}" y="{ly}" width="10" height="10" fill="{pal_colors[i % len(pal_colors)]}"/>')
            out.append(f'<text x="{w-134}" y="{ly+9}" font-size="12" fill="{pal["ink"]}" font-family="{_BODY_FONT}">{_esc(labels[i])} · {_nice_num(v)}</text>')
            ly += 20
        out.append("</svg>")
        return "".join(out)

    if ctype in ("scatter", "scatter_lines", "bubble"):
        allv = [v for s in series for v in vals_of(s)]
        if not allv:
            return ""
        vmax = max(max(allv), 0.001)
        vmin = min(min(allv), 0.0)
        span = (vmax - vmin) or 1
        n = max(len(vals_of(s)) for s in series)
        pts = []
        for si, s in enumerate(series):
            vs = vals_of(s)
            for i, v in enumerate(vs):
                x = pad_l + (i / max(n - 1, 1)) * (w - pad_l - 20)
                y = h - pad_b - ((v - vmin) / span) * (h - pad_t - pad_b)
                pts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4.5" fill="{pal_colors[si % len(pal_colors)]}"><title>{_esc(labels[i] if i < len(labels) else "")}: {_nice_num(v)}</title></circle>')
        zero = h - pad_b - ((0 - vmin) / span) * (h - pad_t - pad_b) if vmin < 0 else h - pad_b
        out.append(f'<line x1="{pad_l}" y1="{zero:.1f}" x2="{w-10}" y2="{zero:.1f}" stroke="{pal["line"]}"/>')
        out.extend(pts)
        out.append("</svg>")
        return "".join(out)

    if ctype == "radar":
        series = [s for s in series if vals_of(s)]
        if not series:
            return ""
        n = max(len(vals_of(s)) for s in series)
        cx, cy, r = w / 2, h / 2 + 4, min(w, h) / 2 - 56
        angles = [2 * math.pi * i / n - math.pi / 2 for i in range(n)]
        rings = []
        for ring in (0.33, 0.66, 1.0):
            pts_r = " ".join(f"{cx + r * ring * math.cos(a):.1f},{cy + r * ring * math.sin(a):.1f}" for a in angles)
            rings.append(f'<polygon points="{pts_r}" fill="none" stroke="{pal["line"]}" stroke-width="1"/>')
        out.extend(rings)
        for i, a in enumerate(angles):
            out.append(f'<line x1="{cx}" y1="{cy}" x2="{cx + r * math.cos(a):.1f}" y2="{cy + r * math.sin(a):.1f}" stroke="{pal["line"]}"/>')
            lx, ly = cx + (r + 22) * math.cos(a), cy + (r + 22) * math.sin(a)
            out.append(f'<text x="{lx:.0f}" y="{ly:.0f}" text-anchor="middle" dominant-baseline="middle" font-size="12" fill="{pal["ink"]}" font-family="{_BODY_FONT}">{_esc(labels[i] if i < len(labels) else i+1)}</text>')
        for si, s in enumerate(series):
            vs = vals_of(s)
            vmax = max(max(vs), 0.001)
            pts_r = " ".join(
                f"{cx + r * (v / vmax) * math.cos(a):.1f},{cy + r * (v / vmax) * math.sin(a):.1f}"
                for i, (v, a) in enumerate(zip(vs, angles))
            )
            col = pal_colors[si % len(pal_colors)]
            out.append(f'<polygon points="{pts_r}" fill="{col}" fill-opacity="0.15" stroke="{col}" stroke-width="2"/>')
            for v, a in zip(vs, angles):
                px, py = cx + r * (v / vmax) * math.cos(a), cy + r * (v / vmax) * math.sin(a)
                out.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="3.5" fill="{col}"><title>{_nice_num(v)}</title></circle>')
        out.append("</svg>")
        return "".join(out)

    # cartesian charts: column, bar (horizontal), line, area
    all_vals = [v for s in series for v in vals_of(s)]
    if not all_vals:
        return ""
    vmax = max(max(all_vals), 0.001)
    vmin = min(min(all_vals), 0.0)
    span = (vmax - vmin) or 1
    n = len(labels)
    is_line = ctype in ("line", "line_markers", "area", "area_stacked")
    zero = h - pad_b - ((0 - vmin) / span) * (h - pad_t - pad_b) if vmin < 0 else h - pad_b
    out.append(f'<line x1="{pad_l}" y1="{zero:.1f}" x2="{w-10}" y2="{zero:.1f}" stroke="{pal["line"]}"/>')
    cw = (w - pad_l - 20) / max(n, 1)
    for si, s in enumerate(series):
        vs = vals_of(s)
        if not vs:
            continue
        col = pal_colors[si % len(pal_colors)]
        pts = []
        for i, v in enumerate(vs[:n]):
            x = pad_l + i * cw + cw / 2
            y = h - pad_b - ((v - vmin) / span) * (h - pad_t - pad_b)
            pts.append((x, y, v))
        if is_line:
            pstr = " ".join(f"{x:.1f},{y:.1f}" for x, y, _ in pts)
            if ctype in ("area", "area_stacked"):
                base = h - pad_b if vmin >= 0 else zero
                out.append(f'<polygon points="{pad_l + cw/2:.1f},{base:.1f} {pstr} {pad_l + (len(pts)-0.5)*cw:.1f},{base:.1f}" fill="{col}" fill-opacity="0.18"/>')
            out.append(f'<polyline points="{pstr}" fill="none" stroke="{col}" stroke-width="2.5"/>')
            for x, y, v in pts:
                out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.5" fill="{col}"><title>{_nice_num(v)}</title></circle>')
                if len(series) <= 2:
                    out.append(f'<text x="{x:.1f}" y="{y-10:.1f}" text-anchor="middle" font-size="11" fill="{pal["ink"]}" font-family="{_BODY_FONT}">{_nice_num(v)}</text>')
        else:
            bw = cw * 0.62 / max(len(series), 1)
            for j, (x, y, v) in enumerate(pts):
                bx = x - (bw * len(series)) / 2 + si * bw
                bh = abs(y - (h - pad_b))
                top = min(y, h - pad_b)
                out.append(f'<rect x="{bx:.1f}" y="{top:.1f}" width="{bw*0.86:.1f}" height="{max(bh,1):.1f}" fill="{col}"/>')
                if len(series) <= 2:
                    out.append(f'<text x="{bx + bw*0.43:.1f}" y="{top-6:.1f}" text-anchor="middle" font-size="11" fill="{pal["ink"]}" font-family="{_BODY_FONT}">{_nice_num(v)}</text>')
    for i, lb in enumerate(labels[:n]):
        out.append(f'<text x="{pad_l + i*cw + cw/2:.1f}" y="{h - pad_b + 18:.1f}" text-anchor="middle" font-size="12" fill="{pal["muted"]}" font-family="{_BODY_FONT}">{_esc(lb)}</text>')
    out.append("</svg>")
    return "".join(out)


def _slide_html(idx: int, total: int, spec: Dict[str, Any], theme: Dict[str, Any],
                pal: Dict[str, str], attribution: str) -> str:
    role = spec.get("role", "")
    title = _esc(spec.get("title", ""))
    bullets = [str(b) for b in spec.get("bullets", [])]
    notes = _esc(spec.get("notes", ""))

    if role == "section_divider":
        body = (
            f'<div class="slide section" data-notes="{notes}">'
            f'<div class="section-mark"></div>'
            f'<h1 class="section-title">{title}</h1>'
            f'<div class="section-rule"></div></div>'
        )
        return body

    parts = [
        f'<div class="slide content" data-notes="{notes}">',
        f'<header class="s-head"><h2 class="s-title">{title}</h2>'
        f'<div class="s-rule"></div></header>',
    ]

    kpis = spec.get("kpis") or []
    if kpis:
        cells = "".join(
            f'<div class="kpi"><div class="kpi-num" style="color:{pal["accent"]}">{_esc(k.get("value", k) if isinstance(k, dict) else k)}</div>'
            f'<div class="kpi-label">{_esc(k.get("label", "") if isinstance(k, dict) else "")}</div></div>'
            for k in kpis[:4]
        )
        parts.append(f'<div class="kpi-strip">{cells}</div>')

    chart = spec.get("chart")
    table = spec.get("table")
    if chart:
        cap = f'<div class="chart-cap">{_esc(chart.get("title", ""))}</div>' if chart.get("title") else ""
        parts.append(f'<div class="chart-wrap">{cap}{_chart_svg(chart, pal)}</div>')
    elif table:
        rows = table if isinstance(table, list) else []
        if rows:
            head = "".join(f"<th>{_esc(c)}</th>" for c in rows[0])
            body_rows = "".join(
                "<tr>" + "".join(f"<td>{_esc(c)}</td>" for c in r) + "</tr>"
                for r in rows[1:]
            )
            parts.append(
                f'<table class="data-table"><thead><tr>{head}</tr></thead>'
                f'<tbody>{body_rows}</tbody></table>'
            )

    if bullets:
        items = "".join(f"<li>{_esc(b)}</li>" for b in bullets[:6])
        parts.append(f'<ul class="s-bullets">{items}</ul>')

    sub = spec.get("subtitle")
    if sub:
        parts.append(f'<p class="s-sub">{_esc(sub)}</p>')

    parts.append(
        f'<footer class="s-foot"><span>{_esc(attribution[:90])}</span>'
        f'<span class="s-num">{idx:02d} / {total:02d}</span></footer>'
    )
    parts.append("</div>")
    return "".join(parts)


def render_html_deck(deck_spec: Dict[str, Any], filename: Optional[str] = None,
                    palette_id: Optional[str] = None) -> Dict[str, Any]:
    """Render deck_spec to a self-contained HTML slide deck."""
    settings.OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
    theme_id = deck_spec.get("theme_id", "paper_ink")
    theme = THEME_BY_ID.get(theme_id)
    is_dark = bool(theme and theme.is_dark)
    pal = _PALETTES.get(palette_id) if palette_id in _PALETTES else None
    if pal is None:
        pal = _palette_for(theme_id, is_dark)

    title = str(deck_spec.get("title", "Presentation"))
    subtitle = str(deck_spec.get("subtitle", ""))
    slides_in = deck_spec.get("slides", [])
    total = len(slides_in) + 1  # + cover

    cover_notes = _esc(deck_spec.get("notes", ""))
    slides_html = [
        f'<div class="slide cover" data-notes="{cover_notes}">'
        f'<div class="cover-kicker">{_esc(subtitle or theme.name if theme else "VBI")}</div>'
        f'<h1 class="cover-title">{_esc(title)}</h1>'
        f'<div class="cover-rule"></div>'
        f'<div class="cover-meta">{_esc(deck_spec.get("audience", ""))} · '
        f'{_esc(deck_spec.get("category", ""))}</div></div>'
    ]
    for i, s in enumerate(slides_in, start=2):
        slides_html.append(_slide_html(i, total, s, theme, pal, ""))

    css = f"""
:root {{
  --paper:{pal['paper']}; --ink:{pal['ink']}; --accent:{pal['accent']};
  --muted:{pal['muted']}; --line:{pal['line']}; --surface:{pal['surface']};
  --accent-on:{pal['accent_on']};
  --display:{_DISPLAY_FONT}; --body:{_BODY_FONT};
}}
* {{ margin:0; padding:0; box-sizing:border-box; }}
html,body {{ height:100%; background:#111; overflow:hidden;
  font-family:var(--body); color:var(--ink); }}
#stage {{ position:fixed; inset:0; display:flex; align-items:center;
  justify-content:center; }}
#canvas {{ width:1600px; height:900px; position:relative;
  transform-origin:center center; background:var(--paper);
  box-shadow:0 20px 80px rgba(0,0,0,.45); }}
.slide {{ position:absolute; inset:0; padding:72px 88px;
  display:flex; flex-direction:column; opacity:0; pointer-events:none;
  transition:opacity .18s ease; }}
.slide.active {{ opacity:1; pointer-events:auto; }}
/* cover */
.cover {{ justify-content:center; }}
.cover-kicker {{ font-size:20px; letter-spacing:.18em; text-transform:uppercase;
  color:var(--muted); margin-bottom:28px; }}
.cover-title {{ font-family:var(--display); font-weight:400;
  font-size:88px; line-height:1.08; letter-spacing:-.01em; max-width:1200px; }}
.cover-rule {{ width:120px; height:3px; background:var(--accent);
  margin:44px 0 28px; }}
.cover-meta {{ font-size:18px; color:var(--muted); letter-spacing:.06em; }}
/* section divider */
.section {{ justify-content:center; }}
.section-mark {{ width:64px; height:64px; background:var(--accent);
  margin-bottom:36px; }}
.section-title {{ font-family:var(--display); font-weight:400;
  font-size:64px; line-height:1.1; max-width:1100px; }}
.section-rule {{ width:100%; height:1px; background:var(--line); margin-top:40px; }}
/* content */
.s-head {{ margin-bottom:34px; }}
.s-title {{ font-family:var(--display); font-weight:400; font-size:40px;
  line-height:1.15; max-width:1150px; }}
.s-rule {{ width:56px; height:2px; background:var(--accent); margin-top:18px; }}
.s-bullets {{ list-style:none; margin-top:8px; }}
.s-bullets li {{ font-size:25px; line-height:1.5; padding:13px 0 13px 30px;
  position:relative; border-bottom:1px solid var(--line); color:var(--ink); }}
.s-bullets li::before {{ content:""; position:absolute; left:0; top:26px;
  width:14px; height:2px; background:var(--accent); }}
.s-sub {{ margin-top:26px; font-size:20px; color:var(--muted);
  font-style:italic; font-family:var(--display); }}
.kpi-strip {{ display:flex; gap:28px; margin:26px 0; }}
.kpi {{ flex:1; border-top:2px solid var(--ink); padding-top:14px; }}
.kpi-num {{ font-family:var(--display); font-size:52px; line-height:1; }}
.kpi-label {{ font-size:16px; color:var(--muted); margin-top:8px;
  letter-spacing:.04em; text-transform:uppercase; }}
.chart-wrap {{ margin-top:10px; }}
.chart-cap {{ font-size:15px; color:var(--muted); letter-spacing:.08em;
  text-transform:uppercase; margin-bottom:8px; }}
.data-table {{ border-collapse:collapse; width:100%; margin-top:14px;
  font-size:20px; }}
.data-table th {{ text-align:left; font-size:15px; letter-spacing:.08em;
  text-transform:uppercase; color:var(--muted); padding:10px 16px;
  border-bottom:2px solid var(--ink); }}
.data-table td {{ padding:11px 16px; border-bottom:1px solid var(--line); }}
.data-table tr:first-child td {{ font-weight:600; }}
.s-foot {{ margin-top:auto; display:flex; justify-content:space-between;
  font-size:14px; color:var(--muted); letter-spacing:.05em; }}
#hud {{ position:fixed; bottom:14px; left:50%; transform:translateX(-50%);
  font-family:var(--body); font-size:12px; color:#666; letter-spacing:.08em;
  opacity:.7; }}
@media print {{
  html,body {{ background:#fff; overflow:visible; }}
  #stage {{ position:static; display:block; }}
  #canvas {{ transform:none !important; width:1600px; height:auto; }}
  .slide {{ position:relative; opacity:1 !important; pointer-events:auto;
    page-break-after:always; min-height:900px; }}
  #hud {{ display:none; }}
}}
"""

    js = """
const canvas=document.getElementById('canvas');
const slides=[...document.querySelectorAll('.slide')];
let cur=0;
function fit(){const s=Math.min(innerWidth/1600,innerHeight/900);
canvas.style.transform='scale('+s+')';}
function show(i){cur=Math.max(0,Math.min(slides.length-1,i));
slides.forEach((el,j)=>el.classList.toggle('active',j===cur));
const n=document.getElementById('num');if(n)n.textContent=(cur+1)+' / '+slides.length;
const nt=slides[cur].dataset.notes||'';const ne=document.getElementById('notes');
if(ne)ne.textContent=nt;}
addEventListener('resize',fit);addEventListener('keydown',e=>{
if(['ArrowRight','PageDown',' ','Enter'].includes(e.key)){e.preventDefault();show(cur+1);}
if(['ArrowLeft','PageUp','Backspace'].includes(e.key)){e.preventDefault();show(cur-1);}
if(e.key==='Home')show(0);if(e.key==='End')show(slides.length-1);});
let tx=0;addEventListener('touchstart',e=>tx=e.touches[0].clientX);
addEventListener('touchend',e=>{const d=e.changedTouches[0].clientX-tx;
if(Math.abs(d)>40)show(cur+(d<0?1:-1));});
fit();show(0);
"""

    doc = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{_esc(title)}</title><style>{css}</style></head>
<body><div id="stage"><div id="canvas">
{''.join(slides_html)}
</div></div>
<div id="hud"><span id="num"></span> &nbsp;·&nbsp; ← → navigate &nbsp;·&nbsp; F fullscreen &nbsp;·&nbsp; P print</div>
<div id="notes" style="display:none"></div>
<script>{js}
addEventListener('keydown',e=>{{if(e.key==='f'||e.key==='F'){{
document.documentElement.requestFullscreen&&document.documentElement.requestFullscreen();}}if(e.key==='p'||e.key==='P'){{window.print();}}}});
</script></body></html>"""

    safe = filename or f"deck_{uuid.uuid4().hex[:6]}"
    if safe.endswith(".html"):
        safe = safe[:-5]
    out_path = settings.OUTPUTS_DIR / f"{safe}.html"
    out_path.write_text(doc, encoding="utf-8")

    db.register_generated_file(
        file_id=str(uuid.uuid4()),
        title=title,
        file_type="html",
        module="html_deck",
        filepath=str(out_path),
        size_bytes=out_path.stat().st_size,
        validated=out_path.stat().st_size > 0,
    )
    return {
        "filepath": str(out_path),
        "slide_count": total,
        "size_bytes": out_path.stat().st_size,
        "palette": pal,
        "theme_id": theme_id,
        "engine": "html_deck_editorial",
    }
