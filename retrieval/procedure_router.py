"""Deterministic Keyword-Hint, Decision-Tree & NEC Procedure Router for VBI."""
from __future__ import annotations

import re
from typing import Any, Dict, List


ARCHETYPES: List[Dict[str, Any]] = [
    {
        "id": "legacy_diversification",
        "title": "Legacy-to-Tech / Cross-Industry Diversification",
        "keywords": [
            "dairy", "laptop", "legacy", "traditional", "diversify", "diversification",
            "new industry", "unrelated", "fleet", "credit card", "fintech", "ceramic",
            "cookware", "kitchen", "odm", "oem", "sub-brand", "capability transfer",
        ],
        "decision_path": (
            "Map Core Assets (distribution, trust, cashflow, suppliers) -> Test Ownership Test & Better-Off Test -> "
            "If high consumer trust + new tech HW: Ring-Fence Sub-Brand + Partner ODM/White-Label -> "
            "Pick Beachhead Wedge (existing B2B/rural base) -> Bundle Financing/SaaS Lock-In -> Pilot 20-100 units."
        ),
        "sop": [
            "T+0..15%: Name non-transferable traps (brand mismatch, zero engineering team) and transferable moats (channel, credit, suppliers).",
            "T+15..35%: Choose Buy/Partner/ODM over greenfield factory; ring-fence a fresh sub-brand identity.",
            "T+35..65%: Define 1 beachhead segment + bundle financing/service via existing hubs (e.g. collection centers / fleet depots).",
            "T+65..100%: Model BOM/Landed/Channel Margin + Working Capital gap + 30/90-day kill switch.",
        ],
        "formulas": "Landed Cost = FOB + Freight + BCD Duty + GST(ITC); Margin Cushion = ASP - Landed - Dealer(8-15%) - Warranty(2-4%); CCC = DIO + DSO - DPO",
        "traps": [
            "Literal gimmicks (e.g. cooling milk inside laptop).",
            "Building greenfield factories instead of ODM/OEM partnerships.",
            "Polluting core legacy brand or ignoring 90-day electronics working-capital gap.",
        ],
    },
    {
        "id": "crisis_turnaround",
        "title": "Corporate / Startup Crisis & Turnaround",
        "keywords": [
            "crisis", "turnaround", "losses", "burn", "runway", "layoffs", "bleed",
            "bleeding", "recover", "failing", "distress", "pr issue", "outage", "default",
        ],
        "decision_path": (
            "Runway = Cash / Net Burn -> If Runway < 6m: Emergency Cash Triage (freeze capex, renegotiate DPO, cut losing SKUs) -> "
            "Contain -> Communicate -> Recover -> Lock 30/60/90d Owners & Stop-Loss Triggers."
        ),
        "sop": [
            "T+0..15%: Restate crisis root cause vs symptom; list cash, burn, obligations; compute exact runway months.",
            "T+15..40%: Pick 1 immediate cash lever (cut negative-CM SKUs/channels) + 1 revenue protection lever.",
            "T+40..75%: Contain (48h fix) -> Communicate (named spokesperson + stakeholder memo) -> Recover (90-day milestones + DRI owners).",
            "T+75..100%: Prepare defense of trade-offs and kill-switch metrics.",
        ],
        "formulas": "Runway (mo) = Cash / Net Monthly Burn; Burn Multiple = Net Burn / Net New ARR; Default Alive iff Profitable before Cash = 0",
        "traps": [
            "Vague 'boost marketing' fixes without INR impact or runway math.",
            "Ignoring negative-contribution growth acceleration.",
            "No named Incident Commander, timeline, or fallback plan.",
        ],
    },
    {
        "id": "unit_econ_bleed",
        "title": "Profitability & Unit Economics Repair",
        "keywords": [
            "unit economics", "margin", "cac", "ltv", "payback", "contribution", "cogs",
            "profitability", "roas", "mer", "rto", "quick commerce", "dark store", "discount",
            "mix shift", "break-even", "burn", "cash flow", "working capital",
        ],
        "decision_path": (
            "Check Contribution Margin (CM = Price - VarCost) -> If CM <= 0: STOP scaling, fix pricing/COGS/RTO -> "
            "Check LTV:CAC (>=3x) & Payback (<=18m) -> Check Working Capital (CCC = DIO + DSO - DPO) -> Cut bottom 20% SKUs."
        ),
        "sop": [
            "Decompose P&L Bridge: ASP - COGS = GP; GP - Variable S&M/RTO/Payment = CM; CM - Fixed = EBITDA.",
            "Test 3 profitability patterns: Revenue Mix Shift, Cost Inflation Lag, or Fixed-Cost Deleverage.",
            "Quantify working capital cash lockup: WC Gap = (CCC / 365) * Annual COGS/Rev.",
            "Rank top 3 INR-per-unit levers and model +/-20% sensitivity.",
        ],
        "formulas": "CM = ASP - COGS - Freight - Payment - RTO; LTV = (ARPU * GM%)/Churn; BE Units = Fixed Cost / CM per unit; CCC = DSO + DIO - DPO",
        "traps": [
            "Using Revenue instead of Gross Margin inside LTV.",
            "Confusing GMV or platform ROAS with Marketing Efficiency Ratio (MER) or recognized revenue.",
            "Ignoring COD RTO% (15-30% India) or warranty/shrinkage reserves.",
        ],
    },
    {
        "id": "market_sizing_guesstimate",
        "title": "Market Sizing & Indian Guesstimate Triangulation",
        "keywords": [
            "tam", "sam", "som", "market size", "market sizing", "guesstimate", "how many",
            "estimate", "demand", "penetration", "tier-2", "tier-3", "india market",
        ],
        "decision_path": (
            "Run Top-Down (Macro * Filters) + Bottom-Up (Customers * Frequency * Ticket * Margin) + "
            "Capacity-Constrained (Supply bottlenecks) -> Triangulate within 20-30% -> State SOM realistic 1-3%."
        ),
        "sop": [
            "State formula upfront before numbers; separate India Urban Tier-1 (~150M) vs Tier-2/3 (~350M) vs Rural (~900M).",
            "Compute Bottom-Up core driver equation with explicit household/income/smartphone/willingness filters.",
            "Cross-check against Supply/Capacity ceiling (factories, dark stores, sales reps).",
            "Sensitize top 2 drivers and label every assumption cleanly.",
        ],
        "formulas": "Bottom-Up TAM = Target Entities * Adoption% * Frequency/yr * ASP; India Baseline: 1.43B pop, ~330M HH (4.3/HH), ~28-35% urban",
        "traps": [
            "Claiming 5-10% TAM capture in Year 1 without distribution math.",
            "Mixing USD global ARPU with Tier-2/3 Indian purchasing power.",
            "Single-method sizing with zero sanity check.",
        ],
    },
    {
        "id": "b2b_sponsor_pitch",
        "title": "B2B Sponsorship, Enterprise Sales & BATNA Negotiation",
        "keywords": [
            "sponsor", "sponsorship", "partnership", "outreach", "b2b", "enterprise", "pilot",
            "acv", "negotiation", "batna", "zopa", "meso", "moU", "activation", "footfall",
        ],
        "decision_path": (
            "Quantify Audience Profile -> Package Measurable Deliverables (Leads, Footfall, Content, Stall, Exclusivity) -> "
            "Define BATNA + Reservation Price + ZOPA -> Anchor on ROI/CPL vs generic 'funding request' -> Deploy MESO tiers."
        ),
        "sop": [
            "T+0..15%: Identify sponsor's true objective (hiring talent, app installs, product sampling, B2B leads, branding).",
            "T+15..45%: Build 3-tier ROI package (Title / Gold / Stalls) with guaranteed Cost-Per-Lead / Impressions math.",
            "T+45..75%: Prep 3-line cold email/WhatsApp + 5-min pitch + BATNA walk-away threshold & conditional concessions.",
            "T+75..100%: Commit to post-event ROI report within 7 days of event.",
        ],
        "formulas": "Sponsor CPL = Sponsorship INR / Qualified Leads; Pipeline Coverage >= 3x Quota; Never concede without conditional trade ('If X then Y')",
        "traps": [
            "Begging 'please support our college fest' instead of selling measurable audience ROI.",
            "Offering unfocused logo placement without exclusive category rights or lead capture.",
            "Unilateral discounting during live negotiation.",
        ],
    },
    {
        "id": "guerrilla_zero_budget_gtm",
        "title": "Zero-Budget Guerrilla GTM & Bullseye Channel Sprint",
        "keywords": [
            "gtm", "go-to-market", "zero budget", "guerrilla", "traction", "growth", "acquisition",
            "viral", "campus fest", "marketing", "channels", "cold start", "marketplace", "waitlist",
        ],
        "decision_path": (
            "List 3 Free Owned Assets (groups, alumni, offline stalls) -> Outer Ring (Bullseye 25 channels) -> "
            "Test Top 3 in 48h -> Single-Player Tool / Seed Constrained Side first -> Double down on 1 winner."
        ),
        "sop": [
            "Identify organic beachhead community (campus WhatsApp, trade hubs, niche creators) before paid ads.",
            "Design 1 zero-cash referral/viral wedge (give access/perk for bringing 2 peers).",
            "Instrument 3 metrics: Activation Rate, K-factor/Referral Share, Day-7 Retention.",
            "Kill channels failing CAC or conversion threshold within 7 days.",
        ],
        "formulas": "Viral K-factor = Invites per User * Conversion%; Payback < 1 cycle; Liquidity Fill Rate = Matched Demand / Total Demand",
        "traps": [
            "Splitting tiny budget across 6 channels instead of Bullseye focus on 1.",
            "Tracking impressions/likes instead of activated users or transactions.",
            "For two-sided marketplaces: scaling demand ads before supply liquidity works.",
        ],
    },
    {
        "id": "nec_live_simulations_bid_ipl_labyrinth",
        "title": "NEC Finals Live Simulations (Bid & Build, IPL Auction, Labyrinth)",
        "keywords": [
            "bid & build", "bid and build", "ipl auction", "auction", "labyrinth", "deciphering the labyrinth",
            "simulation", "bidding", "purse", "stop-loss", "squid game", "corporate duel",
        ],
        "decision_path": (
            "Freeze Budget P & Mandatory Slots S -> Score Every Asset V_i = Impact * Scarcity -> "
            "Compute Max Bid Ceiling = 0.75..0.85 * V_i (preserve Reserve = MinBase * RemainingSlots) -> "
            "Never cross ceiling (Winner's Curse) -> Enforce Stop-Loss / Walk-Away."
        ),
        "sop": [
            "Assign 1 Lead Bidder (speaks), 1 Purse/Slot Tracker (live spreadsheet), 1 Rival Watcher before round starts.",
            "In Bid & Build: compute Private Value V = P(win)*Rev - BuildCost - WC_lockup; optimal bid ~ (1 - 1/n)*V.",
            "In IPL Auction: protect core balance; let rivals overpay early so you buy undervalued tier-2 assets late.",
            "In Labyrinth/Strategy games: map feedback loops and take reversible probes before locking scarce capital.",
        ],
        "formulas": "Max Bid = Purse - Reserve(Remaining Slots * Base Price); Sealed Bid Shade b* = V * (1 - 1/n); Walk Away if b > 0.85 * V",
        "traps": [
            "Ego bidding above max ceiling and getting stranded with empty purse.",
            "Ignoring remaining mandatory roster slots or MOQ cash lockup in Build phase.",
            "Multiple teammates shouting conflicting bids simultaneously.",
        ],
    },
    {
        "id": "ecell_impact_and_ops",
        "title": "NEC E-Cell Impact Defense & Campus Operations Crisis",
        "keywords": [
            "e-cell", "ecell", "nec", "iit bombay", "annual report", "head start", "ignite propel",
            "venture quest", "eureka", "illuminate", "campus", "speaker", "venue", "judging", "finals",
        ],
        "decision_path": (
            "Map NEC Funnel (Awareness -> Ideation/Eureka -> Prototype/Venture Quest -> Registered Startup) -> "
            "Show Quantified Evidence (Attendance logs, YoY %, Sponsorship Autonomy %, Succession SOPs) -> "
            "For Live Ops Crisis: Protect flagship anchor, cut non-core filler, assign DRI."
        ),
        "sop": [
            "Quantify 6-month baseline vs outcome: active team, events, footfall, startup conversions, INR raised.",
            "Attach verification proof mindset: baselines, sources, post-event surveys, and failures fixed.",
            "Present 6-12 month succession roadmap (three concrete bets + owners + target metrics).",
            "Follow live IIT Bombay organiser instructions first (public past rubrics are indicative, not guarantees).",
        ],
        "formulas": "Conversion Funnel = Ideas -> Validated -> MVPs -> Funded/Incubated; Financial Autonomy = Sponsor INR / Total Event Spend",
        "traps": [
            "Vanity metrics (Instagram followers or raw registrations without attendance/conversion).",
            "Hiding failed events instead of showing what you learned and fixed.",
            "Claiming unverified NEC official weights or inventing statistics.",
        ],
    },
    {
        "id": "india_regulatory_and_integrity",
        "title": "India Regulatory Gate (RBI / BIS / FSSAI / DPIIT) & Financial Integrity",
        "keywords": [
            "rbi", "bis", "fssai", "dpiit", "legal metrology", "gst", "customs", "duty", "compliance",
            "regulation", "fraud", "gmv", "recognized revenue", "vanity metric", "data privacy", "dpdp",
        ],
        "decision_path": (
            "Map Regulated Activity (Payments/Lending -> RBI PA/DLG; Electronics HW -> BIS CRS; Food -> FSSAI; "
            "Packaged -> Legal Metrology; Tax -> DPIIT) -> Verify Partner vs Direct License -> "
            "Audit GMV vs Net Revenue vs Cash Collected vs Contribution."
        ),
        "sop": [
            "Identify exact statutory trigger before claiming launch speed (electronics need BIS; credit needs NBFC/bank partner under RBI).",
            "Use licensed BaaS/NBFC/co-lending/manufacturing partners in Phase 1 rather than 18-month license delays.",
            "Separate GMV from Net Recognized Revenue (take-rate) and Cash Inflow on every slide.",
            "Verify GST Input Tax Credit vs blocked credit and warranty/recall reserves.",
        ],
        "formulas": "Net Revenue (Marketplace) = GMV * Take Rate%; Gross Cash Realized != Recognized Revenue != GMV",
        "traps": [
            "Launching hardware/fintech/food without naming licensing path or NBFC/ODM compliance owner.",
            "Pitching GMV as company revenue or ignoring GST/customs BCD landed impact.",
            "Skipping DPDP / user consent or KYC obligations.",
        ],
    },
    {
        "id": "pricing_moat_and_saas",
        "title": "Pricing Power, Competitive Moat & SaaS Scale Engine",
        "keywords": [
            "pricing", "price war", "monopoly", "undercut", "moat", "7 powers", "porter", "blue ocean",
            "errc", "positioning", "category", "saas", "nrr", "churn", "rule of 40", "freemium", "hybrid",
        ],
        "decision_path": (
            "Diagnose Threat (Price-cut vs Category Commoditization) -> Never blanket-cut price across all SKUs -> "
            "Compute Break-Even Volume Loss for price move -> Build 7 Powers Moat / Blue Ocean ERRC + Hardware->SaaS Subsidy Payback."
        ),
        "sop": [
            "Compute Pricing Elasticity Tolerance: Allowed Vol Loss = x / (m + x) for x% hike at m% CM.",
            "Apply Blue Ocean ERRC Grid (Eliminate / Reduce / Raise / Create) + April Dunford 5-component positioning.",
            "For Price Wars: defend core segment with value bundle / ring-fenced flanker brand, not margin suicide.",
            "For SaaS / Hybrid HW+SaaS: track NRR >= 105%, Magic Number >= 0.75, Rule of 40 >= 40, Device Subsidy Payback < 12m.",
        ],
        "formulas": "Break-Even Price Cut Vol Lift = (-x) / (m + x); NRR = (Start + Expansion - Contraction - Churn)/Start; Rule of 40 = Growth% + EBITDA%",
        "traps": [
            "Matching a competitor's deep discount across 100% of SKUs.",
            "Subsidizing hardware upfront without contractual recurring SaaS lock-in.",
            "Claiming 'no competition' instead of naming the customer's current alternative.",
        ],
    },
    {
        "id": "pitch_gd_quiz_rapid",
        "title": "60-Sec Expo Pitch, GD Consensus, Linear Quiz & 48h MVP Sprint",
        "keywords": [
            "60 sec", "60-second", "elevator pitch", "expo", "gd", "group discussion", "quiz",
            "crossword", "mvp", "prototype", "15 min", "30 min", "pitch deck", "jury", "q&a",
        ],
        "decision_path": (
            "60s Pitch: Hook(10s)->Solution(15s)->Proof/Metric(15s)->Ask/CTA(15s)->Buffer(5s) | "
            "GD: Frame MECE(0-1m)->1 Point+Example->Synthesize Names->Close Consensus | "
            "Quiz: 30s/Q linear lock, zero blank regret."
        ),
        "sop": [
            "Keep one clean assertion per slide read aloud under 20s; prepare static fallback screenshots.",
            "In Jury Q&A use 4-step defense: Direct Answer -> Evidence / Labeled Assumption -> Trade-Off -> Mitigation.",
            "In Quiz/Crossword: split domain experts (Finance/Unicorns/Strategy/Policy), lock high-confidence answers fast.",
            "In MVP sprint: build ONLY the 1 core workflow wedge; validate with 3-5 Mom-Test interviews before code.",
        ],
        "formulas": "60s Pitch Pacing = 10s Hook + 15s Value + 15s Proof + 15s Ask + 5s Close; Rule of 72 = 72/r years to double",
        "traps": [
            "Overrunning 60s pitch or ending with no concrete ask.",
            "Dominating or interrupting in GD without synthesizing peers' names/points.",
            "Spending 3 minutes stuck on 1 non-reversible linear quiz question.",
        ],
    },
]


