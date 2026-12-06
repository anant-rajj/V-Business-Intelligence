---
name: financial-projections
description: >-
  Build honest 3-5 year financial models for startups and NEC venture tasks:
  cohort revenue, cost structure, headcount, monthly cash flow, and
  conservative/base/optimistic scenarios. Use when the user needs financial
  projections, burn/runway analysis, fundraising numbers, or P&L modeling.
  Adapted from founder financial-projection skill patterns.
---

# Financial Projections (3-5 Year Model)

Build models judges and investors trust: explicit assumptions, three
scenarios, and unit economics that reconcile.

## Model structure
1. **Revenue**: cohort-based, not flat %. New customers/mo x ARPU x retention
   curve. State churn assumption explicitly.
2. **Costs**: COGS (per-unit), S&M (ties to CAC), R&D, G&A. Headcount plan
   by role with loaded cost (salary + 20-30% benefits).
3. **Cash flow**: monthly for year 1-2, quarterly after. Bridge MRR/ARR to
   cash — they are not the same.
4. **Scenarios**: conservative (50% of base revenue, +20% costs), base,
   optimistic (150% revenue). Show all three side by side.
5. **Key metrics**: CAC, LTV, LTV:CAC, payback months, burn rate, runway,
   NRR/GRR where subscription.

## Honesty rules
- Label EVERY assumption: `[assumption]`, `[benchmark]`, `[user-provided]`.
- Anchor to benchmarks: SaaS CAC payback <=12mo, LTV:CAC >=3, gross margin
  >70% (software) / >40% (marketplace/physical).
- Runway math must reconcile: ending cash = opening + revenue - opex.
- Never project profitability before the logic of scale is explained.

## NEC/judge context
- Judges reward an assumptions register and sensitivity table over a single
  polished number.
- Include a "what would have to be true" line per scenario.
- Offer the downloadable XLSX via finance endpoints when the user wants the
  file, not just the numbers.
