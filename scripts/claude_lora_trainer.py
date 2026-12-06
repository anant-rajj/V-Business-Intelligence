#!/usr/bin/env python3
"""End-to-end dataset builder, MLX LoRA trainer, fuser, and RAG reindex runner
for V-Business-Intelligence (scripts/claude_lora_trainer.py).
"""

from __future__ import annotations

import argparse
import gc
import json
import os
import random
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

DEFAULT_PROJECT_ROOT = Path("/Users/anantraj/Desktop/NECCC/V-Business-Intelligence")
SYSTEM_PROMPT = "You are V Business Intelligence specialist assistant."

BASE_MODEL_REL = "models/mlx/Qwen2.5-1.5B-Instruct-4bit"
DATASET_DIR_REL = "datasets/youtube_blogs_vlogs_master"
ADAPTER_PATH_REL = "models/mlx/adapter_vbi_yt_blogs_v2"
FUSED_MODEL_REL = "models/mlx/vbi-yt-blogs-1.5b-4bit"

UNLOAD_URL = "http://127.0.0.1:8001/api/models/unload"
REINDEX_URL = "http://127.0.0.1:8001/api/knowledge/reindex"

TEST_BUSINESS_QUESTION = (
    "How should an early-stage Indian startup founder combine a YouTube/vlog "
    "content engine with strict unit economics (CAC payback under 6 months) "
    "and convert that traction into a winning IIT Bombay NEC submission?"
)


