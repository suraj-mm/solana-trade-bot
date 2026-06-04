"""
Trade Planner — Phase 4.5
===========================
Generates 3 independent execution scenarios (Aggressive / Retest / Deep Pullback)
and selects the optimal scenario based on probability × RR × historical performance.

Signal ≠ Trade.  This planner determines HOW and WHERE to enter.
"""
from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from backend.execution.entry_optimizer import EntryOptimizer, EntryZoneResult

logger = logging.getLogger(__name__)

SCENARIO_LABELS = {"A": "AGGRESSIVE", "B": "RETEST", "C": "DEEP_PULLBACK"}


@dataclass
class TradeScenario:
    label: str          # A | B | C
    style: str          # AGGRESSIVE | RETEST | DEEP_PULLBACK
    entry: float
    stop_loss: float
    tp1: float
    tp2: float
    tp3: float
    rr: float
    probability: float  # 0–100
    grade: str
    entry_quality: float
    reasons: List[str] = field(default_factory=list)


@dataclass
class TradePlan:
    signal_id: str
    direction: str
    symbol: str
    scenarios: List[TradeScenario]
    chosen: TradeScenario
    invalidation_reasons: List[str]
    market_context: Dict


class TradePlanner:
    """
    Produces multi-scenario execution plans.

    Uses the EntryOptimizer zones and the existing risk profile (from context)
    to derive stop loss and take profit levels for each scenario.
    """

    def __init__(
        self,
        signal_id: str,
        direction: str,
        live_price: float,
        market_state: dict,
        signal_confidence: float = 75.0,
        symbol: str = "SOLUSDT",
    ):
        self.signal_id        = signal_id
        self.direction        = direction.upper()
        self.live_price       = live_price
        self.market_state     = market_state
        self.signal_confidence = signal_confidence
        self.symbol           = symbol

        self.optimizer = EntryOptimizer(live_price, direction, market_state)

    def _sl_tp(self, entry: float, atr: float) -> Dict[str, float]:
        """Derive SL/TP levels based on entry and ATR context."""
        if self.direction == "LONG":
            sl  = round(entry - atr * 1.5, 3)
            tp1 = round(entry + atr * 1.5, 3)   # 1R
            tp2 = round(entry + atr * 3.0, 3)   # 2R
            tp3 = round(entry + atr * 5.0, 3)   # 3.3R
        else:
            sl  = round(entry + atr * 1.5, 3)
            tp1 = round(entry - atr * 1.5, 3)
            tp2 = round(entry - atr * 3.0, 3)
            tp3 = round(entry - atr * 5.0, 3)

        risk   = abs(entry - sl)
        reward = abs(tp2 - entry)
        rr     = round(reward / risk, 2) if risk > 0 else 0.0
        return {"sl": sl, "tp1": tp1, "tp2": tp2, "tp3": tp3, "rr": rr}

    def _scenario_probability(self, zone: EntryZoneResult, base_confidence: float) -> float:
        """
        Blends signal confidence with entry quality and execution style.
        Retest entries receive a probability boost; aggressive entries are penalised.
        """
        style_adj = {"AGGRESSIVE": -8, "RETEST": +5, "DEEP_PULLBACK": -12}
        adj  = style_adj.get(zone.entry_style, 0)
        prob = base_confidence + (zone.entry_quality - 60) * 0.15 + adj
        return round(max(30.0, min(99.0, prob)), 1)

    def build(self) -> TradePlan:
        atr    = self.market_state.get("atr", self.live_price * 0.005)
        zones  = self.optimizer.compute_all_zones()

        # Map zones to scenarios A/B/C by entry style
        style_map = {z.entry_style: z for z in zones}
        ordered_styles = ["AGGRESSIVE", "RETEST", "DEEP_PULLBACK"]
        labels         = ["A", "B", "C"]

        scenarios: List[TradeScenario] = []
        for label, style in zip(labels, ordered_styles):
            zone = style_map.get(style)
            if not zone:
                continue
            entry   = round((zone.zone_low + zone.zone_high) / 2, 3)
            levels  = self._sl_tp(entry, atr)
            prob    = self._scenario_probability(zone, self.signal_confidence)

            scenarios.append(TradeScenario(
                label=label,
                style=style,
                entry=entry,
                stop_loss=levels["sl"],
                tp1=levels["tp1"],
                tp2=levels["tp2"],
                tp3=levels["tp3"],
                rr=levels["rr"],
                probability=prob,
                grade=zone.grade,
                entry_quality=zone.entry_quality,
                reasons=zone.confluence_reasons,
            ))

        # ---- Rank and choose best scenario ----
        # Score = probability × RR (expected value proxy)
        def ev_score(s: TradeScenario) -> float:
            return s.probability * s.rr

        best = max(scenarios, key=ev_score) if scenarios else scenarios[0]

        invalidation = [
            "Sweep low broken" if self.direction == "LONG" else "Sweep high broken",
            "Open Interest collapse (>15% drop)",
            f"Bearish CVD divergence on entry candle" if self.direction == "LONG" else "Bullish CVD divergence on entry candle",
            "Price closes below entry zone without retest" if self.direction == "LONG" else "Price closes above entry zone without retest",
        ]

        return TradePlan(
            signal_id=self.signal_id,
            direction=self.direction,
            symbol=self.symbol,
            scenarios=scenarios,
            chosen=best,
            invalidation_reasons=invalidation,
            market_context=self.market_state,
        )
