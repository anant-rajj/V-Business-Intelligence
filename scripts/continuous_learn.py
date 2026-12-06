"""Continuous Business & Automation Memory Builder for V Business Intelligence."""
import argparse
import hashlib
import json
from datetime import datetime
from pathlib import Path
import sys

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from core.config import settings
from core.resource_manager import apply_offline_environment, apply_ollama_environment, resource_manager
from inference.ollama_client import ollama_client
from retrieval.engine import retrieval_engine

CURRICULUM = [
    ("business_models_and_moats", "Analyze 5 defensible startup business models in India (Marketplace, B2B SaaS, Embedded FinTech, Vertical D2C, AI Workflow Automation) with network effects, switching costs, and gross margin ranges."),
    ("b2b_enterprise_sales_playbook", "Provide an actionable B2B enterprise sales & outbound automation playbook for Indian founders: ICP scoring, cold outreach cadences, POC-to-Annual conversion, procurement navigation, and DSO control."),
    ("ai_workflow_automation_architecture", "Detail how startups build local-first AI workflow automation: deterministic Python tools + pre-LLM intent routers + RAG citation grounding + automated PPTX/XLSX reporting + eval harnesses."),
    ("pricing_psychology_and_monetization", "Explain SaaS and D2C pricing optimization: good-better-best packaging, usage-based vs seat pricing, annual prepay incentives, discounting traps, and willingness-to-pay discovery."),
    ("fundraising_term_sheet_defense", "Break down Seed-to-Series-A fundraising mechanics in India: SAFE vs CCD, valuation caps, ESOP pool sizing, 1x non-participating liquidation preference, and pro-rata rights."),
    ("nec_case_study_formula", "Give the 8-beat NEC case-study answer formula: hook, problem, evidence, insight, solution, business model, execution, risks, CTA — with judging criteria and common failure modes at IIT Bombay NEC."),
    ("indian_unit_economics_benchmarks", "Provide Indian startup unit-economics benchmarks: typical CAC, LTV, payback months, gross margin by sector (SaaS, D2C, marketplace, fintech), and how judges evaluate them."),
    ("pitch_deck_judge_rubric", "Explain what NEC and VC judges score in pitch decks: problem clarity, traction evidence, market sizing (TAM/SAM/SOM), team, business model, financial projections, and ask."),
    ("gst_and_compliance_startup_india", "Cover essential Indian startup compliance: GST registration thresholds, DPIIT recognition benefits, MSME Udyam, Shops & Establishment, and founder agreements (founders' agreement, ESOP, SHA)."),
    ("cap_table_and_equity_splits", "Explain cap table construction for Indian startups: founder equity splits, ESOP pool (10-15%), investor dilution across Seed/A, anti-dilution, drag-along/tag-along, and exit waterfall."),
    ("b2b_saas_metrics_saas", "Define and benchmark B2B SaaS metrics for early stage: MRR/ARR, NRR, GRR, CAC payback, magic number, burn multiple, Rule of 40, and how to present them to judges."),
    ("negotiation_and_term_sheet", "Teach founder negotiation skills: term sheet clauses (valuation, liquidation preference, board seats, anti-dilution), anchoring, BATNA, and how to handle investor pushback."),
    ("operations_and_unit_economics_ops", "Detail operations playbooks for capital-efficient startups: inventory turns, logistics cost per order, support cost per ticket, hiring sequence, and opex discipline."),
    ("customer_discovery_and_validation", "Provide a rigorous customer discovery methodology: problem interviews, landing page tests, concierge MVPs, waitlist validation, and evidence thresholds before building."),
    ("brand_and_positioning_india", "Explain brand building for Indian startups: positioning statements, category creation, vernacular marketing, trust signals, and community-led growth."),
    ("data_room_and_dd_prep", "List what goes into a startup data room for fundraising or competition: cap table, financials, contracts, IP assignments, compliance certs, traction metrics, and common diligence red flags."),
    ("crisis_management_startup", "Give a crisis playbook: cash runway emergencies, key customer loss, co-founder conflict, PR incidents, and judge-facing communication under pressure."),
]


def run_learning_cycle(cycles: int = 1, model: str = "vbi-coach-gemma:latest") -> dict:
    apply_offline_environment()
    apply_ollama_environment()
    out_dir = settings.KNOWLEDGE_LIBRARY_DIR / "auto_learned"
    out_dir.mkdir(parents=True, exist_ok=True)
    state_file = out_dir / "learned_index.json"
    learned = json.loads(state_file.read_text()) if state_file.exists() else {"completed": []}

    created = []
    for slug, prompt in CURRICULUM:
        if len(created) >= cycles:
            break
        if slug in learned["completed"]:
            continue
        ok, msg = resource_manager.check_can_run(required_free_gb=1.0)
        if not ok:
            return {"status": "skipped_resource_guard", "reason": msg, "created": created}
        res = ollama_client.generate(
            prompt=f"Write a dense, practical reference playbook for VBI Knowledge Vault.\nTopic: {prompt}\nInclude concrete formulas, checklists, and Indian market context.",
            model=model,
            system="You are VBI Continuous Knowledge Builder. Be concrete, structured, and factual.",
            num_ctx=4096,
            temperature=0.25,
        )
        text = res.get("response", "").strip()
        if len(text) > 100:
            doc_path = out_dir / f"{slug}.md"
            ts = datetime.now().isoformat(timespec="seconds")
            content = f"# {slug.replace('_', ' ').title()}\nGenerated: {ts} | Model: {res.get('model', model)}\nHash: {hashlib.sha256(text.encode()).hexdigest()[:12]}\n\n{text}\n"
            doc_path.write_text(content, encoding="utf-8")
            learned["completed"].append(slug)
            created.append(str(doc_path))

    state_file.write_text(json.dumps(learned, indent=2), encoding="utf-8")
    idx_stats = retrieval_engine.index_directory(out_dir) if created else {"indexed": 0}
    return {"status": "ok", "created": created, "index_stats": idx_stats}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--cycles", type=int, default=1)
    parser.add_argument("--model", type=str, default="vbi-coach-gemma:latest")
    args = parser.parse_args()
    print(json.dumps(run_learning_cycle(cycles=args.cycles, model=args.model), indent=2))
