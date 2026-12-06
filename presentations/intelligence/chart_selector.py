"""Chart selection auditor — decides whether a chart is justified, not just possible.

Implements the spec's selection matrix as deterministic post-generation rules
over the slides produced by ai_creator. It never invents data: it only keeps,
retypes, or demotes charts the content stage already produced.
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from .schemas import ChartSpec

_TIME_LABEL_RE = re.compile(r"(?i)\b(19|20)\d{2}\b|q[1-4]\b|fy\s?\d{2,4}|h[12]\b")

# slide_engine chart keys we are allowed to emit
_ALLOWED = {
    "column", "column_clustered", "column_stacked", "bar", "bar_clustered", "bar_stacked",
    "line", "line_markers", "area", "area_stacked", "pie", "pie_clean",
    "doughnut", "doughnut_kpi", "scatter", "scatter_lines", "radar",
    "funnel", "waterfall",
}

# visual_type → preferred chart family when the LLM left chart_type generic
_VTYPE_PREF = {
    "chart_analysis": "column",
    "kpi_strip": None,          # KPI callouts, not a chart
    "big_number": None,
    "comparison_table": None,   # table instead
    "diagram_flow": None,
    "pyramid_funnel": "funnel",
    "two_column_cards": None,
    "timeline_roadmap": "line",
    "section_divider": None,
    "hero_cover": None,
}


def _categories(chart: Dict[str, Any]) -> List[str]:
    cats = chart.get("categories") or chart.get("labels") or []
    return [str(c) for c in cats]


def _series_values(chart: Dict[str, Any]) -> List[float]:
    series = chart.get("series") or []
    if series and isinstance(series[0], dict):
        vals = series[0].get("values") or []
    else:
        vals = chart.get("values") or []
    out = []
    for v in vals:
        try:
            out.append(float(v))
        except (TypeError, ValueError):
            pass
    return out


def select_chart_for_slide(slide: Dict[str, Any]) -> ChartSpec:
    """Audit one generated slide; return the chart decision + rationale."""
    chart = slide.get("chart")
    vtype = str(slide.get("visual_type") or "")

    # No chart produced → decide if one is missing-but-justified is NOT our job
    # (content stage decides that); report honestly.
    if not isinstance(chart, dict):
        if vtype in ("chart_analysis", "kpi_strip", "big_number"):
            return ChartSpec(required=False, rationale=f"visual_type '{vtype}' produced no chart data — left as authored")
        return ChartSpec(required=False, rationale="no chart — text/table/diagram carries the message")

    cats = _categories(chart)
    vals = _series_values(chart)
    ctype = str(chart.get("chart_type") or "").lower()

    # Rule 1: too few observations → demote to table/KPI territory.
    if len(cats) < 3 or len(vals) < 3:
        return ChartSpec(
            required=False,
            rationale=f"only {max(len(cats), len(vals))} observations — a chart would imply false precision; prefer table/KPI",
            labels=cats, values=vals, title=chart.get("title"), unit=chart.get("unit"),
        )

    # Rule 2: time-series labels → line/area, never pie.
    timeish = sum(1 for c in cats if _TIME_LABEL_RE.search(c))
    if timeish >= max(2, len(cats) // 2):
        if ctype in ("pie", "pie_clean", "doughnut", "doughnut_kpi"):
            return ChartSpec(required=True, chart_type="line",
                             rationale="time-series data was authored as pie — retyped to line (composition-over-time belongs in stacked bar/area)",
                             title=chart.get("title"), labels=cats, values=vals,
                             unit=chart.get("unit"))
        if ctype in ("", "column", "column_clustered", "bar", "bar_clustered"):
            return ChartSpec(required=True, chart_type="line_markers",
                             rationale="categories are time periods — line shows trend better than bars",
                             title=chart.get("title"), labels=cats, values=vals,
                             unit=chart.get("unit"))

    # Rule 3: share-of-total with few slices → pie/doughnut acceptable.
    if 3 <= len(cats) <= 6 and ctype in ("", "column", "column_clustered"):
        # Only demote to pie if values look like parts of a whole — we can't
        # know that for sure, so keep column but note the alternative.
        return ChartSpec(required=True, chart_type=ctype or "column",
                         alternative_rejected="pie (composition unverified — kept categorical comparison)",
                         rationale="category comparison — column chart; pie rejected unless shares-of-total are confirmed",
                         title=chart.get("title"), labels=cats, values=vals,
                         unit=chart.get("unit"))

    # Rule 4: normalise type into slide_engine keys.
    final = ctype if ctype in _ALLOWED else (_VTYPE_PREF.get(vtype) or "column")
    return ChartSpec(
        required=True, chart_type=final,
        rationale=f"{len(cats)} categories x {len(vals)} series — '{final}' fits the data shape",
        title=chart.get("title"), labels=cats, values=vals, unit=chart.get("unit"),
    )


def audit_deck_slides(slides: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Run chart selection over all slides; mutate slide['chart'] in place.

    Returns an audit summary for the completion report.
    """
    kept = retyped = demoted = 0
    rationales: List[str] = []
    for s in slides:
        spec = select_chart_for_slide(s)
        chart = s.get("chart")
        if isinstance(chart, dict) and spec.required and spec.chart_type:
            new_chart = dict(chart)
            new_chart["chart_type"] = spec.chart_type
            new_chart["labels"] = spec.labels or chart.get("categories") or chart.get("labels")
            new_chart["values"] = spec.values or _series_values(chart)
            # slide_engine consumes labels/values flat shape via _adapt_spec_for_python_pptx
            series = chart.get("series") or []
            if series and isinstance(series[0], dict):
                series[0]["values"] = new_chart["values"]
            s["chart"] = new_chart
            kept += 1
            if spec.chart_type != str(chart.get("chart_type") or "").lower():
                retyped += 1
        elif isinstance(chart, dict) and not spec.required:
            demoted += 1
            s["chart"] = None
            # surface demoted data as a table if we have labels+values
            if spec.labels and spec.values:
                s["table"] = {
                    "headers": ["Item", str(chart.get("unit") or "Value")],
                    "rows": [[l, v] for l, v in zip(spec.labels, spec.values)],
                }
        rationales.append(f"Slide {s.get('slide_index')}: {spec.rationale}")
    return {
        "charts_kept": kept,
        "charts_retyped": retyped,
        "charts_demoted": demoted,
        "rationales": rationales,
    }
