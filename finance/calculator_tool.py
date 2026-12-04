"""Deterministic Python Formula Calculator Tool & Intent Classifier for Hermes-style Skill Routing."""
import inspect
from math import log
from typing import Any, Dict, List


def _div(a: float, b: float) -> float:
    return 0.0 if abs(b) < 1e-9 else a / b


CALCULATOR_REGISTRY: Dict[str, Dict[str, Any]] = {
    "cac": {
        "name": "Customer Acquisition Cost (CAC)",
        "category": "Unit Economics",
        "formula": "spend / customers",
        "fn": lambda spend=150000, customers=300: {
            "value": round(_div(spend, customers), 2),
            "formatted": f"INR {_div(spend, customers):,.2f}",
            "interpretation": "Blended cost to acquire one paying customer.",
        },
    },
    "ltv": {
        "name": "Customer Lifetime Value (LTV)",
        "category": "Unit Economics",
        "formula": "(arpu * (gross_margin_pct / 100)) / (monthly_churn_pct / 100)",
        "fn": lambda arpu=1200, gross_margin_pct=70, monthly_churn_pct=4: {
            "value": round(_div(arpu * (gross_margin_pct / 100.0), monthly_churn_pct / 100.0), 2),
            "formatted": f"INR {_div(arpu * (gross_margin_pct / 100.0), monthly_churn_pct / 100.0):,.2f}",
            "interpretation": "Gross-margin adjusted customer lifetime value.",
        },
    },
    "ltv_cac": {
        "name": "LTV : CAC Ratio",
        "category": "Unit Economics",
        "formula": "ltv / cac",
        "fn": lambda ltv=21000, cac=5000: {
            "value": round(_div(ltv, cac), 2),
            "formatted": f"{_div(ltv, cac):.2f}x",
            "interpretation": "Target >= 3.0x for VC-grade unit economics.",
        },
    },
    "cac_payback": {
        "name": "CAC Payback Period (Months)",
        "category": "Unit Economics",
        "formula": "cac / (arpu * gross_margin_pct / 100)",
        "fn": lambda cac=5000, arpu=1200, gross_margin_pct=70: {
            "value": round(_div(cac, arpu * (gross_margin_pct / 100.0)), 1),
            "formatted": f"{_div(cac, arpu * (gross_margin_pct / 100.0)):.1f} months",
            "interpretation": "Healthy B2B/SaaS payback <= 12 months.",
        },
    },
    "break_even_units": {
        "name": "Break-Even Units",
        "category": "Break-Even & Pricing",
        "formula": "fixed_costs / (price - variable_cost)",
        "fn": lambda fixed_costs=400000, price=500, variable_cost=300: {
            "value": round(_div(fixed_costs, price - variable_cost), 1),
            "formatted": f"{_div(fixed_costs, price - variable_cost):,.0f} units",
            "interpretation": "Minimum volume to cover fixed costs.",
        },
    },
    "runway_months": {
        "name": "Cash Runway (Months)",
        "category": "Burn & Runway",
        "formula": "cash_balance / monthly_net_burn",
        "fn": lambda cash_balance=6300000, monthly_net_burn=350000: {
            "value": 999.0 if monthly_net_burn <= 0 else round(_div(cash_balance, monthly_net_burn), 1),
            "formatted": "Profitable (Default Alive)" if monthly_net_burn <= 0 else f"{_div(cash_balance, monthly_net_burn):.1f} months",
            "interpretation": "Begin fundraising at >= 6 months remaining.",
        },
    },
    "burn_multiple": {
        "name": "Burn Multiple",
        "category": "SaaS Metrics",
        "formula": "net_burn / net_new_arr",
        "fn": lambda net_burn=2400000, net_new_arr=3000000: {
            "value": round(_div(net_burn, net_new_arr), 2),
            "formatted": f"{_div(net_burn, net_new_arr):.2f}x",
            "interpretation": "<= 1.5x signals strong capital efficiency.",
        },
    },
    "nrr": {
        "name": "Net Revenue Retention (NRR %)",
        "category": "SaaS Metrics",
        "formula": "((start_mrr + expansion_mrr - churn_mrr) / start_mrr) * 100",
        "fn": lambda start_mrr=500000, expansion_mrr=80000, churn_mrr=30000: {
            "value": round(_div(start_mrr + expansion_mrr - churn_mrr, start_mrr) * 100, 2),
            "formatted": f"{_div(start_mrr + expansion_mrr - churn_mrr, start_mrr) * 100:.2f}%",
            "interpretation": ">= 110% indicates elite expansion revenue.",
        },
    },
    "post_money": {
        "name": "Post-Money Valuation & Investor Dilution",
        "category": "Venture & Equity",
        "formula": "pre_money + investment",
        "fn": lambda pre_money=40000000, investment=10000000: {
            "value": round(pre_money + investment, 2),
            "formatted": f"Post-Money INR {pre_money + investment:,.0f} ({_div(investment, pre_money + investment) * 100:.2f}% dilution)",
            "interpretation": "Equity ownership issued = Investment / Post-Money.",
        },
    },
    "gst_split": {
        "name": "GST Inclusive-to-Exclusive Split",
        "category": "India GST & NEC Scoring",
        "formula": "total / (1 + gst_pct / 100)",
        "fn": lambda total=11800, gst_pct=18: {
            "value": round(_div(total, 1 + gst_pct / 100.0), 2),
            "formatted": f"Base INR {_div(total, 1 + gst_pct / 100.0):,.2f} | GST INR {total - _div(total, 1 + gst_pct / 100.0):,.2f}",
            "interpretation": "CGST & SGST are half each for intra-state supply.",
        },
    },
    "tam_som": {
        "name": "Bottom-Up TAM / SAM / SOM",
        "category": "India GST & NEC Scoring",
        "formula": "accounts * acv * sam_pct * som_pct",
        "fn": lambda accounts=500000, acv=24000, sam_pct=20, som_pct=2: {
            "value": round(accounts * acv * (sam_pct / 100.0) * (som_pct / 100.0), 2),
            "formatted": f"SOM INR {accounts * acv * (sam_pct / 100.0) * (som_pct / 100.0):,.0f} (TAM INR {accounts * acv:,.0f})",
            "interpretation": "Bottom-up sizing preferred by IIT Bombay NEC judges.",
        },
    },
    "nec_score": {
        "name": "NEC Weighted Rubric Score",
        "category": "India GST & NEC Scoring",
        "formula": "0.25*problem + 0.25*economics + 0.20*gtm + 0.30*moat_delivery",
        "fn": lambda problem=85, economics=80, gtm=82, moat_delivery=84: {
            "value": round(0.25 * problem + 0.25 * economics + 0.20 * gtm + 0.30 * moat_delivery, 1),
            "formatted": f"{0.25 * problem + 0.25 * economics + 0.20 * gtm + 0.30 * moat_delivery:.1f} / 100",
            "interpretation": ">= 80 targets Finals podium finish.",
        },
    },
    "contribution_margin_pct": {
        "name": "Contribution Margin (%)",
        "category": "Unit Economics",
        "formula": "((price - variable_cost) / price) * 100",
        "fn": lambda price=500, variable_cost=300: {
            "value": round(_div(price - variable_cost, price) * 100, 2),
            "formatted": f"{_div(price - variable_cost, price) * 100:.2f}%",
            "interpretation": "Share of revenue remaining after variable costs.",
        },
    },
    "rule_of_40": {
        "name": "Rule of 40 (%)",
        "category": "SaaS Metrics",
        "formula": "yoy_growth_pct + ebitda_margin_pct",
        "fn": lambda yoy_growth_pct=55, ebitda_margin_pct=-10: {
            "value": round(yoy_growth_pct + ebitda_margin_pct, 2),
            "formatted": f"{yoy_growth_pct + ebitda_margin_pct:.2f}%",
            "interpretation": ">= 40% passes SaaS growth-profitability benchmark.",
        },
    },
    "roas": {
        "name": "Return on Ad Spend (ROAS)",
        "category": "Marketing & Funnel",
        "formula": "attributed_revenue / ad_spend",
        "fn": lambda attributed_revenue=200000, ad_spend=50000: {
            "value": round(_div(attributed_revenue, ad_spend), 2),
            "formatted": f"{_div(attributed_revenue, ad_spend):.2f}x",
            "interpretation": "Minimum profitable ROAS = 1 / Gross Margin %.",
        },
    },
    "ebitda_margin": {
        "name": "EBITDA Margin (%)",
        "category": "Financial Ratios",
        "formula": "(ebitda / revenue) * 100",
        "fn": lambda ebitda=2200000, revenue=9000000: {
            "value": round(_div(ebitda, revenue) * 100, 2),
            "formatted": f"{_div(ebitda, revenue) * 100:.2f}%",
            "interpretation": "Operating cash-flow proxy margin.",
        },
    },
    "wacc": {
        "name": "Weighted Avg Cost of Capital (WACC %)",
        "category": "Valuation & DCF",
        "formula": "(equity_pct * ke) + ((1 - equity_pct) * kd * (1 - tax))",
        "fn": lambda equity_weight_pct=80, ke_pct=15, kd_pct=10, tax_pct=25: {
            "value": round((equity_weight_pct / 100.0) * ke_pct + ((100 - equity_weight_pct) / 100.0) * kd_pct * (1 - tax_pct / 100.0), 2),
            "formatted": f"{(equity_weight_pct / 100.0) * ke_pct + ((100 - equity_weight_pct) / 100.0) * kd_pct * (1 - tax_pct / 100.0):.2f}%",
            "interpretation": "Minimum hurdle rate for corporate projects.",
        },
    },
    "cash_conversion_cycle": {
        "name": "Cash Conversion Cycle (CCC Days)",
        "category": "Supply Chain & Inventory",
        "formula": "dio + dso - dpo",
        "fn": lambda dio=60, dso=45, dpo=50: {
            "value": round(dio + dso - dpo, 1),
            "formatted": f"{dio + dso - dpo:.1f} days",
            "interpretation": "Days cash is tied up in operations.",
        },
    },
    "msme_43bh_tax": {
        "name": "MSME Sec 43B(h) Tax Disallowance Risk",
        "category": "India GST & NEC Scoring",
        "formula": "overdue_msme_bills * (tax_pct / 100)",
        "fn": lambda overdue_msme_bills=800000, tax_pct=25.17: {
            "value": round(overdue_msme_bills * (tax_pct / 100.0), 2),
            "formatted": f"INR {overdue_msme_bills * (tax_pct / 100.0):,.2f}",
            "interpretation": "Extra tax hit if Udyam vendors are paid past 45 days.",
        },
    },
}


