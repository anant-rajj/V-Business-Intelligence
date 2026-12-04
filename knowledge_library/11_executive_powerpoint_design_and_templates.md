# Executive PowerPoint Design, Coloring & Template Guide (NEC & Investor Decks)

## 1. The Anti-AI Slide Rulebook
Decks that look AI-generated share predictable tells: 3 identical rounded cards per slide, generic 1-word titles ("Traction", "Market"), purple-blue gradients, emoji icons, and walls of equal-length bullets.
To achieve McKinsey / Sequoia / BCG executive polish:
1. **Assertion-Evidence Headlines**: Every slide title must be a complete takeaway sentence (max 2 lines, 22–26 pt Bold), e.g., *"Cohort mentoring converted 38% of campus ideators into revenue MVPs"* instead of *"Traction"*.
2. **One Insight Per Slide**: Each slide proves one point using one primary visual (chart, table, hero KPI, or 2-column contrast).
3. **35–40% Whitespace**: Use consistent 0.8-inch margins and 0.75 pt hairline dividers instead of heavy drop-shadow boxes.
4. **Never Repeat Adjacent Layouts**: Alternate between `hero_metric`, `two_col`, `chart_split`, `table`, and `bullets`.

## 2. Executive Color Systems (60-30-10 Rule)
- **60% Dominant Canvas**: Crisp off-white (`#FAFAFA` or `#FBF9F5`) for daytime/boardroom legibility, or Deep Navy (`#0F172A`) for stage keynotes.
- **30% Primary Neutral**: Deep Charcoal (`#111827`) or Slate (`#1E293B`) for body text and table headers (WCAG AA contrast >= 4.5:1).
- **10% Semantic Accent**: One restrained accent only — e.g. Muted Emerald (`#047857`) for positive growth, Crimson (`#991B1B`) for risk/urgency, or Gold (`#B45309`) for highlights.

### Built-In VBI Themes (`create_pptx` & `powerpoint-mcp`)
1. `editorial_light`: `#FAFAFA` canvas, `#111827` text, `#047857` emerald accent, `#0F172A` table headers.
2. `sequoia_ivory`: `#FBF9F5` warm ivory canvas, `#1C1917` stone-black text, `#0F766E` teal accent.
3. `mckinsey_navy`: `#FFFFFF` pure white canvas, `#0F172A` McKinsey navy headers/bars, `#1D4ED8` royal blue accent.
4. `dark_slate`: `#0F172A` deep navy canvas, `#F8FAFC` off-white text, `#10B981` emerald accent (high-contrast stage mode).

## 3. Typography & Chart Data-Ink Ratio
- **Fonts**: Use locally installed geometric/neo-grotesque sans-serif (`Helvetica Neue`, `SF Pro`, or `Inter`) so offline PDF/PPTX rendering never substitutes broken fonts.
- **Scale**: Cover Title `38 pt Bold` | Slide Assertion Title `24 pt Bold` | Hero KPI `44 pt Bold` | Body `15–17 pt Regular` | Table `13 pt` | Footer/Source `11 pt Muted`.
- **Charts**: Remove background gridlines, top/right/left spines, and redundant legends; place direct value labels on top of every bar.

## 4. 11-Slide NEC & Startup Arrangement
1. **Cover**: Venture/E-Cell name + 1-line positioning thesis.
2. **Problem (`hero_metric`)**: Single stark quantified pain figure + 3 concise drivers.
3. **Market Opportunity (`two_col`)**: Bottom-up beachhead SOM vs top-down sanity check.
4. **Target Customer (`bullets`)**: Beachhead persona, current workaround, willingness to pay.
5. **Proposed Solution (`two_col`)**: Product mechanism + unfair advantage.
6. **Business Model (`table`)**: Pricing tiers, unit contribution margin, CAC & LTV.
7. **Financial Projections (`chart_split`)**: 12-month revenue/scenario bar chart + break-even KPIs.
8. **Implementation Roadmap (`two_col`)**: Q1–Q4 milestones & owner deliverables.
9. **Risks & Mitigations (`table`)**: Risk, likelihood/impact, concrete mitigation.
10. **Impact & KPIs (`hero_metric`)**: North-star metric + verified proof-of-execution targets.
11. **Closing Ask (`bullets`)**: Summary of what was built, ask/next step, and contact.
