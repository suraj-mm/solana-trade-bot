"""
Risk Quality Filter — Phase 4.5
=================================
Rejects bad trades EVEN when the signal is technically valid.
Professionals don't take every setup — they take the BEST setups.
"""
from __future__ import annotations
import logging
from dataclasses import dataclass
from typing import List

logger = logging.getLogger(__name__)


@dataclass
class RiskQualityResult:
    verdict: str            # ACCEPT | CAUTION | REJECT
    reasons: List[str]
    rr: float


class RiskQualityFilter:
    """
    Hard-coded rejection rules that override signal quality.
    If ANY critical rule fires → REJECT immediately.
    """

    MIN_RR            = 2.0
    CAUTION_RR        = 2.5
    MAX_OVEREXTENSION = 0.02   # 2% above entry zone from current price = overextended

    def __init__(self, direction: str, live_price: float, entry: float,
                 stop_loss: float, tp2: float, market_state: dict):
        self.direction   = direction.upper()
        self.live_price  = live_price
        self.entry       = entry
        self.stop_loss   = stop_loss
        self.tp2         = tp2
        self.state       = market_state

    @property
    def rr(self) -> float:
        risk   = abs(self.entry - self.stop_loss)
        reward = abs(self.tp2  - self.entry)
        return round(reward / risk, 2) if risk > 0 else 0.0

    def _check_minimum_rr(self) -> tuple[bool, str]:
        if self.rr < self.MIN_RR:
            return True, f"RR {self.rr:.2f} below minimum threshold ({self.MIN_RR}x) — REJECT"
        return False, ""

    def _check_late_entry(self) -> tuple[bool, str]:
        """Price has moved too far from ideal entry zone."""
        if self.direction == "LONG":
            overext = (self.live_price - self.entry) / max(self.entry, 1)
        else:
            overext = (self.entry - self.live_price) / max(self.entry, 1)
        if overext > self.MAX_OVEREXTENSION:
            return True, f"Late entry detected: price {self.live_price:.2f} vs zone entry {self.entry:.2f} (+{overext*100:.1f}%) — REJECT"
        return False, ""

    def _check_near_resistance(self) -> tuple[bool, str]:
        resistance = self.state.get("nearest_resistance")
        if resistance and self.direction == "LONG":
            dist = abs(resistance - self.entry) / max(self.entry, 1)
            if dist < 0.005:   # within 0.5% of resistance
                return True, f"Entry within 0.5% of major resistance at {resistance:.2f} — REJECT"
        return False, ""

    def _check_near_liquidity_target(self) -> tuple[bool, str]:
        liq = self.state.get("nearest_liquidity_target")
        if liq and self.direction == "LONG":
            dist = abs(liq - self.entry) / max(self.entry, 1)
            if dist < 0.003:
                return True, f"Major liquidity target already reached ({liq:.2f}) — reversal risk HIGH"
        return False, ""

    def _check_overextended_move(self) -> tuple[bool, str]:
        atr        = self.state.get("atr", self.live_price * 0.005)
        move_pct   = self.state.get("recent_move_pct", 0.0)
        if abs(move_pct) > atr * 4:
            return True, f"Overextended move detected ({move_pct:.1f}% > 4×ATR) — mean reversion risk"
        return False, ""

    def _check_premium_discount_mismatch(self) -> tuple[bool, str]:
        if self.direction == "LONG" and self.state.get("premium_zone", False):
            return True, "LONG attempted from PREMIUM zone — counter to institutional flow"
        if self.direction == "SHORT" and self.state.get("discount_zone", False):
            return True, "SHORT attempted from DISCOUNT zone — counter to institutional flow"
        return False, ""

    def evaluate(self) -> RiskQualityResult:
        critical_checks = [
            self._check_minimum_rr(),
            self._check_late_entry(),
            self._check_near_resistance(),
            self._check_near_liquidity_target(),
            self._check_overextended_move(),
            self._check_premium_discount_mismatch(),
        ]

        reject_reasons  = [msg for failed, msg in critical_checks if failed and msg]

        if reject_reasons:
            return RiskQualityResult(verdict="REJECT", reasons=reject_reasons, rr=self.rr)

        # Caution if RR is below preferred threshold
        if self.rr < self.CAUTION_RR:
            return RiskQualityResult(
                verdict="CAUTION",
                reasons=[f"RR {self.rr:.2f}x is below preferred {self.CAUTION_RR}x — proceed with reduced size"],
                rr=self.rr,
            )

        return RiskQualityResult(verdict="ACCEPT", reasons=["All quality filters passed"], rr=self.rr)
