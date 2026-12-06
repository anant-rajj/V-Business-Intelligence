"""Evidence ledger — every factual claim gets provenance, never silent invention."""
from __future__ import annotations

import re
import uuid
from typing import Any, Dict, List, Optional

from .schemas import ResearchClaim

_NUMBER_RE = re.compile(r"(?<![\w.])(\d[\d,]*(?:\.\d+)?)\s*(%|lakh|crore|million|billion|bn|cr|rs\.?|₹|x)?", re.I)


class EvidenceLedger:
    """Collects claims during the pipeline and audits slide text for unsourced numbers."""

    def __init__(self) -> None:
        self.claims: List[ResearchClaim] = []
        self._counter = 0

    # ---------------------------------------------------------- record

    def _next_id(self) -> str:
        self._counter += 1
        return f"c{self._counter:03d}"

    def record_vault_hits(self, hits: List[Dict[str, Any]]) -> List[str]:
        ids = []
        for h in hits:
            cid = self._next_id()
            ids.append(cid)
            self.claims.append(ResearchClaim(
                claim_id=cid,
                statement=(h.get("excerpt") or "")[:300],
                provenance="knowledge_vault",
                source=h.get("source") or h.get("filename") or "knowledge_vault",
                confidence="medium" if float(h.get("score", 0) or 0) > 0.5 else "low",
                note=f"relevance={h.get('score')}",
            ))
        return ids

    def record_user_data(self, statement: str, slide_index: Optional[int] = None) -> str:
        cid = self._next_id()
        self.claims.append(ResearchClaim(
            claim_id=cid, statement=statement, provenance="user_provided",
            confidence="high", slide_index=slide_index,
        ))
        return cid

    def record_calculation(self, statement: str, formula: str,
                           slide_index: Optional[int] = None) -> str:
        cid = self._next_id()
        self.claims.append(ResearchClaim(
            claim_id=cid, statement=statement, provenance="calculated",
            confidence="medium", slide_index=slide_index, note=f"formula: {formula}",
        ))
        return cid

    def flag_unverified(self, statement: str, slide_index: Optional[int] = None) -> str:
        cid = self._next_id()
        self.claims.append(ResearchClaim(
            claim_id=cid, statement=statement[:300], provenance="unverified",
            confidence="low", slide_index=slide_index,
            note="numeric/factual claim without a vault or user source",
        ))
        return cid

    # ---------------------------------------------------------- audit

    def audit_slide_numbers(self, slide_index: int, text: str,
                            vault_sources: List[str]) -> List[str]:
        """Flag numeric claims in slide text that trace to no recorded source."""
        flagged: List[str] = []
        for m in _NUMBER_RE.finditer(text):
            num = m.group(1)
            # Skip trivial numbers (slide indices, years alone are ok-ish but
            # still flag percentages/currency which carry claims).
            unit = (m.group(2) or "").lower()
            if not unit and len(num.lstrip("0")) <= 2:
                continue
            # Does any verified claim mention this number or its source?
            covered = any(
                num in (c.statement or "") or (c.source or "") in vault_sources
                for c in self.claims
                if c.provenance in ("knowledge_vault", "user_provided", "calculated")
            )
            if not covered:
                flagged.append(self.flag_unverified(
                    f"Slide {slide_index}: '{num}{unit}' — {text[max(0,m.start()-40):m.end()+40].strip()}",
                    slide_index=slide_index,
                ))
        return flagged

    # ---------------------------------------------------------- report

    def summary(self) -> Dict[str, Any]:
        by_prov: Dict[str, int] = {}
        for c in self.claims:
            by_prov[c.provenance] = by_prov.get(c.provenance, 0) + 1
        return {
            "total": len(self.claims),
            "by_provenance": by_prov,
            "verified": sum(1 for c in self.claims if c.provenance != "unverified"),
            "unverified": by_prov.get("unverified", 0),
        }

    def to_json(self) -> List[Dict[str, Any]]:
        return [c.model_dump() for c in self.claims]

    def sources_used(self) -> List[str]:
        return sorted({c.source for c in self.claims if c.source})