CURATED_DOMAIN_QA: list[tuple[str, str]] = [
    # --- Business Models ---
    (
        "How do you evaluate whether a SaaS business model has strong compounding economics versus disguised services revenue?",
        "Check gross margin after hosting, third-party APIs, and onboarding support: pure SaaS should exceed 75-80%, while disguised services drop below 60%. Verify net revenue retention (NRR > 110% in mid-market/enterprise) and confirm customer acquisition costs are decoupled from headcount growth via self-serve or repeatable playbooks.",
    ),
    (
        "When should a startup switch from a freemium model to a reverse trial or time-boxed free trial?",
        "Switch away from perpetual freemium when free users consume high compute/support without organic virality, or when free-to-paid conversion sits below 2%. A 14-day reverse trial exposes users to full paid workflows upfront and triggers clear loss-aversion upgrades once teams embed data into the product.",
    ),
    (
        "What makes a B2B2C marketplace business model defensible against disintermediation?",
        "Embed workflow utilities (escrow, invoicing, compliance, scheduling, or verified reputation scores) that carry value beyond the initial match. Charge take rates only on transactions where trust, financing, or discovery remains high-friction, and build multi-tenant liquidity so neither side can replicate match speed off-platform.",
    ),
    (
        "How should creators structure a media-to-product business model without relying solely on AdSense?",
        "Treat YouTube/vlogs as zero-CAC top-of-funnel distribution, capture owned audience via newsletter or WhatsApp/Discord communities, and monetize higher up the value ladder: digital playbooks/cohorts (70-85% margin), B2B sponsorships tied to qualified pipeline, or vertical SaaS/D2C products built around recurring audience pain points.",
    ),
    (
        "How do usage-based pricing and seat-based pricing compare for AI-native B2B products?",
        "Seat-based pricing breaks when AI reduces headcount needed per workflow. Hybrid pricing—a base platform fee for predictable ARR plus metered credits/outcomes tied to documents processed, leads enriched, or tasks resolved—aligns price with value delivered while protecting gross margins against LLM inference spikes.",
    ),
    (
        "What are the core risks of a low-margin D2C e-commerce business model in India?",
        "High return-to-origin (RTO) rates on Cash-on-Delivery orders (often 20-35%), rising Meta/Google CPMs, and working capital lockup in inventory crush contribution margin. Winning Indian D2C brands push prepaid share above 70%, bundle SKUs to lift AOV above INR 1,200, and drive 35%+ 90-day repeat purchase rates.",
    ),
    (
        "How do you design a high-retention subscription business model for SMBs?",
        "Become the system of record for daily cash flow, billing, inventory, or customer communication so switching incurs operational friction. Offer annual plans at a 15-20% discount to eliminate monthly churn volatility and finance acquisition upfront.",
    ),
    (
        "What distinguishes a platform business model from an aggregator business model?",
        "Platforms (e.g., Shopify) provide tools for suppliers to own customer relationships and scale independently, earning SaaS + payments take. Aggregators (e.g., Uber, Zomato) commoditize supply, own the end-customer relationship, standardize UX, and monetize via higher marketplace take rates.",
    ),
    (
        "When does a productized service make a better starting business model than building software first?",
        "Use a productized service when domain workflows are messy, customer willingness-to-pay is proven, and you lack capital for 6 months of R&D. Deliver the outcome manually with scripts/AI under a fixed monthly retainer, document every edge case, and automate the repetitive 80% into software.",
    ),
    (
        "How do razor-and-blade economics work in modern hardware-enabled startups?",
        "Sell the core hardware near breakeven (or positive CM1) to maximize installed base velocity, then monetize high-margin consumables, telemetry SaaS, or maintenance contracts. Ensure the recurring attach rate exceeds 75% and consumables are protected by proprietary calibration, IP, or seamless auto-replenishment.",
    ),
    # --- YouTube / Vlog Founder Case Studies ---
    (
        "How can a solo founder use 'Building in Public' YouTube vlogs to acquire their first 100 B2B customers?",
        "Document specific customer problems solved, architecture trade-offs, and before/after metrics rather than generic lifestyle vlogs. Each episode should demonstrate product authority, end with a frictionless CTA (waitlist, template download, or audit link), and turn viewers who share the exact pain into warm inbound demos.",
    ),
    (
        "What differentiates high-converting founder YouTube channels from pure entertainment channels?",
        "Entertainment channels optimize broad clickbait and watch time for AdSense, attracting low-intent viewers. Founder channels optimize depth, specificity, and buyer trust—narrow topics ('How we cut AWS bills 42%') get fewer views (5K-20K) but convert at 10-50x higher deal value into consulting, SaaS trials, or enterprise pilots.",
    ),
    (
        "In a YouTube founder case study, what metrics matter more than subscriber count for business intelligence?",
        "Track view-to-lead conversion rate, branded search lift, pipeline attribution from 'How did you hear about us?', average view duration on deep-dive tutorials, and revenue per 1,000 views (RPM including owned product sales), not vanity subscriber milestones.",
    ),
    (
        "How do vlog-first consumer brands like Gymshark or Chamberlain Coffee turn creator storytelling into retail distribution?",
        "They build parasocial trust and category identity years before heavy performance marketing, launch limited drops to manufacture scarcity and cash flow, use creator unboxing/behind-the-scenes vlogs as organic social proof, and leverage sell-through velocity to negotiate favorable retail shelf terms.",
    ),
    (
        "What is the 'Hub-Hero-Help' YouTube content architecture for startup founders?",
        "Help videos answer high-intent search queries ('how to calculate CAC payback') for evergreen SEO discovery; Hub videos are recurring weekly vlogs/teardowns that retain subscribers and build founder affinity; Hero videos are quarterly flagship launches, benchmark reports, or documentary-style case studies that trigger press and shares.",
    ),
    (
        "How should a founder structure the first 45 seconds of a business-focused YouTube video to prevent retention drop-off?",
        "Open with the concrete stakes or surprising metric within 5 seconds, establish immediate credibility (actual dashboard, real client result, or teardown asset), preview the exact 3-step roadmap viewers will learn, and cut intro music/logos completely.",
    ),
    (
        "Why do many founder blogs and vlogs stall after 15 episodes, and what operational system fixes it?",
        "They treat every video as a bespoke creative project without a repeatable production pipeline. Fix it with batch scripting from real sales/support calls, modular templates, a two-person edit/thumbnail loop, and repurposing one 15-minute long-form video into 5 Shorts, 1 LinkedIn carousel, and 1 newsletter.",
    ),
    (
        "How can Indian D2C and SaaS founders use Hinglish vs. English YouTube content strategically?",
        "Use English for global B2B SaaS, developer tools, and US/EU ACV deals where global search intent dominates. Use Hinglish or regional languages for mass Indian consumer brands, SMB tooling, and Tier-2/3 distribution where trust and relatability slash blended CAC by 40-60%.",
    ),
    (
        "What lesson can SaaS founders learn from Ahrefs' and Webflow's educational video strategy?",
        "Both built product-led academies where every tutorial solves an authentic practitioner problem using the product naturally as the vehicle—not a hard pitch. This turns support burden into an evergreen acquisition asset with near-zero marginal distribution cost.",
    ),
    (
        "How do you turn a YouTube comment section and viewer DMs into structured product discovery?",
        "Tag recurring viewer questions by workflow stage, run monthly polls on the Community tab to rank pain points, invite top commenters to 15-minute paid/incentivized discovery calls, and ship features directly addressing the top three objections voiced in comments.",
    ),
    # --- Startup Frameworks ---
    (
        "How do you apply the Jobs-to-be-Done (JTBD) framework during customer discovery interviews?",
        "Ask about the last time the user tried to get the job done rather than hypothetical future preferences. Map the Four Forces of Progress (Push of current pain, Pull of new solution, Anxiety of switching, Habit of status quo) to design onboarding that neutralizes anxiety and beats existing workarounds.",
    ),
    (
        "What are the rules of Rob Fitzpatrick's 'The Mom Test' for validating startup ideas?",
        "Talk about the customer's life instead of your idea, ask about specifics in the past instead of generics or opinions about the future, and talk less while listening more. A good interview ends with a concrete commitment—time, reputation (intro), or money—not compliments.",
    ),
    (
        "How do you measure true Product-Market Fit (PMF) quantitatively and qualitatively?",
        "Combine Sean Ellis's 40%+ 'very disappointed if the product disappeared' survey score with flattening cohort retention curves (D30/M6 retention stabilizing above zero) and organic word-of-mouth driving >30-40% of signups alongside falling sales cycle friction.",
    ),
    (
        "Explain the AARRR Pirate Metrics framework and which stage founders should fix first.",
        "AARRR stands for Acquisition, Activation, Retention, Revenue, and Referral. Fix Retention and Activation before scaling Acquisition; pouring paid traffic into a leaky bucket with poor Day-7/Day-30 retention burns cash and poisons word-of-mouth.",
    ),
    (
        "How does a Lean Canvas improve on a traditional 30-page business plan for pre-seed startups?",
        "A Lean Canvas compresses assumptions onto one page—Problem, Customer Segments, Unique Value Proposition, Solution, Channels, Revenue Streams, Cost Structure, Key Metrics, and Unfair Advantage—making the riskiest assumptions explicit so teams run weekly falsification experiments instead of writing fiction.",
    ),
    (
        "How should startups use the ICE or RICE prioritization framework without over-engineering roadmaps?",
        "Use RICE (Reach * Impact * Confidence / Effort) or ICE (Impact * Confidence * Ease) strictly to force explicit trade-offs among competing hypotheses every two weeks. Weight Confidence by verified customer evidence so founder gut-feel ideas without proof score lower than validated bottlenecks.",
    ),
    (
        "What is the 'Crossing the Chasm' strategy for B2B startups moving past early adopters?",
        "Early adopters buy vision and tolerate gaps; the early majority buys proven reliability and peer references. Cross the chasm by picking one tightly bounded beachhead vertical ('bowling pin'), delivering a 100% whole-product solution for that niche, and dominating it before expanding to adjacent verticals.",
    ),
    (
        "How do you run a Blue Ocean Strategy 'ERRC Grid' analysis for a crowded market?",
        "List every industry competition factor and decide what to Eliminate (costly legacy bloat), Reduce (over-engineered features), Raise (speed, transparency, UX), and Create (new value curves like instant self-serve or transparent pricing) to unlock uncontested demand.",
    ),
    (
        "What is the 'Minimum Viable Audience' vs. 'Minimum Viable Product' concept?",
        "Before perfecting code, define the smallest viable audience whose pain is urgent enough that they adopt an imperfect MVP. Serving 50 obsessive users deeply creates tighter feedback loops and stronger referrals than targeting 5,000 indifferent browsers.",
    ),
    (
        "How do you apply First-Principles thinking to cut startup operating costs and time-to-market?",
        "Strip away industry conventions ('you need a big sales team' or 'you need custom infra'), identify the fundamental constraints of physics, regulation, and customer value, and rebuild the minimum workflow using off-the-shelf tools, no-code, or pre-trained open models.",
    ),
    # --- Unit Economics ---
    (
        "How do you calculate LTV, CAC, LTV:CAC ratio, and CAC Payback Period accurately?",
        "CAC = (Sales + Marketing spend including salaries, agency fees, tools, and ad spend) / New paying customers acquired. LTV = (ARPU * Gross Margin %) / Monthly Revenue Churn (or ARPU * Gross Margin % * Avg Customer Lifespan). CAC Payback (months) = CAC / (Monthly ARPU * Gross Margin %). Target LTV:CAC >= 3:1 and payback < 12 months (< 6 months for SMB/D2C).",
    ),
    (
        "Why is using raw revenue instead of Gross Margin in LTV calculations a dangerous mistake?",
        "Raw revenue ignores COGS (hosting, inference, shipping, payment gateway fees, support). A startup with $100 ARPU, 40% gross margin, and $400 CAC has a 10-month payback, not 4 months—overstating LTV by 2.5x leads to fatal overspending on paid ads.",
    ),
    (
        "What is Contribution Margin (CM1, CM2, CM3) in e-commerce and consumer startups?",
        "CM1 = Net Revenue - COGS (product cost, packaging). CM2 = CM1 - fulfillment, shipping, RTO/returns, and payment fees. CM3 = CM2 - performance marketing spend. Positive CM3 proves each incremental order contributes cash toward fixed overhead.",
    ),
    (
        "What is the Burn Multiple and what benchmarks signal capital efficiency?",
        "Burn Multiple = Net Burn / Net New ARR in a given period. Under 1.0x is elite capital efficiency, 1.0-1.5x is strong, 1.5-2.0x is acceptable at early scale, and >2.5x indicates broken GTM efficiency or premature headcount scaling.",
    ),
    (
        "How do you diagnose negative net dollar retention (NDR < 90%) vs. logo churn?",
        "Logo churn measures customer count leaving; NDR captures contraction plus churn offset by expansion. If NDR < 90%, either poor onboarding fails to deliver first value, pricing lacks an expansion axis (seats/usage), or you are selling to unstable micro-SMBs that go out of business.",
    ),
    (
        "How should early-stage AI startups model Gross Margin when token and GPU costs fluctuate?",
        "Track cost per successful user task (tokens + reranking + embeddings + retries) against subscription ARPU at P95 heavy-user consumption, not average users. Route simple tasks to quantized local/small models, cache frequent RAG lookups, and enforce soft usage caps to keep gross margin above 70%.",
    ),
    (
        "What is the SaaS Magic Number and how does it guide sales & marketing budget increases?",
        "Magic Number = ((Current Quarter ARR - Prior Quarter ARR) * 4) / Prior Quarter S&M Spend (or net new ARR / prior S&M). Below 0.5 means stop scaling S&M and fix positioning/product; 0.75-1.0 is healthy; >1.0 justifies accelerating GTM spend.",
    ),
    (
        "Why can blended CAC hide a failing paid acquisition channel?",
        "Blended CAC mixes free organic/referral signups with expensive paid ads. Always compute Paid CAC separately on incremental paid conversions only; otherwise organic word-of-mouth subsidizes unprofitable ad sets and masks negative marginal ROAS.",
    ),
    (
        "What is the Rule of 40 and when does it apply?",
        "Rule of 40 states that Revenue Growth Rate (%) + Free Cash Flow (or EBITDA) Margin (%) should >= 40%. It primarily benchmarks growth-stage SaaS (> $10M ARR); early pre-PMF startups should prioritize PMF and payback over artificial EBITDA optimization.",
    ),
    (
        "How do you calculate cohort payback when customer retention decays non-linearly?",
        "Sum actual cumulative gross profit generated by a specific monthly acquisition cohort (e.g., Jan cohort net revenue * gross margin % across Month 1, 2, 3...) until cumulative gross profit equals the cohort's total acquisition spend. Cohort payback avoids optimistic constant-churn assumptions.",
    ),
    # --- GTM Channels ---
    (
        "How do you choose your first two GTM channels using the Bullseye Framework?",
        "Brainstorm across all 19 traction channels (content, SEO, cold outbound, partnerships, viral loops, communities, paid social, events, etc.), select the inner ring of 3-5 promising channels, run cheap 2-week micro-tests (<$500 each) measuring CAC and conversion speed, then double down on the single winning channel until saturated.",
    ),
    (
        "When should a startup use Product-Led Growth (PLG) versus Sales-Led Growth (SLG)?",
        "Use PLG when time-to-value is under 15 minutes, the end user has purchasing authority (or bottom-up team adoption), and ACV is <$5K-$15K. Use SLG when deployment requires security/legal sign-off, multi-stakeholder alignment, custom integrations, and ACV exceeds $20K-$50K.",
    ),
    (
        "How do you design a high-converting programmatic SEO GTM engine?",
        "Identify repeatable long-tail buyer intent patterns ('[tool] vs [competitor]', '[industry] unit economics calculator', '[role] interview checklist'), pair structured proprietary datasets or interactive calculators with clean schema markup, and capture emails via relevant lead magnets on every page.",
    ),
    (
        "What makes founder-led cold outbound effective without feeling like spam?",
        "Keep lists hyper-segmented (20-50 accounts sharing a recent trigger event like hiring, funding, or tech-stack change), write 3-4 concise sentences referencing their specific workflow bottleneck, attach a 60-second Loom or mini-audit, and ask for low-friction interest rather than a 30-minute calendar link.",
    ),
    (
        "How does Community-Led Growth (CLG) reduce both CAC and support costs simultaneously?",
        "By hosting practitioners in a curated Slack, Discord, or WhatsApp space around shared craft mastery—not product promotion—members answer peer questions (deflecting support tickets), co-create templates, and generate high-trust referrals that convert faster than cold ads.",
    ),
    (
        "How can partnerships and channel ecosystems unlock enterprise distribution for a tiny startup?",
        "Partner with non-competing system integrators, agencies, or ecosystem platforms already trusted by your ICP. Offer co-branded audits, rev-share or partner enablement kits, and a clear mutual incentive where your product makes their core service stickier or higher-margin.",
    ),
    (
        "What is 'Engineering as Marketing' and how do micro-tools drive zero-CAC leads?",
        "Build free, standalone micro-utilities—like HubSpot's Website Grader or a Startup Runway & CAC Calculator—that solve one acute pre-purchase problem in 60 seconds. Micro-tools earn natural backlinks, social shares, and warm opted-in leads at a fraction of paid media costs.",
    ),
    (
        "How do you sequence content distribution across YouTube, LinkedIn, and X/Twitter for B2B SaaS?",
        "Publish one deep flagship asset weekly (YouTube teardown or long-form playbook), distill 3 contrarian insights into X threads and LinkedIn text/carousel posts driving back to the asset or newsletter, and engage directly in niche industry comment threads.",
    ),
    (
        "Why do early startups fail at Meta/Google paid ads, and what prerequisites must be met first?",
        "Paid ads amplify existing messaging and conversion—they cannot fix unclear positioning or weak retention. Meet three prerequisites first: organic sales proof with at least 10-20 paying users, a landing page converting >3-5%, and LTV > 3x projected paid CAC.",
    ),
    (
        "What is a 'Give-to-Get' webinar or workshop funnel for high-ticket B2B or EdTech?",
        "Run live 45-minute tactical workshops solving one urgent problem with downloadable templates, qualify registrants via 3 intake questions (company size, bottleneck, timeline), deliver genuine standalone value for 35 minutes, and invite qualified attendees to a 1-on-1 roadmap call.",
    ),
    # --- IIT Bombay NEC Prep ---
    (
        "What is IIT Bombay's National Entrepreneurship Challenge (NEC) and how should a team organize to win?",
        "NEC by E-Cell IIT Bombay is a multi-month nationwide competition testing campus entrepreneurship cell building, real-world startup execution, ideation, and pitching. Organize into dedicated pods—Operations/Submissions (zero missed deadlines), Partnerships/Sponsorships, Event Execution & Campus Outreach, Content/Media, and Startup Incubation—led by an overall coordinator.",
    ),
    (
        "How should an IIT Bombay NEC team score maximum points across Basic and Advanced tracks?",
        "Treat every NEC task brief like a rubric: hit 100% of mandatory deliverables early, attach crisp photographic/video/analytics proof with clear timestamps, quantify impact (footfall, startups registered, revenue/sponsorship raised, engagement rate), and submit clean PDFs ahead of cutoff rather than rushing last-minute uploads.",
    ),
    (
        "What makes an NEC campus event or workshop stand out to IIT Bombay E-Cell evaluators?",
        "Evaluators reward measurable entrepreneurial outcomes over generic seminars: host hands-on MVP sprints, founder fireside teardowns with actionable frameworks, pitch clinics connected to real angel/alumni mentors, and track post-event startup teams formed or prototypes shipped.",
    ),
    (
        "How should you structure a 5-minute E-Cell / Eureka! / NEC Finals pitch deck?",
        "Use a tight 8-10 slide arc: 1) Hook & quantified Problem, 2) Target Market (TAM/SAM/SOM bottom-up), 3) Solution & live demo/workflow, 4) Secret Sauce / Moat, 5) Traction & Cohort/Unit Economics, 6) GTM Strategy, 7) Competitive Matrix, 8) Business Model & Financials, 9) Team 'why us', 10) Clear Ask & Milestones.",
    ),
    (
        "How do you calculate TAM, SAM, and SOM bottom-up for an IIT Bombay startup competition pitch?",
        "Avoid top-down clichés ('1% of a $100B market'). Build bottom-up: SOM = realistic beachhead customers reachable in 18-24 months * annual ACV (e.g., 500 Indian D2C brands * INR 60,000/yr = INR 3 Cr); SAM = total reachable ICP segments in India; TAM = full global/adjacent category expansion.",
    ),
    (
        "What tough judge Q&A questions should student founders prepare for at IIT Bombay NEC / Eureka?",
        "Expect rapid probing on: 'Why won't an incumbent copy this tomorrow?', 'What is your real CAC excluding college friends?', 'Walk me through CM1/CM2 on one unit', 'What did your last 10 customer rejections say?', and 'How does this scale beyond campus?' Answer with numbers first, then concise evidence.",
    ),
    (
        "How can a student startup prove real traction before raising institutional capital for NEC?",
        "Show paid pilots, signed LOIs with clear pricing, recurring weekly active users outside your friend circle, waitlists with verified survey intent, or revenue generated through manual concierge MVPs—even INR 25K-1L of genuine non-family revenue beats 100 slides of projections.",
    ),
    (
        "What documentation habits prevent point penalties during IIT Bombay NEC task submissions?",
        "Maintain a shared task ledger with internal deadlines 48 hours before E-Cell's portal deadline, standardize proof folders (attendance sheets, geotagged photos, sponsor MoUs, social reach screenshots, feedback forms), and run a two-person QA check against every bullet in the task prompt.",
    ),
    (
        "How do you build sustainable campus startup culture as an NEC team beyond one academic year?",
        "Institutionalize playbooks in a searchable knowledge base, pair junior leads with senior mentors early, partner with alumni founders for recurring micro-grants/reviews, and measure year-round founder pipelines rather than one-off fest attendance.",
    ),
    (
        "How can V-Business-Intelligence style content (YouTube breakdowns, startup playbooks) boost an NEC E-Cell's impact?",
        "Publishing local founder case studies, teardown blogs, and concise business-model explainers turns your E-Cell into a permanent regional media hub—attracting sponsors, alumni speakers, and first-time student builders long after individual campus events end.",
    ),
]