def classify_formula_query(query: str) -> str:
    """Fast deterministic keyword classifier mapping natural language to formula_id."""
    q = query.lower()
    if "payback" in q:
        return "cac_payback"
    if "ltv" in q and "cac" in q:
        return "ltv_cac"
    if "ltv" in q:
        return "ltv"
    if "cac" in q:
        return "cac"
    if "break" in q and ("even" in q or "unit" in q):
        return "break_even_units"
    if "runway" in q:
        return "runway_months"
    if "burn multiple" in q:
        return "burn_multiple"
    if "nrr" in q or "net revenue retention" in q:
        return "nrr"
    if "valuation" in q or "dilution" in q or "post-money" in q:
        return "post_money"
    if "gst" in q:
        return "gst_split"
    if "tam" in q or "sam" in q or "som" in q:
        return "tam_som"
    if "nec" in q and "score" in q:
        return "nec_score"
    return "ltv_cac"


def run_calculator_tool(formula_id: str, params: Dict[str, float]) -> Dict[str, Any]:
    """Execute a registered formula deterministically in Python."""
    fid = formula_id if formula_id in CALCULATOR_REGISTRY else classify_formula_query(formula_id)
    spec = CALCULATOR_REGISTRY[fid]
    valid_keys = set(inspect.signature(spec["fn"]).parameters.keys())
    clean_params = {k: float(v) for k, v in params.items() if k in valid_keys}
    res = spec["fn"](**clean_params)
    return {
        "formula_id": fid,
        "name": spec["name"],
        "category": spec["category"],
        "formula": spec["formula"],
        "inputs": clean_params,
        **res,
    }


def list_calculator_tools() -> List[Dict[str, str]]:
    return [
        {"formula_id": fid, "name": v["name"], "category": v["category"], "formula": v["formula"]}
        for fid, v in CALCULATOR_REGISTRY.items()
    ]