KEYWORD_TRIGGERS: List[Dict[str, str]] = [
    {"kw": "ltv:cac / payback", "hint": "LTV = ARPU*GM%/Churn (>=3x CAC); Payback = CAC/(ARPU*GM%) <=18m"},
    {"kw": "ccc / working capital / dso / dio / dpo", "hint": "CCC = DIO + DSO - DPO; WC Gap = CCC/365 * Cost; HW ~90d vs FMCG negative"},
    {"kw": "moq / odm / oem / landed cost", "hint": "Landed = FOB+Freight+Duty+GST; avoid tooling NRE until >5k unit demand"},
    {"kw": "rto / d2c / mer / roas", "hint": "Track Blended MER (Total Rev/Ad Spend >=2.5x), not vanity ROAS; India COD RTO 15-30%"},
    {"kw": "nrr / churn / rule of 40 / magic number", "hint": "NRR >=105%, Rule of 40 = Growth%+EBITDA%, Burn Multiple <1.5"},
    {"kw": "pricing / price war / discount", "hint": "Allowed vol change x/(m+x); protect margin floor via ring-fenced flanker SKU"},
    {"kw": "gmv vs revenue", "hint": "Recognized Revenue = GMV * Take Rate%; never equate GMV to top-line revenue"},
    {"kw": "cold start / marketplace", "hint": "Seed constrained supply in 1 micro-geo or single-player SaaS wedge first"},
    {"kw": "bid & build / ipl auction", "hint": "Reserve = MinBase*SlotsLeft; Walk away at >0.80-0.85x Private Value V"},
    {"kw": "crisis / turnaround / runway", "hint": "Runway = Cash/NetBurn; Contain (48h) -> Communicate (1 voice) -> Recover (90d DRI)"},
]