def resolve_project_root(cli_root: str | None) -> Path:
    if cli_root:
        return Path(cli_root).expanduser().resolve()
    script_parent_root = Path(__file__).resolve().parent.parent
    if (script_parent_root / "knowledge_library").exists() or (
        script_parent_root / "models"
    ).exists():
        return script_parent_root
    return DEFAULT_PROJECT_ROOT


def strip_frontmatter(text: str) -> str:
    if text.startswith("---"):
        match = re.match(r"^---\s*\n.*?\n---\s*\n", text, flags=re.DOTALL)
        if match:
            return text[match.end() :]
    return text


def clean_markdown_text(text: str) -> str:
    # Remove HTML comments and collapse excessive blank lines
    text = re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL)
    # Simplify markdown links [label](url) -> label
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    # Remove image embeds ![alt](url)
    text = re.sub(r"!\[[^\]]*\]\([^)]+\)", "", text)
    lines = [line.rstrip() for line in text.splitlines()]
    cleaned = "\n".join(lines)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def extract_title(text: str, path: Path) -> str:
    for line in text.splitlines():
        m = re.match(r"^\s*#\s+(.+?)\s*$", line)
        if m:
            return re.sub(r"[*_`]+", "", m.group(1)).strip()
    stem = path.stem.replace("_", " ").replace("-", " ")
    return re.sub(r"\s+", " ", stem).strip().title()


