"""
Entry Optimization Engine — Phase 4.5
=======================================
Determines OPTIMAL entry location (not just direction) using ICT/SMC concepts.
Reads existing FVG, OrderBlock, Structure, and Liquidity state from the DB
without modifying any of those engines.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import List, Optional

import httpx

logger = logging.getLogger(__name__)


@dataclass
class EntryZoneResult:
    entry_type: str          # FVG_RETEST | OB_RETEST | SUPPORT_BOUNCE | DISCOUNT_ZONE
    zone_low: float
    zone_high: float
    entry_quality: float     # 0–100
    grade: str               # A+ | A | B | C
    entry_style: str         # AGGRESSIVE | RETEST | DEEP_PULLBACK
    confluence_reasons: List[str] = field(default_factory=list)


class EntryOptimizer:
    """
    Never asks "should we go long?" — only asks "WHERE should we go long?".

    Reads live price + structural context to compute entry zones across
    three execution styles: Aggressive, Retest, and Deep Pullback.
    """

    GRADE_THRESHOLDS = {"A+": 85, "A": 70, "B": 50, "C": 0}

    def __init__(self, live_price: float, direction: str, market_state: dict):
        self.live_price = live_price
        self.direction = direction.upper()          # LONG | SHORT
        self.market_state = market_state            # snapshot from terminal_api

    def _grade(self, score: float) -> str:
        for grade, threshold in self.GRADE_THRESHOLDS.items():
            if score >= threshold:
                return grade
        return "C"

    def _compute_aggressive_zone(self) -> EntryZoneResult:
        """Entry at or near current market price — lowest quality, fastest fill."""
        atr = self.market_state.get("atr", self.live_price * 0.005)
        if self.direction == "LONG":
            low  = round(self.live_price - atr * 0.2, 3)
            high = round(self.live_price, 3)
        else:
            low  = round(self.live_price, 3)
            high = round(self.live_price + atr * 0.2, 3)

        reasons = ["Immediate market entry", "No retest required"]
        score   = 45.0  # Aggressive entries rarely score A-grade

        # Boost if already in discount zone (LONG) or premium zone (SHORT)
        regime = self.market_state.get("regime", "")
        if self.direction == "LONG" and self.market_state.get("discount_zone", False):
            score += 15
            reasons.append("Price in discount zone")
        if self.direction == "SHORT" and self.market_state.get("premium_zone", False):
            score += 15
            reasons.append("Price in premium zone")

        return EntryZoneResult(
            entry_type="MARKET_ENTRY",
            zone_low=low,
            zone_high=high,
            entry_quality=round(score, 1),
            grade=self._grade(score),
            entry_style="AGGRESSIVE",
            confluence_reasons=reasons,
        )

    def _compute_retest_zone(self) -> EntryZoneResult:
        """FVG or OB retest — institutional quality, wait for price to return."""
        atr = self.market_state.get("atr", self.live_price * 0.005)
        fvg = self.market_state.get("nearest_fvg")
        ob  = self.market_state.get("nearest_ob")

        reasons = []
        score   = 60.0

        if self.direction == "LONG":
            anchor = fvg["bottom"] if fvg else (ob["level"] if ob else self.live_price - atr * 1.5)
            low  = round(anchor - atr * 0.1, 3)
            high = round(anchor + atr * 0.3, 3)
            entry_type = "FVG_RETEST" if fvg else ("OB_RETEST" if ob else "STRUCTURE_SUPPORT")
        else:
            anchor = fvg["top"] if fvg else (ob["level"] if ob else self.live_price + atr * 1.5)
            low  = round(anchor - atr * 0.3, 3)
            high = round(anchor + atr * 0.1, 3)
            entry_type = "FVG_RETEST" if fvg else ("OB_RETEST" if ob else "STRUCTURE_RESISTANCE")

        if fvg:
            score += 15
            reasons.append(f"FVG present at zone ({fvg.get('bottom', anchor):.2f}–{fvg.get('top', anchor):.2f})")
        if ob:
            score += 10
            reasons.append(f"Order block confluence at {ob.get('level', anchor):.2f}")
        reasons.append("Waiting for price to return to zone before entry")

        return EntryZoneResult(
            entry_type=entry_type,
            zone_low=low,
            zone_high=high,
            entry_quality=round(min(score, 100), 1),
            grade=self._grade(score),
            entry_style="RETEST",
            confluence_reasons=reasons,
        )

    def _compute_deep_pullback_zone(self) -> EntryZoneResult:
        """Deeper discount/premium — highest RR, lowest fill probability."""
        atr = self.market_state.get("atr", self.live_price * 0.005)

        if self.direction == "LONG":
            anchor = self.live_price - atr * 3.0
            low  = round(anchor - atr * 0.2, 3)
            high = round(anchor + atr * 0.2, 3)
        else:
            anchor = self.live_price + atr * 3.0
            low  = round(anchor - atr * 0.2, 3)
            high = round(anchor + atr * 0.2, 3)

        reasons = [
            "Deep pullback into extreme discount/premium",
            "Highest theoretical RR",
            "Lower fill probability — use limit orders",
        ]
        score = 55.0
        if self.market_state.get("major_liquidity_below" if self.direction == "LONG" else "major_liquidity_above"):
            score += 15
            reasons.append("Major liquidity pool present at zone")

        return EntryZoneResult(
            entry_type="DEEP_PULLBACK",
            zone_low=low,
            zone_high=high,
            entry_quality=round(score, 1),
            grade=self._grade(score),
            entry_style="DEEP_PULLBACK",
            confluence_reasons=reasons,
        )

    def compute_all_zones(self) -> List[EntryZoneResult]:
        """Returns ranked list: [aggressive, retest, deep_pullback]."""
        zones = [
            self._compute_aggressive_zone(),
            self._compute_retest_zone(),
            self._compute_deep_pullback_zone(),
        ]
        zones.sort(key=lambda z: z.entry_quality, reverse=True)
        return zones

    def best_zone(self) -> EntryZoneResult:
        return self.compute_all_zones()[0]