def route_query_procedures(query: str, max_matches: int = 3) -> Dict[str, Any]:
    """Match user query to procedural archetypes, decision trees, and keyword triggers."""
    q_low = (query or "").lower()
    tokens = set(re.findall(r"[a-z0-9_+%-]+", q_low))

    scored: List[tuple[int, Dict[str, Any], List[str]]] = []
    for arch in ARCHETYPES:
        hits: List[str] = []
        score = 0
        for kw in arch["keywords"]:
            if " " in kw or "-" in kw:
                if kw in q_low:
                    score += 3
                    hits.append(kw)
            elif kw in tokens or kw in q_low:
                score += 2
                hits.append(kw)
        if score > 0:
            scored.append((score, arch, hits))

    scored.sort(key=lambda x: (-x[0], x[1]["id"]))
    matched = [
        {
            "id": a["id"],
            "title": a["title"],
            "score": sc,
            "matched_keywords": hits[:8],
            "decision_path": a["decision_path"],
            "sop": a["sop"],
            "formulas": a["formulas"],
            "traps": a["traps"],
        }
        for sc, a, hits in scored[:max_matches]
    ]

    # Always provide a fallback general diagnostic scaffold if nothing strongly matched
    if not matched:
        matched = [
            {
                "id": "universal_case_diagnostic",
                "title": "Universal Entrepreneurship & Case Diagnostic Router",
                "score": 1,
                "matched_keywords": ["diagnose", "first-principles"],
                "decision_path": (
                    "Diagnose Root Constraint (Market vs Product vs Messaging vs Distribution vs Pricing/Unit Econ) -> "
                    "Separate Facts / Assumptions / Unknowns -> Quantify Unit Contribution & Cash Cycle -> Pick 1 Beachhead + 90d DRI Plan."
                ),
                "sop": [
                    "Step 1: State goal, constraint, and core metric spine upfront.",
                    "Step 2: Apply 5-Failure-Mode filter (Market/Product/Messaging/Distribution/Pricing) before recommending spend.",
                    "Step 3: Size demand bottom-up, check unit CM > 0 & CCC cash impact, and defend top 3 risks.",
                ],
                "formulas": "CM = Price - Variable Cost; LTV:CAC >= 3; CCC = DSO + DIO - DPO; BE Units = Fixed / CM",
                "traps": [
                    "Solving a distribution or messaging flaw by building extra product features.",
                    "Confusing revenue/GMV with positive contribution margin.",
                ],
            }
        ]

    trigger_hints = [
        t for t in KEYWORD_TRIGGERS
        if any(part.strip() in q_low for part in re.split(r"[/,]", t["kw"]))
    ][:5]

    return {
        "query": query,
        "matched_archetypes": matched,
        "trigger_hints": trigger_hints,
    }


def format_procedure_context(routed: Dict[str, Any]) -> str:
    """Format compact procedural memory block for LLM system/user injection."""
    lines = ["[VBI PROCEDURAL ROUTER & DECISION-TREE HINTS]"]
    for idx, m in enumerate(routed.get("matched_archetypes", []), start=1):
        lines.append(f"{idx}. Archetype: {m['title']} (Triggers: {', '.join(m['matched_keywords'])})")
        lines.append(f"   Flowchart: {m['decision_path']}")
        lines.append(f"   SOP: {' | '.join(m['sop'])}")
        lines.append(f"   Math: {m['formulas']}")
        lines.append(f"   Avoid: {' ; '.join(m['traps'])}")
    if routed.get("trigger_hints"):
        lines.append("Triggered Keyword Benchmarks:")
        for th in routed["trigger_hints"]:
            lines.append(f"- {th['kw']}: {th['hint']}")
    return "\n".join(lines)