def split_sections(text: str) -> list[tuple[str, str]]:
    sections: list[tuple[str, str]] = []
    current_heading = "Overview"
    current_lines: list[str] = []

    for line in text.splitlines():
        m = re.match(r"^\s*#{1,3}\s+(.+?)\s*$", line)
        if m:
            body = "\n".join(current_lines).strip()
            if body:
                sections.append((current_heading, body))
            current_heading = re.sub(r"[*_`]+", "", m.group(1)).strip()
            current_lines = []
        else:
            current_lines.append(line)

    tail = "\n".join(current_lines).strip()
    if tail:
        sections.append((current_heading, tail))
    return sections


def truncate_cleanly(text: str, max_chars: int = 1100) -> str:
    text = text.strip()
    if len(text) <= max_chars:
        return text
    cut = text[:max_chars]
    last_period = max(cut.rfind(". "), cut.rfind("\n"))
    if last_period > max_chars // 2:
        return cut[: last_period + 1].strip()
    return cut.rstrip() + "..."


def extract_bullets(text: str, limit: int = 8) -> list[str]:
    bullets: list[str] = []
    for line in text.splitlines():
        m = re.match(r"^\s*(?:[-*+]|\d+[.)])\s+(.+?)\s*$", line)
        if m:
            item = m.group(1).strip()
            if len(item) >= 20:
                bullets.append(item)
        if len(bullets) >= limit:
            break
    return bullets


