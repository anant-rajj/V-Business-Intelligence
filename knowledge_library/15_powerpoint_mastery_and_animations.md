# PowerPoint Executive Slide Design, Animation Rules & MCP Skill Guide

## 1. What MUST Be on Every Winning NEC / VC Pitch Slide
- **Action Title (12–15 words max)**: Never write "Problem" or "Financials". Write the conclusion: *"Tier-2 Kiranas lose 18% margin to fragmented procurement"* (24–28pt bold).
- **One Idea per Slide (40–60 words max)**: 3–5 scannable bullets, <= 15 words each, >= 14–16pt font (never below 12pt).
- **At Least One Grounded Number + Source Footer**: Every claim has a verified figure (`LTV:CAC 4.2x`, `Payback 7.5 mo`) and a bottom footer (`Source: Bain India VC Report 2025` or `Assumption: Pilot Cohort`).
- **Visual Anchor**: Rotate layouts (`hero_metric`, `two_col`, `chart_split`, `table`)—never repeat two bullet-only slides back-to-back.
- **Bottom Takeaway Banner (<= 15 words)**: Explicit "So-What" strip at the bottom (`y=6.45 in`).

## 2. When to Use Animations & Transitions (and When NOT to)
- **Default to Static**: Financial tables, unit-economics sheets, and benchmark slides must remain **static** so judges can scan numbers instantly.
- **Section Transitions Only**: Use subtle **Fade** (`transition="fade"`, `<p:transition spd="med"><p:fade/></p:transition>`) at major section breaks (Problem → Solution, GTM → Ask). Never use Bounce, Spin, Cube, Zoom, or Auto-Advance (`advTm`).
- **On-Click Build-Up (`animate_bullets=True`)**: Use 0.35s on-click Fade entrance (`<p:timing>`, `presetClass="entr"`, `presetID="10"`, `nodeType="clickEffect"`) ONLY on sequential 3-step argument or framework slides so bullets don't spoil the punchline before you speak.

## 3. PowerPoint MCP (`powerpoint-mcp`) & `create_pptx()` Schema
- Pass per-slide dicts with: `title`, `layout` (`hero_metric | two_col | bullets`), `metric`, `metric_label`, `bullets`, `table`, `chart`, `takeaway`, `source`, `notes`, `transition` (`none | fade | push | wipe`), `animate_bullets` (`bool`).
- Always verify `overflow_warnings == []` via `pptx_inspect_deck` or `create_pptx` return payload before exporting PDF.
