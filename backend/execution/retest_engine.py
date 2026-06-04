"""
Retest Engine — Phase 4.5
===========================
Monitors price revisits to confirmation zones AFTER structural events.

Philosophy:  BOS → Wait → FVG Retest → Volume Confirmed → READY_TO_EXECUTE
Never fires immediately on a BOS.  Patience is alpha.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Optional

logger = logging.getLogger(__name__)

# ---- State machine values --------------------------------------------------
RETEST_WAITING      = "WAITING"
RETEST_READY        = "READY"
RETEST_INVALIDATED  = "INVALIDATED"


@dataclass
class RetestEvaluation:
    status: str                 # WAITING | READY | INVALIDATED
    retest_type: str            # BOS_RETEST | FVG_RETEST | OB_RETEST | CHOCH_RETEST
    trigger_price: float
    zone_low: float
    zone_high: float
    volume_confirmed: bool
    oi_confirmed: bool
    cvd_confirmed: bool
    retest_quality: float       # 0–100
    reason: str


class RetestEngine:
    """
    Evaluates whether price has made a QUALITY revisit to the entry zone.

    Inputs:
        live_price      — current market price
        zone_low/high   — the target entry zone
        market_state    — snapshot containing volume, OI delta, CVD, structure events
        direction       — LONG | SHORT
    """

    QUALITY_WEIGHTS = {
        "zone_touch":        30,
        "volume_confirmed":  25,
        "oi_confirmed":      25,
        "cvd_confirmed":     20,
    }

    def __init__(
        self,
        live_price: float,
        zone_low: float,
        zone_high: float,
        market_state: dict,
        direction: str,
    ):
        self.live_price   = live_price
        self.zone_low     = zone_low
        self.zone_high    = zone_high
        self.state        = market_state
        self.direction    = direction.upper()

    def _price_in_zone(self) -> bool:
        return self.zone_low <= self.live_price <= self.zone_high

    def _price_invalidated(self) -> bool:
        """Price has moved decisively through the zone in the wrong direction."""
        if self.direction == "LONG":
            # A confirmed candle close BELOW zone_low invalidates
            return self.live_price < (self.zone_low - (self.zone_high - self.zone_low))
        else:
            return self.live_price > (self.zone_high + (self.zone_high - self.zone_low))

    def _volume_confirmed(self) -> bool:
        """Volume spike relative to recent average signals institutional interest."""
        rvol = self.state.get("rvol", 1.0)
        return rvol >= 1.4

    def _oi_confirmed(self) -> bool:
        """Rising OI on retest = new positions being opened (real conviction)."""
        oi_delta = self.state.get("oi_delta_pct", 0.0)
        if self.direction == "LONG":
            return oi_delta > 0.5     # OI expanding long
        return oi_delta < -0.5        # OI expanding short

    def _cvd_confirmed(self) -> bool:
        """CVD slope must agree with trade direction."""
        cvd_slope = self.state.get("cvd_slope", 0.0)
        if self.direction == "LONG":
            return cvd_slope > 0
        return cvd_slope < 0

    def _detect_retest_type(self) -> str:
        events = self.state.get("recent_structure_events", [])
        if "CHOCH" in events:
            return "CHOCH_RETEST"
        if "BOS" in events:
            return "BOS_RETEST"
        if self.state.get("nearest_fvg"):
            return "FVG_RETEST"
        if self.state.get("nearest_ob"):
            return "OB_RETEST"
        return "STRUCTURE_RETEST"

    def evaluate(self) -> RetestEvaluation:
        retest_type = self._detect_retest_type()

        # 1. Check invalidation first
        if self._price_invalidated():
            return RetestEvaluation(
                status=RETEST_INVALIDATED,
                retest_type=retest_type,
                trigger_price=self.live_price,
                zone_low=self.zone_low,
                zone_high=self.zone_high,
                volume_confirmed=False,
                oi_confirmed=False,
                cvd_confirmed=False,
                retest_quality=0.0,
                reason="Price closed through invalidation level",
            )

        # 2. Check if price is currently in the zone
        in_zone   = self._price_in_zone()
        vol_ok    = self._volume_confirmed()
        oi_ok     = self._oi_confirmed()
        cvd_ok    = self._cvd_confirmed()

        if not in_zone:
            return RetestEvaluation(
                status=RETEST_WAITING,
                retest_type=retest_type,
                trigger_price=self.live_price,
                zone_low=self.zone_low,
                zone_high=self.zone_high,
                volume_confirmed=False,
                oi_confirmed=False,
                cvd_confirmed=False,
                retest_quality=0.0,
                reason=f"Waiting for price to reach zone {self.zone_low:.2f}–{self.zone_high:.2f}",
            )

        # 3. Price is in zone — compute quality score
        score = self.QUALITY_WEIGHTS["zone_touch"]
        if vol_ok:
            score += self.QUALITY_WEIGHTS["volume_confirmed"]
        if oi_ok:
            score += self.QUALITY_WEIGHTS["oi_confirmed"]
        if cvd_ok:
            score += self.QUALITY_WEIGHTS["cvd_confirmed"]

        # Minimum 2 confirmations required for READY status
        confirmations = sum([vol_ok, oi_ok, cvd_ok])
        status = RETEST_READY if confirmations >= 2 else RETEST_WAITING
        reason = (
            "Retest confirmed — execution window open"
            if status == RETEST_READY
            else f"In zone but awaiting confirmation ({confirmations}/3)"
        )

        return RetestEvaluation(
            status=status,
            retest_type=retest_type,
            trigger_price=self.live_price,
            zone_low=self.zone_low,
            zone_high=self.zone_high,
            volume_confirmed=vol_ok,
            oi_confirmed=oi_ok,
            cvd_confirmed=cvd_ok,
            retest_quality=float(score),
            reason=reason,
        )