def build_qa_from_markdown(md_path: Path, source_group: str) -> list[tuple[str, str]]:
    raw = md_path.read_text(encoding="utf-8", errors="replace")
    body = clean_markdown_text(strip_frontmatter(raw))
    if len(body) < 80:
        return []

    title = extract_title(body, md_path)
    sections = split_sections(body)
    pairs: list[tuple[str, str]] = []

    # 1. Document-level executive summary Q&A
    summary_parts: list[str] = []
    for heading, sec_body in sections[:4]:
        snippet = truncate_cleanly(sec_body, 320)
        if snippet:
            summary_parts.append(f"{heading}: {snippet}")
    full_summary = truncate_cleanly("\n\n".join(summary_parts) or body, 1150)
    if len(full_summary) >= 80:
        if source_group == "playbooks":
            q = (
                f"Summarize the core V Business Intelligence playbook for '{title}' "
                f"and explain how a founder should apply it."
            )
        else:
            q = (
                f"What are the primary business intelligence insights, frameworks, and "
                f"founder takeaways from '{title}'?"
            )
        pairs.append((q, full_summary))

    # 2. Section-level deep-dive Q&As
    for heading, sec_body in sections:
        if len(sec_body) < 90:
            continue
        clean_sec = truncate_cleanly(sec_body, 1050)
        heading_lower = heading.lower()

        if any(k in heading_lower for k in ("unit", "econom", "cac", "ltv", "margin", "metric", "kpi")):
            q = f"In the context of '{title}', how should founders analyze '{heading}' and its unit economics?"
        elif any(k in heading_lower for k in ("gtm", "growth", "channel", "market", "distribut", "youtube", "vlog", "content")):
            q = f"Based on '{title}', what GTM and distribution strategy is recommended under '{heading}'?"
        elif any(k in heading_lower for k in ("nec", "iit", "pitch", "deck", "competition", "eureka")):
            q = f"For IIT Bombay NEC / startup pitch prep, what does '{title}' advise regarding '{heading}'?"
        elif any(k in heading_lower for k in ("case", "founder", "story", "study", "example")):
            q = f"Break down the founder case study and strategic lessons in '{heading}' from '{title}'."
        else:
            q = f"Explain '{heading}' from the '{title}' knowledge module with concrete actionable details."

        pairs.append((q, clean_sec))

    # 3. Action checklist Q&A if substantial bullet items exist
    bullets = extract_bullets(body, limit=8)
    if len(bullets) >= 3:
        bullet_block = "\n".join(f"- {b}" for b in bullets)
        q = f"Give an actionable execution checklist derived from '{title}'."
        a = truncate_cleanly(
            f"Key execution steps from {title}:\n{bullet_block}", 1050
        )
        pairs.append((q, a))

    return pairs


