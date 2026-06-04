"""
Smart Money Entry Engine — Phase 4.5
======================================
Scores entries using ICT/SMC institutional concepts.
Combines: Structure + Premium/Discount + FVG + OB + Liquidity
to produce an Institutional Entry Score and classification.
"""
from __future__ import annotations
import logging
from dataclasses import dataclass
from typing import List

logger = logging.getLogger(__name__)

ELITE_THRESHOLD   = 85
HIGH_THRESHOLD    = 70
ACCEPT_THRESHOLD  = 50


@dataclass
class SmartEntryResult:
    institutional_score: float   # 0–100
    classification: str          # ELITE | HIGH_QUALITY | ACCEPTABLE | REJECT
    reasons: List[str]
    reject_reasons: List[str]


class SmartEntryEngine:
    """
    Evaluates entry quality using SMC/ICT concepts.

    Scoring matrix (total 100 pts):
      Bullish/Bearish structure aligned   25 pts
      Discount zone (LONG) / Premium (SHORT)  20 pts
      Unmitigated FVG present at zone     20 pts
      Order Block retest                  15 pts
      Liquidity swept before entry        10 pts
      CVD / Volume confirmation           10 pts
    """

    WEIGHTS = {
        "structure_aligned":  25,
        "premium_discount":   20,
        "fvg_present":        20,
        "ob_retest":          15,
        "liquidity_swept":    10,
        "volume_cvd":         10,
    }

    def __init__(self, direction: str, market_state: dict):
        self.direction = direction.upper()
        self.state     = market_state

    def _structure_aligned(self) -> tuple[bool, str]:
        trend = self.state.get("trend", "NEUTRAL").upper()
        if self.direction == "LONG" and "BULL" in trend:
            return True, "Bullish market structure confirmed"
        if self.direction == "SHORT" and "BEAR" in trend:
            return True, "Bearish market structure confirmed"
        return False, f"Structure conflict: trend={trend}, direction={self.direction}"

    def _in_premium_discount(self) -> tuple[bool, str]:
        if self.direction == "LONG":
            if self.state.get("discount_zone", False):
                return True, "Price in discount zone — optimal long location"
            return False, "Price NOT in discount zone — late long entry"
        else:
            if self.state.get("premium_zone", False):
                return True, "Price in premium zone — optimal short location"
            return False, "Price NOT in premium zone — late short entry"

    def _fvg_present(self) -> tuple[bool, str]:
        fvg = self.state.get("nearest_fvg")
        if fvg:
            return True, f"Unmitigated FVG at {fvg.get('bottom', 0):.2f}–{fvg.get('top', 0):.2f}"
        return False, "No unmitigated FVG at entry zone"

    def _ob_retest(self) -> tuple[bool, str]:
        ob = self.state.get("nearest_ob")
        if ob:
            return True, f"Order Block present at {ob.get('level', 0):.2f} ({ob.get('type', 'OB')})"
        return False, "No Order Block confluence"

    def _liquidity_swept(self) -> tuple[bool, str]:
        swept = self.state.get("recent_sweep", False)
        sweep_type = self.state.get("sweep_type", "")
        if self.direction == "LONG" and swept and "LOW" in sweep_type.upper():
            return True, "Buy-side liquidity swept — smart money positioned long"
        if self.direction == "SHORT" and swept and "HIGH" in sweep_type.upper():
            return True, "Sell-side liquidity swept — smart money positioned short"
        return False, "No liquidity sweep detected before entry"

    def _volume_cvd(self) -> tuple[bool, str]:
        rvol      = self.state.get("rvol", 1.0)
        cvd_slope = self.state.get("cvd_slope", 0.0)
        long_ok   = self.direction == "LONG"  and rvol >= 1.3 and cvd_slope > 0
        short_ok  = self.direction == "SHORT" and rvol >= 1.3 and cvd_slope < 0
        if long_ok or short_ok:
            return True, f"Volume ({rvol:.1f}x avg) and CVD slope confirm direction"
        return False, f"Volume/CVD weak (RVOL={rvol:.1f}, CVD slope={cvd_slope:.2f})"

    def evaluate(self) -> SmartEntryResult:
        checks = [
            ("structure_aligned",  self._structure_aligned()),
            ("premium_discount",   self._in_premium_discount()),
            ("fvg_present",        self._fvg_present()),
            ("ob_retest",          self._ob_retest()),
            ("liquidity_swept",    self._liquidity_swept()),
            ("volume_cvd",         self._volume_cvd()),
        ]

        score          = 0.0
        reasons        = []
        reject_reasons = []

        for key, (passed, reason) in checks:
            if passed:
                score += self.WEIGHTS[key]
                reasons.append(f"✓ {reason}")
            else:
                reject_reasons.append(f"✗ {reason}")

        if score >= ELITE_THRESHOLD:
            classification = "ELITE"
        elif score >= HIGH_THRESHOLD:
            classification = "HIGH_QUALITY"
        elif score >= ACCEPT_THRESHOLD:
            classification = "ACCEPTABLE"
        else:
            classification = "REJECT"

        return SmartEntryResult(
            institutional_score=round(score, 1),
            classification=classification,
            reasons=reasons,
            reject_reasons=reject_reasons,
        )
