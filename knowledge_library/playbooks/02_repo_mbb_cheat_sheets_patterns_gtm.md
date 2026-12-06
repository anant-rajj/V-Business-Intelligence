# MBB Case Cheat Sheets, Pattern Library, Cross-Industry Transfer & 25 GTM Channels
> Distilled from `repos/claude-skill-management-consultant-B1`, `repos/ai-gtm-playbook`, and `repos/founders-kit`.

## Case-Type 90-Second Pre-Flight Cheat Sheets

# Case-Type Cheat Sheets — One-Page Cards

These cards are for the 90 seconds between hearing a case prompt and drawing a structure. Each card compresses one case type into a fixed pre-flight checklist: the words to capture, the objective question, the clarifiers worth asking, the one-line equation, the buckets, the numbers that usually decide the case, and the shape of the close. Coaches can use the same cards to check a candidate's opening and close against a standard.

A card is a checklist, not a template. Tailor every label to the client's own words ("revenue from bottled-water sales", not "revenue"), and drop any bucket the facts have already ruled out.

**How the cards relate to the rest of the skill**
- `case-types.md` holds the full playbook per case type: the detailed issue tree, key questions, and what a great answer looks like. Go there once a branch needs depth.
- `case-interview.md` holds the 7-step case process, the opening scripts per case type, and the scoring rubric. The cards plug into its Steps 1–3 and Step 7.
- `case-cracking-drills.md` holds the 90-second scaffolds and the drills to rehearse them. Use the cards to self-check a cold structure after a drill.
- `case-pattern-library.md` holds the archetype patterns and their solution logic (the "aha"). Once a card has located the problem, match it to a pattern there.
- `case-practice-index.md` indexes every case and drill by sector, case type and difficulty, and holds the four-week ladder these cards are read against. Go there to choose what to run next.