def to_chatml_record(user_text: str, assistant_text: str) -> dict[str, Any]:
    return {
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_text.strip()},
            {"role": "assistant", "content": assistant_text.strip()},
        ]
    }


def build_datasets(project_root: Path) -> dict[str, Any]:
    scraped_dir = project_root / "knowledge_library" / "scraped_academy"
    playbooks_dir = project_root / "knowledge_library" / "playbooks"
    dataset_dir = project_root / DATASET_DIR_REL
    dataset_dir.mkdir(parents=True, exist_ok=True)

    scraped_files = sorted(scraped_dir.glob("*.md")) if scraped_dir.is_dir() else []
    playbook_files = sorted(playbooks_dir.glob("*.md")) if playbooks_dir.is_dir() else []

    raw_pairs: list[tuple[str, str]] = []
    file_errors: list[str] = []

    for md_file in scraped_files:
        try:
            raw_pairs.extend(build_qa_from_markdown(md_file, "scraped_academy"))
        except Exception as exc:
            file_errors.append(f"{md_file.name}: {exc}")

    for md_file in playbook_files:
        try:
            raw_pairs.extend(build_qa_from_markdown(md_file, "playbooks"))
        except Exception as exc:
            file_errors.append(f"{md_file.name}: {exc}")

    extracted_count = len(raw_pairs)
    raw_pairs.extend(CURATED_DOMAIN_QA)

    # Deduplicate by normalized question while preserving high-signal quality
    seen_questions: set[str] = set()
    deduped_pairs: list[tuple[str, str]] = []
    for q, a in raw_pairs:
        norm_q = re.sub(r"\s+", " ", q.strip().lower())
        if len(norm_q) < 15 or len(a.strip()) < 60:
            continue
        if norm_q in seen_questions:
            continue
        seen_questions.add(norm_q)
        deduped_pairs.append((q.strip(), a.strip()))

    rng = random.Random(42)
    rng.shuffle(deduped_pairs)

    total = len(deduped_pairs)
    valid_count = max(1, round(total * 0.15)) if total > 1 else 0
    train_count = total - valid_count

    train_records = [to_chatml_record(q, a) for q, a in deduped_pairs[:train_count]]
    valid_records = [to_chatml_record(q, a) for q, a in deduped_pairs[train_count:]]

    train_path = dataset_dir / "train.jsonl"
    valid_path = dataset_dir / "valid.jsonl"

    with train_path.open("w", encoding="utf-8") as f:
        for rec in train_records:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    with valid_path.open("w", encoding="utf-8") as f:
        for rec in valid_records:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    return {
        "scraped_academy_files": len(scraped_files),
        "playbooks_files": len(playbook_files),
        "extracted_markdown_pairs": extracted_count,
        "curated_anchor_pairs": len(CURATED_DOMAIN_QA),
        "total_unique_pairs": total,
        "train_count": len(train_records),
        "valid_count": len(valid_records),
        "train_path": str(train_path),
        "valid_path": str(valid_path),
        "file_errors": file_errors,
    }


