---
name: pitch-deck-editorial
description: >-
  Design human-made-looking presentation decks that avoid generic
  "AI-generated" aesthetics. Use when creating or reviewing pitch decks,
  case-study decks, or exports for NEC/E-Summit. Covers editorial minimal
  design: warm paper backgrounds, ink text, one accent color, serif
  headlines, assertion titles, charts over bullets.
---

# Editorial Deck Design (anti-AI-look)

Decks that look AI-generated share tells: decorative color blocks, gradient
accents, purple/blue palettes, equal-weight bullet lists, topic titles
("Overview", "Market"). Human consulting decks do the opposite.

## Rules
1. **Palette**: warm off-white paper (#FAF8F4), near-black ink (#1C1917), ONE
   accent (rust #9A3412 or deep green). No gradients, no rainbow, no neon.
2. **Type**: serif display (Georgia) for titles, clean sans (Helvetica) for
   body. Large title, small supporting text, generous whitespace.
3. **Titles are assertions**: "CAC payback is 8 months, inside the 12-month
   bound" — not "Unit Economics". The slide should be skimmable by title alone.
4. **One idea per slide**. If a slide needs two points, split it.
5. **Visuals**: real charts (flat SVG, no 3D), tables for comparisons,
   KPI strips for metrics. Icons only when they carry information.
6. **Structure**: cover (minimal, rule + title) -> exec summary -> problem ->
   evidence -> solution -> economics -> plan -> ask. ~10-14 slides max.
7. **Footer**: thin rule, deck name, page number. Nothing decorative.

## Content discipline
- Every number needs a source or an "assumption" flag.
- Bullets: max 4 per slide, each <=12 words, unequal weight is fine.
- Charts must be labeled directly (no legends requiring eye travel).
- End on a specific ask: decision, resource, or pilot commitment.

## VBI implementation
- Theme `paper_ink` / design system `ds_paper_ink` already encodes this.
- HTML deck engine: `POST /api/deck/html`; PPTX: `/api/universe/render` with
  `theme_id: "paper_ink"`; live PowerPoint open via pitch generate flow.