**The routine, for every card**
1. Write down the keywords and restate the problem in one sentence.
2. Ask the objective first.
3. Ask 1–2 clarifiers by default. Go up to 4 only if each answer would change your structure.
4. Write the equation spine, then hang the numbered buckets off it. Tailor the labels.
5. State a hypothesis and the branch you will test first.
6. Close with the answer, 2–3 reasons, risks, and next steps placed on a realistic timeline (see [Recommendation guardrails](#recommendation-guardrails)).

---

## Card 1 — Profitability

**Keywords to capture & restate**
- Profit or margin? Declining in absolute terms, or "below the industry average"? The second is a relative gap and needs a peer comparison.
- Since when? One product or region, or all of them?
- If the prompt says "the cost structure is poor", note it, but still confirm whether revenue is in scope.

**Objective first**
"What does success look like: which margin or profit level, by when?" For example, back to the industry-average EBITDA margin within two years.

**Clarifier bank** (each answer changes the tree)
1. *Industry-wide or just us?* Industry-wide leads with the external branch (regulation, demand, input costs). Company-specific leads with our price, volume, mix and operations.
2. *Since when, and sudden or gradual?* A sudden drop points to an event (a sourcing change, a new entrant, a price cut). A gradual one points to structural drift.
3. *Which products, segments or geographies?* This decides whether you split the tree by product or by region first.
4. *Revenue, cost or both?* This decides whether you build one half of the tree or both.

**Equation spine**
`Profit = (P − VC) × Q − FC − one-offs`, with `Revenue = Σ (P × Q)` across the product mix.

**Approach buckets**
1. **Price.** Split each driver into internal and external causes.
   - Internal: list-price changes, discount leakage, cost pass-through (or the lack of it), transfer pricing, mix.
   - External: price wars, price caps or regulated trade margins, customer sentiment, the supply–demand balance.
2. **Volume.**
   - Internal: the 4A access lens (awareness, accessibility, affordability, availability) and capacity.
   - External: the economic cycle, regulation, competitor moves, industry trends, geography.
3. **Mix.** A shift toward lower-margin products or channels can cut profit even when price and volume both hold.
4. **Operating cost.** Split into fixed (depreciation, salaries, rent, insurance), variable (raw material, fuel, freight, commissions) and semi-variable (utilities, maintenance). If that split does not fit the business cleanly, walk the value chain instead: procurement → production → storage → transport → distribution → after-sales.
5. **One-off / non-operating cost.** Write-offs, impairments, restructuring, litigation, FX losses. Strip these out first so they do not distort the run-rate diagnosis.
6. **External overlay.** If the problem is industry-wide, run PESTLE to find the cause.

**Numbers that crack it**
- **Weight each line item by its share of the total.** A 30–35% rise in an input that is 25% of COGS lifts COGS by 25% × 30–35% = **7.5–8.75%**, not 30–35%.
- **Capacity utilisation.** A line that could fill 500 bottles a shift fills 300, so utilisation is 60%. With ₹15,000 of fixed cost per shift [ILLUSTRATIVE], fixed cost per bottle is ₹50 at 300 but ₹30 at 500. Filling the line cuts it by **40%**.
- **Potential capacity.** Three machines run where five fit, so the site's output ceiling could rise by 5/3 − 1 = **67%**. That is a lever only if the demand exists.
- **Contribution to the change.** Rank segments by how much each one contributed to the fall, not by its share of revenue (see `case-interview.md`, Additional Case-Craft Moves).

**Customer-access check (4A)**
Use it when volume falls while the market grows. Ask which A broke: awareness (the advertising budget was cut), accessibility (a key channel was lost), affordability (the entry pack was withdrawn) or availability (stock-outs, distributors dropped).

**Risks to name**
- Cutting a cost that drives revenue, such as sales coverage or product quality.
- Treating a one-off as run-rate, or the reverse.
- A mix shift hiding behind a stable average price.
- A fix that competitors can match within a quarter.

**The close**
"Profit fell because of X, which explains Y of the Z pp decline. Fix it with A now, B over the next 6–12 months and C structurally. The main risk is R. The next step is N."

**Coach tips**
- Even when the prompt blames the cost structure, spend five seconds asking whether revenue is in scope. It prevents a half-built tree.
- Brainstorm this business's real revenue streams rather than writing a generic "price × volume". A museum, for example, earns from tickets, events, food and beverage, merchandise, and memberships or sponsorship.
- State the whole value chain aloud, then ask where the problem sits. One targeted question replaces a fishing expedition.
- Ask both capacity questions: are we using the capacity we have, and could we install more? The first is a fixed-cost absorption problem. The second matters only if demand exists.
- "Standard costs" are a budgeting method, not a one-off cost. Reserve the one-off bucket for write-offs, impairments, restructuring and similar non-recurring items.
- If the client lags the industry average but the shock is industry-wide (input inflation, a tax change), the shock cannot be the explanation, because peers face it too. The gap lies in what peers do differently: pass-through clauses, hedging, leaner designs.
- **Error fixed:** "copper is up 30–35%, so costs are up 30–35%" → costs rise by copper's share × its price change: 25% × 30–35% = 7.5–8.75% of COGS (a line-item percentage must be weighted by that line's share of the total).
- Structure the close by time frame: quick wins, then process fixes, then strategic shifts. Place each item on a realistic timeline.

---

## Card 2 — Market Entry

**Keywords to capture & restate**
- Which market: a geography, a segment or a category?
- Is the question *whether* to enter, *how* to enter, or *which* of several markets?
- The target (share, revenue or a break-even year) and the timeline.

**Objective first**
"Why enter: profit, share and scale, or a strategic reason such as a capability, following a key customer, or pre-empting a rival?" The objective sets the hurdle. A profit objective needs a payback inside the planning horizon. A strategic objective can accept a longer loss period, but you should name how long.

**Clarifier bank** (each answer changes the tree)
1. *Company capability.* What do we bring: brand, capital, technology, distribution? This sets the weight on "can we win" and pushes toward a build or a buy.
2. *Product.* Are we entering with a full line, a niche or a single product? This changes the sizing base and the go-to-market plan.
3. *Target segment.* Urban or rural, premium or mass, B2B or B2C? This changes the sizing and the channel.
4. *Competitive structure.* A dominant incumbent or a fragmented field? This changes the share assumption and the entry mode.

**Equation spine**
`Entry = Should we (attractive + economics clear the hurdle) + Can we win (right to win) + How (mode + go-to-market)`

Entry economics: `Profit = Size (units) × Share × (P − VC) − FC`, and `Break-even share = FC ÷ [Size (units) × (P − VC)]`.

**Approach buckets**
1. **Should we enter?**
   - Market: size, growth, customer need, profit pool.
   - Competition: structure, rivals' USPs, likely response.
   - Regulation and red tape: licensing, IP safety, ownership or local-content rules, direction of reform.
   - Operational feasibility: whether raw material, labour and transport are available locally.
   - Economics: investment, unit economics, break-even share, payback.
2. **Can we win?**
   - Financial strength, brand and positioning, operational capability, technology.
   - Evidence f

---

## Canonical Case Pattern Library (Archetypes & Solution Logic)

# Case Pattern Library — Canonical Archetypes and Solution Logic

This file provides a pattern library of consulting case archetypes — not a list of frameworks, but a map of *what actually drives the answer* in each case type. Use it to shortcut to the right analysis, anticipate the "aha" insight, and coach candidates away from common failure modes.

This file complements `references/case-interview.md` (which covers the candidate playbook, scoring rubrics, and interview formats) and `references/case-types.md` (which covers framework selection). This file goes one level deeper: for each major case type, it provides archetypal sub-patterns with their diagnosis logic, critical analysis paths, and the insight that closes the case.

---

## How to Use This File

**When simulating a case as interviewer:** Use the archetype descriptions to pre-select which pattern you're running. The "information to reveal" sequencing is intentional — release it when the candidate asks for the right data, not before.

**When coaching a candidate:** After they present their structure, compare it to the archetype's "critical analyses." If they're missing the key driver, prompt them toward it without giving it away.

**When solving a real client problem:** Use the archetypes as a rapid diagnostic. A pattern-match in the first 10 minutes gives you a working hypothesis before you've run any analysis.

---

## Archetype 1: Profitability Decline

The most common case type. Three sub-patterns drive ~90% of profitability cases.

### Pattern 1A: Revenue Mix Shift (The "Invisible Volume Problem")

**Signature:** Total revenue is flat or growing, but profits are falling. Management is confused because "we're selling more."

**What's actually happening:** The growth is in lower-margin products, channels, or customer segments — while higher-margin business is eroding or being cannibalized.

**Critical analyses:**
1. Segment revenue by product/channel/customer and margin per segment
2. Calculate contribution margin by segment, not just revenue
3. Identify where the mix has shifted over the analysis period (% of revenue vs. % of margin)
4. Quantify: how much of the margin drop is mix vs. volume vs. price vs. cost?

**The "aha" insight:** The company has been optimizing for volume metrics while inadvertently destroying margin structure. Fix: reprice low-margin segments or redirect sales effort toward high-margin business.

**Common failure modes:**
- Candidate splits revenue vs. costs but doesn't segment within revenue
- Candidate identifies "volume is up, so revenue is fine" without looking at mix
- Candidate jumps to cost-cutting before diagnosing whether this is a revenue problem

**Probe questions to plant:**
- "You said revenue grew — but what happened to the product mix within that revenue growth?"
- "If I told you gross margin per unit fell while total volume rose, what would you want to know?"

---

### Pattern 1B: Cost Inflation Mismatch (The "Pricing Lag")

**Signature:** Input costs (labor, materials, energy) rose sharply, but pricing was not adjusted proportionally. Margin compression is real and quantifiable.

**What's actually happening:** The company under-reacted to cost inflation — either because of competitive fear, long-term contracts, or management inertia — while costs reset at a higher level.

**Critical analyses:**
1. Decompose COGS into labor, materials, overhead — identify which component rose
2. Compare cost escalation rate to pricing escalation rate over the same period
3. Benchmark: did competitors raise prices more? (If yes, there's pricing power being left on the table)
4. Calculate the pricing catch-up required to restore target margin at current cost base
5. Model timeline to recovery: is this a one-time reset or a recurring structural issue?

**The "aha" insight:** The margin gap is a known, quantifiable number. It requires a specific pricing action of X% to close — not a cost-cutting program. The company has been absorbing costs it didn't have to absorb.

**Common failure modes:**
- Candidate recommends cost reduction without first testing whether pricing is the lever
- Candidate misses the competitive benchmarking step (which reveals available pricing room)
- Candidate identifies the gap but doesn't quantify the pricing action required

**Probe questions to plant:**
- "Your analysis suggests costs drove the margin decline. Before recommending cost cuts — do you know what competitors charged for the same product over the same period?"
- "If I told you competitors raised prices 14% and the client only raised 6%, what does that change?"

---

### Pattern 1C: Fixed Cost Deleverage (The "Volume Shortfall")

**Signature:** Revenue fell, but costs fell less — because a significant portion of the cost base is fixed. The business has operating leverage that works against it on the downside.

**What's actually happening:** The business was sized for a volume that no longer exists. Variable costs scaled down, but fixed costs (rent, depreciation, core headcount) did not. Each unit of lost revenue carries more fixed cost than anticipated.

**Critical analyses:**
1. Split costs into fixed vs. variable components
2. Calculate contribution margin (revenue minus variable costs only)
3. Compare fixed cost base to breakeven volume — how far below breakeven is the business?
4. Identify which fixed costs are truly fixed (lease, D&A) vs. "sticky fixed" (management headcount, discretionary spend)
5. Model scenarios: what volume recovery is needed vs. what restructuring is possible?

**The "aha" insight:** The fix is not operational efficiency — it's either volume recovery or a structural cost reset (rightsizing the fixed base to a new volume reality). Which path is correct depends on whether the volume decline is temporary or structural.

**Common failure modes:**
- Candidate treats all costs as equally variable and misses the leverage math
- Candidate recommends efficiency improvements without addressing fixed cost structure
- Candidate doesn't distinguish temporary volume decline (fix: demand stimulation) from structural (fix: restructure)

### The Cross-Cutting Move: Isolate Along the Value Chain Before Theorising

Across all three profitability patterns, the technique that most reliably converges the case is to **isolate the problem along the value chain before running a Customer/Competitor/Company scan.** The conventional path — find the broken metric, then immediately scan the whole business for "why" — explores the entire world of causes before narrowing *where* the cause lives. Insert one step in between.

Once you know (say) *volume* is the broken metric, a volume decline can only come from three structurally distinct places:

1. **Production issue** — we can't make or ship as much as before.
2. **Distribution-push issue** — the product reaches fewer shelves or is pushed less by the trade (thinner margins vs. competitors, worse visibility/packaging, fewer outlets). *"Reaches the shop" is not the same as "reaches the customer."*
3. **Customer-pull issue** — end demand or preference has genuinely shifted.

Combine this with two other early isolators: **which segment** (geography / product / channel) carries the drop, and **is the fall company-specific or industry-wide** (market-wide → substitutes or demand shock; company-specific → share loss to rivals). Each answer *kills whole branches* of the tree, so the eventual Customer/Competitor/Company analysis is aimed at one node, not the whole business. The reward is that the answer often sits somewhere unglamorous a "customers and competitors" scan never reaches (see `references/practice-cases-quantified.md` Case 10 — a packaging change that throttled the retailer's ability to dispense a commodity toffee).

Two discipline points that make this move work:

- **Ask what *changed*, not what *exists*.** An outcome that moved must trace to a driver that moved. Decide how you'll *use* a segmentation before requesting it — that's what reminds you to ask "…and *has* this channel's mix or margin *changed* over the period?" rather than merely cataloguing what channels exist.
- **Narrate the hypothesis, don't just hold it.** "Be hypothesis-driven" usually means *communicate* the logic, not that your thinking is wrong. Say the decomposition, name the branch you expect and *why*, then ask for the data that confirms or kills it — instead of firing scattered questions or asking the right questions silently.

---

## Archetype 2: Market Entry

Three sub-patterns dominate market entry cases.

### Pattern 2A: New Geography Entry

**Signature:** A company wants to expand from its home market into a new country or region.

**Critical analyses:**
1. **Market attractiveness:** Size, growth rate, profitability of local players, regulatory environment
2. **Right to win:** Does the company's competitive advantage (brand, cost, technology, relationships) transfer to this geography? What local players already serve this need?
3. **Entry mode:** Organic build, acquisition, JV/partnership, licensing — and what the economics of each look like
4. **Sequencing:** Which geography first? What's the beachhead strategy?
5. **Risk: market-specific downside** — currency, regulation, political risk, cultural barriers to the value proposition

**The "aha" insight:** Market attractiveness is often not the binding constraint — right to win is. A large, growing market where the entrant has no competitive advantage is a value-destruction

---

## Cross-Industry Pattern Recognition Playbook

# Cross-Industry Pattern Recognition: The Consultant's Competitive Moat

## Table of Contents
1. Why This Matters
2. The Pattern Transfer Methodology
3. Catalog of High-Value Cross-Industry Patterns
4. Building Your Personal Pattern Library
5. Deploying Patterns in Client Conversations
6. The 48-Hour Industry Immersion Protocol

---

## 1. Why Cross-Industry Pattern Recognition Matters

You're entering the most valuable phase of your career: the transition from functional expert to pattern architect.

The gap between a 9-year consultant and a 1-year consultant repeated nine times is brutal. One has encountered pricing dynamics in SaaS, airlines, pharma, and agribusiness. The other has seen one thing, deeply. When your client—a mid-market industrial equipment manufacturer—asks "how do we compete against Asian producers," the consultant with zero cross-industry patterns says "let's benchmark competitors." The consultant with a pattern library says "I watched Netflix destroy Blockbuster through subscription models, then saw the same dynamic wreck traditional pharmaceuticals as biologics shifted toward 'medication as a service.' Here's what happens next in your industry."

That's not false confidence. It's compressed experience. Clients trapped in industry-specific echo chambers don't know what they don't know. Your job is pattern injection.

The "athlete model" beats hyperspecialization every time. A world-class tennis player has a forehand that's lethal, but it's built on all-around foundational strength: footwork, conditioning, court sense. A consultant who has done cost transformation in manufacturing, supply chain optimization in retail, and digital transformation in insurance has stronger foundational patterns than someone who has spent 9 years in fintech alone.

---

## 2. The Pattern Transfer Methodology

**Step 1: Abstract the Pattern**
Strip away sector-specific details. The pattern isn't "airlines use dynamic pricing based on booking curves." The pattern is "when capacity is fixed, perishable, and heterogeneous, price discrimination across customer segments and timing windows creates revenue capture." That principle exists everywhere: hotels, SaaS seat pricing, healthcare imaging slots.

**Step 2: Validate Applicability**
Check structural similarity. Industrial equipment has different constraints than SaaS (upfront CapEx, long sales cycles, installed base lock-in). But the margin structure question—where do we have pricing power?—is identical. Healthcare supply chains have just-in-time dynamics like automotive, but with regulatory constraints that aerospace invented the solutions for.

**Step 3: Adapt Implementation**
This is where most consultants fail. They say "Netflix did subscriptions" and expect your industrial equipment client to launch a subscription model unchanged. No. You're adapting the pattern to 5-year equipment lifecycles, capital budgets, and installed base service revenue. The subscription *principle* transfers. The execution gets completely rewritten.

**Step 4: Pressure-Test with Domain Experts**
Never present a cross-industry pattern to a client without testing it with someone who actually knows that industry. Call an expert network contact. Your 15 minutes of "wait, would this actually work here?" prevents a meeting where you get credibility-shattered by a client who spots the flaw you missed.

**Common Failure Modes:**
- Over-analogizing: "Media went digital, so your healthcare revenue model should too." No. Healthcare has different unit economics, regulation, and customer decision cycles.
- Ignoring structural differences: Subscription works in SaaS because switching costs are low. Applying it to manufacturing equipment with high switching costs requires a different model.
- Cultural blindshots: The pattern works technically but violates how the industry actually operates. You need local credibility, not just logic.

---

## 3. Catalog of High-Value Cross-Industry Patterns

**Pricing Patterns**
- Dynamic pricing: Airlines perfected it in the 1990s. Hotels adopted it by 2005. SaaS seat pricing uses identical algorithms. Now healthcare is learning it can vary procedure pricing. One systematic skill; infinite applications.
- Subscription models: Music streaming → enterprise software → manufacturing (Caterpillar now charges per operating hour). Every industry with usage heterogeneity needs this.

**Supply Chain Patterns**
- Just-in-time: Invented in automotive. Retail applied it (Zara's micro-supply chain). Healthcare adopted it (and discovered its fragility during COVID). Aerospace uses ultra-precise versions for parts worth $50K each.
- Safety stock optimization: Aerospace learned to model low-probability, high-consequence disruptions. Pharma applied it post-COVID. Financial services uses it for operational liquidity.

**Operating Model Patterns**
- Platform economics: Tech's playbook (Amazon Marketplace) became fintech's (PayPal → Stripe), then agriculture's (John Deere equipment data platform). The principle: create the infrastructure others build on.
- Franchise models: QSR mastered it. Now you see it in professional services (recruiting networks), healthcare (urgent care franchises), and light industrial (inspection networks).

**Risk Management Patterns**
- Aerospace safety culture → healthcare patient safety: Checklists, near-miss reporting, blameless post-mortems. One ecosystem developed it; another ecosystem desperately needed it.
- Financial risk modeling → operational risk: Value-at-Risk calculations migrated from banking to supply chain disruption modeling. Same mathematics; different asset.

**Customer Experience Patterns**
- Hospitality personalization (Ritz-Carlton employee empowerment) → banking (wealth management) → healthcare (concierge primary care). High-touch, individual attention, discretionary decision-making.
- Retail personalization → B2B: Sephora's personalization engine became the template for enterprise software recommendation engines.

**Digital Transformation Patterns**
- Media's digitization playbook (audience, monetization, measurement) → insurance (how do you capture the insurance customer in digital, not just legacy adjudication?).
- Financial services went digital 20 years ago. Now legacy manufacturers are asking "how did they do it?" The pattern: core system modernization is the constraint, not customer interface.

**Cost Transformation Patterns**
- Lean manufacturing (Toyota) → service operations (healthcare, accounting) → back-office (finance shared services). Variation reduction, process standardization, measurement discipline.

**Talent Patterns**
- Professional sports analytics (Moneyball) → corporate talent management: How do you find undervalued talent? How do you predict performance? The statistical framework transferred.

---

## 4. Building Your Personal Pattern Library

**The Engagement Debrief Habit**
At the end of every project, extract 2–3 transferable patterns. Not "we fixed their supply chain," but "we discovered that their inventory turns were 40% below industry because they lacked demand signal visibility—the same constraint I saw in healthcare. The solution was different (healthcare has patient volume forecasting; this client has point-of-sale data), but the pattern was identical." Write it down. One sentence. You'll use it in 18 months.

**Categorization System**
Organize patterns by: problem type (margin compression, scale challenges, digital disruption), industry dynamic (shift from product to service, buyer consolidation), and organizational lever (pricing, supply chain, operating model, talent). Cross-index them. You'll start seeing patterns in the patterns.

**Converting Patterns to Frameworks**
When you've seen the same pattern transfer three times, turn it into a reusable framework. "Margin compression through commoditization" shows up in telecom, enterprise software, and autoparts. Turn it into a decision tree: (1) Is the commoditization driven by excess supply or customer power? (2) What's the differentiation pathway? (3) What's the time runway? That's a framework.

**Pattern Recognition vs. Lazy Analogizing**
Pattern recognition is systematic. Lazy analogizing is "Netflix did this, so you should too." Know the difference. Pressure-test it. Document the constraint mapping that makes the pattern relevant.

---

## 5. Deploying Patterns in Client Conversations

**The Power Phrase**
"In [industry], we encountered a similar dynamic where [problem]. Here's what happened, and here's what we learned." This positions you as bringing exterior knowledge, not claiming expertise you don't have.

Example: "In hospitality, we found that their revenue management systems captured pricing power they didn't know they had. In your case [manufacturing], the equivalent constraint isn't room pricing—it's service contract bundling. Let me show you what we're seeing in your data."

**When to Reveal the Source Industry**
If the pattern is very analogous (airline pricing → SaaS pricing), name it. If the pattern is conceptual (supply chain risk → financial risk), you don't need to. If you're not sure, don't name it. Ambiguity is better than credibility damage.

**Managing Skepticism**
Clients say "but our industry is different." Of course it is. Your job is to say "you're absolutely right. Here's why the pattern still applies to *this* problem: [constraint mapping]. And here's what's different about implementation: [adaptation specifics]."

**Benchmarking

---

## Consulting Frameworks Master Reference (MECE / 80-20 / Strategy)

# Consulting Frameworks — Complete Reference Guide

> A standalone reference for every major consulting framework used at McKinsey, Bain, BCG, and leading strategy firms. Use this alongside the Claude skill or as a standalone study guide.

---

## Table of Contents

1. [The Consulting Mindset](#the-consulting-mindset)
2. [Problem Structuring](#problem-structuring)
3. [Strategy Frameworks](#strategy-frameworks)
4. [Market & Competitive Analysis](#market--competitive-analysis)
5. [Financial Frameworks](#financial-frameworks)
6. [Operations & Execution](#operations--execution)
7. [Organization & People](#organization--people)
8. [Digital & Technology](#digital--technology)
9. [Framework Selection Guide](#framework-selection-guide)
10. [How to NOT Use Frameworks](#how-to-not-use-frameworks)

---

## The Consulting Mindset

Before any framework, internalize these principles. They separate career analysts from partners.

### The Three Questions (Every Page, Every Claim)
1. **So what?** — What is the insight, not just the data?
2. **Why so?** — What evidence supports this claim?
3. **Now what?** — What should the client actually do?

### The 80/20 Rule (Pareto Principle)
80% of impact comes from 20% of drivers. Before doing analysis, ask: *what is the 20% that matters most?* Consultants who chase the 80% fail.

### Hypothesis-Driven Thinking
Don't gather data and then form a view. Form a view first, then gather data to test it.

1. Form hypothesis: *"Profit decline is driven by raw material inflation, not revenue loss"*
2. Identify killer analyses: *"If true, COGS/unit will have increased faster than price"*
3. Gather evidence: run the analyses
4. Confirm or pivot: update the hypothesis based on what you find

### The Day 1 Answer
Before any analysis, ask: *"If I had to recommend right now, what would I say?"* This forces clarity and prevents boiling the ocean. Your Day 1 Answer becomes the hypothesis you test.

---

## Problem Structuring

### MECE — The Foundation of Consulting Thinking

**Mutually Exclusive, Collectively Exhaustive**

Every problem decomposition must pass two tests:
- **ME Test**: Can every item be placed in exactly one category? No overlaps.
- **CE Test**: Does every possible item fit somewhere? No gaps.

**Common MECE splits:**
- Revenue vs. Cost
- Internal vs. External
- Supply vs. Demand
- Organic vs. Inorganic
- Short-term vs. Long-term
- Price vs. Volume
- Fixed vs. Variable

**Anti-MECE traps:**
- "People, process, and technology" — overlapping (a process issue is also a people issue)
- "Marketing and sales" — often not truly separate
- "Risks and opportunities" — not exhaustive for a full strategic picture

### Issue Trees

The workhorse of consulting problem-solving. Two types:

**Diagnostic Tree (Why-based) — for root cause analysis**
```
Why is EBITDA margin declining?
├── Revenue declining?
│   ├── Volume declining?
│   │   ├── Fewer customers? (churn, acquisition)
│   │   └── Lower purchase frequency?
│   └── Price/mix declining?
│       ├── Price concessions to retain customers?
│       └── Mix shift to lower-margin products?
└── Costs increasing?
    ├── Variable costs up?
    │   ├── COGS/unit inflation (raw materials, labor)
    │   └── Higher variable selling costs
    └── Fixed costs up?
        ├── Capacity expansion ahead of demand
        └── Overhead growth (headcount, facilities)
```

**Solution Tree (How-based) — for opportunity identification**
```
How can we grow revenue 20% in 3 years?
├── Grow existing customers
│   ├── Increase purchase frequency (loyalty programs, usage triggers)
│   ├── Increase basket size (cross-sell, upsell)
│   └── Reduce churn (NPS programs, service improvement)
├── Acquire new customers
│   ├── New customer segments (demographics, firmographics)
│   ├── New channels (DTC, partnership, marketplace)
│   └── New geographies (regional expansion, international)
└── Launch new products/services
    ├── Adjacent offerings (product line extensions)
    └── New business models (subscriptions, platforms, services)
```

### The Pyramid Principle (Barbara Minto)

The single most important communication framework in consulting.

**Structure:**
```
GOVERNING THOUGHT (the answer — one sentence)
    ├── Key Point 1 (supports governing thought)
    │       ├── Evidence / Data
    │       └── Evidence / Data
    ├── Key Point 2 (supports governing thought)
    │       ├── Evidence / Data
    │       └── Evidence / Data
    └── Key Point 3 (supports governing thought)
            ├── Evidence / Data
            └── Evidence / Data
```

**Rules:**
- Always lead with the answer (the governing thought), never build to it
- Each level must be MECE
- Ideas at each level must be summaries of ideas below
- Order within groups: time-based, structure-based, or importance-based

**Common failure modes:**
- Starting with context instead of the answer ("As background, the company was founded in...")
- Presenting analysis instead of conclusions ("Revenue declined in Q3 and Q4...")
- Burying the recommendation at the end after the audience has stopped listening

### SCR Framework (Situation → Complication → Resolution)

For any executive communication — deck opening, board update, client email, elevator pitch:

- **Situation**: What is true? The established context that the audience agrees with.
- **Complication**: What changed? Why is action needed now? The burning platform.
- **Resolution**: What should we do? The answer.

**Example:**
- *Situation*: "Our retail division has delivered 8% annual growth for the past 5 years."
- *Complication*: "However, our three largest competitors have launched loyalty platforms in the last 18 months, and our churn rate has increased 4pp — threatening this growth trajectory."
- *Resolution*: "We recommend launching a tiered loyalty program in Q2, targeting our top 30% of customers, with an expected churn reduction of 2pp and $45M in retained revenue."

---

## Strategy Frameworks

### Porter's Five Forces

Analyzes industry attractiveness and competitive dynamics. The stronger the forces, the lower the industry's structural profitability.

| Force | Key Questions |
|-------|--------------|
| **Threat of New Entrants** | Capital requirements? Regulatory barriers? Brand strength? Network effects? Switching costs? |
| **Supplier Power** | Supplier concentration? Switching costs? Forward integration threat? Substitutes for inputs? |
| **Buyer Power** | Buyer concentration? Price sensitivity? Switching costs? Backward integration threat? |
| **Threat of Substitutes** | Functional alternatives? Price-performance ratio of substitutes? Switching costs? |
| **Competitive Rivalry** | Number of competitors? Industry growth rate? Product differentiation? Exit barriers? |

**When to use**: Industry attractiveness assessment, market entry decisions, identifying where to position for competitive advantage.

**The strategic insight**: Don't just rate each force — identify which 1-2 forces dominate the industry, and how your strategy exploits weakness where others see only threat.

### 3C's Framework (Company, Customer, Competitor)

The simplest and most powerful strategy triangle.

- **Company**: What capabilities, assets, and advantages do we have? Where do we lose margin? What is our core competency that is defensible?
- **Customer**: Who are they? What jobs are they hiring our product to do? How do they decide? What do they value most?
- **Competitor**: Who are they? What's their strategy? Where are they vulnerable? What is their cost structure?

**The insight**: Sustainable competitive advantage lives at the intersection of what you're great at, what customers value, and what competitors can't easily replicate.

### McKinsey 7-S Framework

Diagnoses organizational alignment. Every element must reinforce the others — misalignment is the root cause of most transformation failures.

| Hard S's (Easier to Change) | Soft S's (Harder to Change) |
|-----------------------------|------------------------------|
| **Strategy** — the plan | **Shared Values** — culture |
| **Structure** — org chart | **Skills** — capabilities |
| **Systems** — processes, IT | **Style** — leadership approach |
|  | **Staff** — people, talent |

**When to use**: Post-merger integration, organizational transformation, diagnosing why a strategy isn't executing.

**The trap**: Leaders change strategy and structure but ignore the Soft S's. Culture eats strategy for breakfast.

### Ansoff Growth Matrix

Maps growth strategies by market/product novelty — risk increases as you move away from the core.

|  | **Existing Products** | **New Products** |
|--|----------------------|-----------------|
| **Existing Markets** | **Market Penetration** — grow share in current markets (lowest risk) | **Product Development** — new offerings for existing customers |
| **New Markets** | **Market Development** — existing products in new markets/segments | **Diversification** — new products in new markets (highest risk) |

**The insight**: Most companies underinvest in Market Penetration (the safest path) and overestimate their ability to succeed at Diversification (the riskiest).

### BCG Growth-Share Matrix

Portfolio analysis for multi-business companies. Allocate investment based on position.

|  | **High Market Share** | **Low Market Share** |
|--|----------------------|---------------------|
| **High Market Growth** | ⭐ **Stars** — invest heavily, future cash cows | ❓ **Question Marks** — invest selectively o

---

## Bullseye 25 Modern GTM Channels Playbook

# The AI Founder's Go-to-Market Playbook

### Version 1.0 | Sept 2025

![AI GTM Playbook Banner](logos/banner.png)

Welcome to my GTM guide for AI founders. Traditional playbooks weren't built for the speed and nuance of AI. This framework is your strategic co-pilot, designed to help you navigate the 25 primary GTM channels. It is my attempt to modernize the Traction framework devised by Gabriel Weinberg and Justin Mares in 2015. I also took from my experience as a Strategic Startups Customer Engineer at Google these last 5 years. 

**Bullseye Framework 101**
This table isn't just a menu; it's a component of a dynamic process. The goal is to find your single most effective channel and focus on it. Think of this as an iterative process, just like product development. You are searching for *product-channel fit*.

1.  **Step 1: Brainstorm (The Outer Ring):** Go through all 25 channels. Brainstorm at least one reasonable, concrete idea for how your startup could use each one. This prevents premature optimization and opens your mind to non-obvious possibilities.
2.  **Step 2: Test (The Middle Ring):** Select your 3-5 most promising channels from your brainstorm. Run cheap, fast, and measurable tests on each one to get real-world data. Don't rely on gut feelings alone.
3.  **Step 3: Focus (The Bullseye):** Identify the single channel from your tests that shows the most promise. This is your bullseye. Direct all your energy, resources, and creativity into optimizing this channel until you have saturated it.

**How to Use This Playbook:**
As a founder, your resources are finite. This guide is structured to mirror your decision-making process.
1.  **Review the Table of Contents:** Get a high-level overview of the GTM categories and channels.
2.  **Jump to a Category:** Use the links to navigate to a relevant section.
3.  **Analyze Channels:** Within each category, review the individual channels. Use the filters (`Best For`, `Effort`, `Cost`) to prioritize what's relevant for you *right now*.
4.  **Get Inspired:** Look at the `Examples` and the **How They Used It** blurb to see who is winning with each channel.

---

## Companies & Tools Featured


> **A Note on Frameworks:** This playbook is heavily inspired by the Bullseye Framework from Gabriel Weinberg and Justin Mares' seminal book, *Traction*. While their framework is a timeless starting point for any startup, this guide adapts and extends it specifically for the unique challenges and opportunities of building in the fast-paced world of AI. We've updated the channels and added an AI-specific lens to the strategies.

---

## Table of Contents
- [**Community & Product**](#community--product)
  - [1. Product-Led Growth (PLG) - Perplexity AI](#1-product-led-growth-plg)
  - [2. Community-Led Growth - LangChain](#2-community-led-growth)
  - [3. Waitlist Hype - Robinhood](#3-waitlist-hype)
  - [4. Engineering as Marketing - Together AI](#4-engineering-as-marketing)
  - [5. Viral Marketing - Groq](#5-viral-marketing)
  - [6. Viral Loops - Gamma](#6-viral-loops)
- [**Content & Brand**](#content--brand)
  - [7. Search Engine Optimization (SEO) - Jasper](#7-search-engine-optimization-seo)
  - [8. Content Marketing - Google DeepMind](#8-content-marketing)
  - [9. Short-Form Video & Audio - Blotato](#9-short-form-video--audio)
  - [10. Public Relations (PR) - Anthropic](#10-public-relations-pr)
  - [11. Unconventional PR - Bolt](#11-unconventional-pr)
  - [12. Speaking Engagements - LangChain](#12-speaking-engagements)
- [**Paid Acquisition**](#paid-acquisition)
  - [13. Search Engine Marketing (SEM) - Writesonic](#13-search-engine-marketing-sem)
  - [14. Social & Display Ads - Copy.ai](#14-social--display-ads)
- [**Targeted Acquisition**](#targeted-acquisition)
  - [15. Sales - Glean](#15-sales)
  - [16. Email Marketing - Rewind AI](#16-email-marketing)
  - [17. Targeting Blogs - beehiiv](#17-targeting-blogs)
- [**Ecosystem & Partnerships**](#ecosystem--partnerships)
  - [18. Cloud Marketplaces - Pinecone](#18-cloud-marketplaces)
  - [19. Influencer & Creator Ecosystems - Runway](#19-influencer--creator-ecosystems)
  - [20. Business Development - Mistral AI](#20-business-development)
  - [21. Affiliate Programs - AssemblyAI](#21-affiliate-programs)
  - [22. Existing Platforms - Ollama](#22-existing-platforms)
- [**Physical & High-Touch**](#physical--high-touch)
  - [23. Trade Shows - Together AI](#23-trade-shows)
  - [24. Offline Events - Luma](#24-offline-events)
  - [25. Offline Ads - Scale AI](#25-offline-ads)

---

## <a id="community--product"></a>Community & Product

| Channel | Description | Best For | Effort | Cost | Key Metrics | Trap to Avoid | Tools | Logo | Example | How They Used It |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :---: | :--- | :--- |
| <a id="1-product-led-growth-plg"></a>**Product-Led Growth (PLG)** | The product itself drives user acquisition through a compelling free tier or self-service trial. | All (esp. B2B, DevTool) | **High** | **Medium** | Activation Rate, Free-to-Paid % | Giving away too much value in the free tier, leaving no compelling reason to upgrade. | Pendo, Amplitude | <img src="logos/perplexity.ai/perplexityai.png" width="48"> | [Perplexity AI](https://perplexity.ai) | Offered a powerful, free search product that became an indispensable utility, driving users to their paid "Pro" tier. |
| <a id="2-community-led-growth"></a>**Community-Led Growth** | Fosters a vibrant community (e.g., on Discord) that becomes the primary engine for feedback, support, and organic growth. | DevTool, B2C | **Medium** | **Low** | Active Members (DAU/MAU), Contributions | Treating the community like a broadcast channel. It's a two-way street; listen more than you talk. | Discord, Slack | <img src="logos/langchain.com/langchaincom.png" width="48"> | [LangChain](https://langchain.com) | Built one of the most active Discord servers in AI, making it the central hub for developers to learn and get help. |
| <a id="3-waitlist-hype"></a>**Waitlist Hype**| Builds massive anticipation and an initial user base before launch through an exclusive, often viral, waitlist. | B2C, DevTool| **High**| **Medium**| Waitlist Velocity, Social Mentions| A buggy or underwhelming launch day experience that destroys all the pre-built anticipation. | Viral Loops, Typeform| <img src="logos/robinhood.com/robinhoodcom.png" width="48">| [Robinhood](https://robinhood.com)| Built a waitlist of nearly 1 million users by gamifying referrals, letting users move up the line for early access. |
| <a id="4-engineering-as-marketing"></a>**Engineering as Marketing** | Builds free tools and open-source models that solve problems for developers, creating a funnel to paid products. | DevTool, B2B | **Medium** | **Low** | # of Stars/Forks, # of API calls | Building a cool tool that doesn't solve a painful, validated problem for your target audience. | GitHub, Vercel | <img src="logos/together.ai/togetherai.png" width="48"> | [Together AI](https://www.together.ai) | Released high-quality open-source models and an inference stack, establishing credibility and attracting developers to their paid API. |
| <a id="5-viral-marketing"></a>**Viral Marketing** | Designs the product where performance or output is so impressive users are compelled to share it, creating organic buzz. | DevTool, B2B, B2C | **Medium** | **Low** | Demo Shares, Social Mentions | Confusing a one-time viral spike with a sustainable, product-driven growth loop. | X, Built-in Demos | <img src="logos/groq.com/groqcom.png" width="48"> | [Groq](https://groq.com) | Their public demo showcasing mind-blowing inference speed went viral on X, generating massive developer interest overnight. |
| <a id="6-viral-loops"></a>**Viral Loops** | Builds self-perpetuating mechanisms into the product, such as referral bonuses or collaborative features. | B2C, B2B | **Medium** | **Low** | Referral Invites Sent, New Users | Asking for a referral before the user has experienced the core "aha!" moment of your product. | ReferralCandy, PartnerStack | <img src="logos/gamma.app/gammaapp.png" width="48"> | [Gamma](https://gamma.app) | Offered users extra credits for referring new users, creating a simple, effective incentive loop to drive growth. |

## <a id="content--brand"></a>Content & Brand

| Channel | Description | Best For | Effort | Cost | Key Metrics | Trap to Avoid | Tools | Logo | Example | How They Used It |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--

---

## Founders Kit Curated Startup Operations Map

# Founders Kit ⚙️

> A curated collection of essential resources, tools, and playbooks to help founders build, launch, and scale startups successfully.

[![GitHub stars](https://img.shields.io/github/stars/avinash201199/founders-kit?style=social)](https://github.com/avinash201199/founders-kit)
[![GitHub forks](https://img.shields.io/github/forks/avinash201199/founders-kit?style=social)](https://github.com/avinash201199/founders-kit/network)
[![GitHub watchers](https://img.shields.io/github/watchers/avinash201199/founders-kit?style=social)](https://github.com/avinash201199/founders-kit/watchers)
[![GitHub issues](https://img.shields.io/github/issues/avinash201199/founders-kit)](https://github.com/avinash201199/founders-kit/issues)
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](http://makeapullrequest.com)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

<img width="1280" height="543" alt="image" src="https://github.com/user-attachments/assets/74defc00-9e63-4e2b-adc2-c4db45e2bc24" />


## About

Building a startup is hard. Finding the right tools shouldn't be.

This repository is a curated directory of essential resources for every stage of your startup journey -> from ideation to scaling. Whether you're a first-time founder or a serial entrepreneur, you'll find tools for product development, marketing, fundraising, team management, and everything in between.

## StartupsMap

[StartupsMap](https://startupsmap.co.in/) is an interactive platform to discover and explore startups across cities and locations.

**Founders:** List your startup on StartupsMap and get discovered by the growing startup community.

🌐 [List Your Startup](https://startupsmap.co.in/)

##  Who Is This For?

- **Founders & Co-founders** - Building your startup from scratch
- **Product Managers** - Developing and launching products
- **Developers** - Building MVPs and technical infrastructure
- **Marketers** - Growing and scaling user acquisition
- **Designers** - Creating beautiful user experiences
- **Anyone** interested in the startup ecosystem

##  What's Inside?

This collection includes:

- **Learning Resources** - Books, courses, essays, and videos from industry leaders
- **Tools & Software** - SaaS products, development tools, and automation platforms
- **Funding Resources** - Guides, angel directories, and pitch deck examples
- **Communities** - Online forums and networks to connect with other founders
- **Design Assets** - UI kits, icon libraries, and stock resources
- **Analytics & Data** - Tools to measure and optimize your metrics
- **Startup Programs** - Credits and deals from major platforms (AWS, Google Cloud, etc.)
- **Marketing Channels** - Places to launch and promote your product

## Quick Start

1. **Browse by Category** - Use the table of contents below to jump to specific sections
2. **Search** - Press `Ctrl+F` (or `Cmd+F` on Mac) to find specific tools
3. **Bookmark** - Star this repo to keep it handy
4. **Contribute** - Found something useful? Add it via pull request!
5. **Submit Your Product** - Add your startup to [Product Directory](Product.md) using [Product Submission Guide](PRODUCT_SUBMISSION.md)

## 📋 Table of Contents

- [Product Directory](Product.md)
- [Product Submission Guide](PRODUCT_SUBMISSION.md)
- [Learning & Knowledge](#learning--knowledge)
- [Courses & Videos](#courses--videos)
- [Podcasts](#podcasts)
- [Inspiration & Discovery](#inspiration--discovery)
- [Company Building](#company-building)
- [Customer Development](#customer-development)
- [Incubators & Accelerators](#incubators--accelerators)
- [Communities](#communities)
- [Fundraising](#fundraising)
- [Website & Hosting](#website--hosting)
- [Design Tools](#design-tools)
- [Stock Resources](#stock-resources)
- [AI Tools](#ai-tools)
- [Content & SEO](#content--seo)
- [Automation & Backend](#automation--backend)
- [Payments](#payments)
- [Documentation](#documentation)
- [Email & Newsletters](#email--newsletters)
- [CRM & Support](#crm--support)
- [Analytics & Data](#analytics--data)
- [Marketing Tools](#marketing-tools)
- [User Feedback](#user-feedback)
- [User Engagement](#user-engagement)
- [Media & Video](#media--video)
- [Team Management](#team-management)
- [No-Code Tools](#no-code-tools)
- [Affiliates & Referrals](#affiliates--referrals)
- [Monitoring & Logging](#monitoring--logging)
- [Miscellaneous Tools](#miscellaneous-tools)
- [Startup Programs & Credits](#sta