def post_json_best_effort(url: str, timeout: float = 15.0) -> dict[str, Any]:
    req = urllib.request.Request(
        url,
        data=b"{}",
        method="POST",
        headers={"Content-Type": "application/json", "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw_body = resp.read().decode("utf-8", errors="replace")
            parsed: Any = raw_body
            if raw_body:
                try:
                    parsed = json.loads(raw_body)
                except json.JSONDecodeError:
                    parsed = raw_body
            return {
                "attempted": True,
                "ok": 200 <= resp.status < 300,
                "status_code": resp.status,
                "response": parsed,
                "error": None,
            }
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace") if exc.fp else ""
        return {
            "attempted": True,
            "ok": False,
            "status_code": exc.code,
            "response": body,
            "error": str(exc),
        }
    except Exception as exc:
        return {
            "attempted": True,
            "ok": False,
            "status_code": None,
            "response": None,
            "error": str(exc),
        }


def offline_env() -> dict[str, str]:
    env = os.environ.copy()
    env["HF_HUB_OFFLINE"] = "1"
    env["TRANSFORMERS_OFFLINE"] = "1"
    env["TOKENIZERS_PARALLELISM"] = "false"
    return env


def parse_mlx_metrics(output: str) -> dict[str, Any]:
    train_losses = re.findall(r"Train loss\s+([0-9.]+)", output)
    val_losses = re.findall(r"Val loss\s+([0-9.]+)", output)
    peak_mems = re.findall(r"Peak memory:\s+([0-9.]+\s*\w+)", output)
    return {
        "initial_train_loss": float(train_losses[0]) if train_losses else None,
        "final_train_loss": float(train_losses[-1]) if train_losses else None,
        "val_losses": [float(v) for v in val_losses],
        "peak_memory": peak_mems[-1] if peak_mems else None,
    }


def run_subprocess(
    cmd: list[str], cwd: Path, env: dict[str, str], step_name: str
) -> dict[str, Any]:
    t0 = time.monotonic()
    print(f"[{step_name}] Running: {' '.join(cmd)}", file=sys.stderr, flush=True)
    proc = subprocess.run(
        cmd,
        cwd=str(cwd),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    duration = round(time.monotonic() - t0, 2)
    if proc.stdout:
        print(proc.stdout, file=sys.stderr, end="" if proc.stdout.endswith("\n") else "\n")
    if proc.stderr:
        print(proc.stderr, file=sys.stderr, end="" if proc.stderr.endswith("\n") else "\n")
    return {
        "ok": proc.returncode == 0,
        "returncode": proc.returncode,
        "duration_seconds": duration,
        "stdout": proc.stdout,
        "stderr": proc.stderr,
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="V-Business-Intelligence MLX LoRA dataset prep, training, fusion, and reindex runner."
    )
    parser.add_argument(
        "--project-root",
        default=None,
        help="Path to V-Business-Intelligence project root.",
    )
    args = parser.parse_args()

    project_root = resolve_project_root(args.project_root)
    env = offline_env()

    # 1) Build ChatML JSONL 85/15 datasets from scraped_academy & playbooks + domain anchors
    dataset_info = build_datasets(project_root)

    # 2) Best-effort unload of active Ollama models to keep Apple Silicon unified RAM clean
    unload_info = post_json_best_effort(UNLOAD_URL, timeout=10.0)
    gc.collect()

    # Ensure output parent directory exists
    (project_root / "models" / "mlx").mkdir(parents=True, exist_ok=True)

    # 3) Run MLX LoRA fine-tuning
    lora_cmd = [
        sys.executable,
        "-m",
        "mlx_lm.lora",
        "--model",
        BASE_MODEL_REL,
        "--train",
        "--data",
        DATASET_DIR_REL,
        "--adapter-path",
        ADAPTER_PATH_REL,
        "--iters",
        "25",
        "--batch-size",
        "1",
        "--num-layers",
        "4",
        "--learning-rate",
        "1e-4",
        "--max-seq-length",
        "512",
    ]
    lora_res = run_subprocess(lora_cmd, project_root, env, "mlx_lm.lora")
    lora_combined = f"{lora_res['stdout']}\n{lora_res['stderr']}"
    lora_summary = {
        "ok": lora_res["ok"],
        "returncode": lora_res["returncode"],
        "duration_seconds": lora_res["duration_seconds"],
        "adapter_path": str(project_root / ADAPTER_PATH_REL),
        "metrics": parse_mlx_metrics(lora_combined),
        "error": None if lora_res["ok"] else lora_res["stderr"][-1000:],
    }

    # 4) If LoRA succeeds, fuse adapters into standalone 4-bit model
    fuse_summary: dict[str, Any] = {
        "ok": False,
        "skipped": True,
        "returncode": None,
        "duration_seconds": 0.0,
        "save_path": str(project_root / FUSED_MODEL_REL),
        "error": "Skipped because mlx_lm.lora failed.",
    }
    if lora_res["ok"]:
        fuse_cmd = [
            sys.executable,
            "-m",
            "mlx_lm.fuse",
            "--model",
            BASE_MODEL_REL,
            "--adapter-path",
            ADAPTER_PATH_REL,
            "--save-path",
            FUSED_MODEL_REL,
        ]
        fuse_res = run_subprocess(fuse_cmd, project_root, env, "mlx_lm.fuse")
        fuse_summary = {
            "ok": fuse_res["ok"],
            "skipped": False,
            "returncode": fuse_res["returncode"],
            "duration_seconds": fuse_res["duration_seconds"],
            "save_path": str(project_root / FUSED_MODEL_REL),
            "error": None if fuse_res["ok"] else fuse_res["stderr"][-1000:],
        }

    # 5a) Trigger knowledge reindex into Chroma + BM25
    reindex_info = post_json_best_effort(REINDEX_URL, timeout=60.0)

    # 5b) Test generation on newly fused model
    gen_summary: dict[str, Any] = {
        "ok": False,
        "skipped": True,
        "model_path": str(project_root / FUSED_MODEL_REL),
        "prompt": TEST_BUSINESS_QUESTION,
        "output": None,
        "duration_seconds": 0.0,
        "error": "Skipped because fused model was not produced.",
    }
    if fuse_summary["ok"]:
        gen_cmd = [
            sys.executable,
            "-m",
            "mlx_lm.generate",
            "--model",
            FUSED_MODEL_REL,
            "--prompt",
            TEST_BUSINESS_QUESTION,
            "--max-tokens",
            "256",
        ]
        gen_res = run_subprocess(gen_cmd, project_root, env, "mlx_lm.generate")
        gen_summary = {
            "ok": gen_res["ok"],
            "skipped": False,
            "model_path": str(project_root / FUSED_MODEL_REL),
            "prompt": TEST_BUSINESS_QUESTION,
            "output": gen_res["stdout"].strip(),
            "duration_seconds": gen_res["duration_seconds"],
            "error": None if gen_res["ok"] else gen_res["stderr"][-1000:],
        }

    overall_ok = (
        dataset_info["total_unique_pairs"] >= 60
        and lora_summary["ok"]
        and fuse_summary["ok"]
        and gen_summary["ok"]
    )
    summary = {
        "status": "success" if overall_ok else "failed",
        "project_root": str(project_root),
        "dataset": dataset_info,
        "unload_models": unload_info,
        "lora_training": lora_summary,
        "model_fusion": fuse_summary,
        "knowledge_reindex": reindex_info,
        "generation_test": gen_summary,
    }
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0 if overall_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
