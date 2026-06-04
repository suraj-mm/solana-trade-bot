"""
Missed Trade Engine — Phase 4.5 (Architectural Fix)
======================================================
Tracks trades the system chose NOT to chase.

Professional traders miss trades. They do not move entries.
They do not chase. They accept the miss, record it, and wait for the
next setup. This engine tracks that analytics.

Answers the question:
  "Would chasing have been profitable?"
  → Usually NO. This data trains discipline.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import List

logger = logging.getLogger(__name__)

MAX_HISTORY = 50


@dataclass
class MissedTrade:
    """Record of a trade setup that was not taken because price ran away."""
    snapshot_id: str
    direction: str
    symbol: str
    zone_low: float
    zone_high: float
    price_at_setup: float
    price_when_missed: float
    price_at_tp1: float       # hypothetical: what price would be at TP1
    missed_at: str            # ISO datetime string
    chase_would_profit: bool  # if we had chased, would it have worked? (hindsight)
    chase_rr: float           # RR if we had chased from current price
    reason: str


class MissedTradeStore:
    """In-memory circular buffer of missed trades."""

    def __init__(self):
        self._trades: List[MissedTrade] = []

    def record(self, trade: MissedTrade) -> None:
        self._trades.append(trade)
        if len(self._trades) > MAX_HISTORY:
            self._trades.pop(0)
        logger.info(
            f"[MissedTrade] Recorded miss: {trade.snapshot_id} "
            f"| Zone: {trade.zone_low}–{trade.zone_high} "
            f"| Price ran to: {trade.price_when_missed}"
        )

    def all(self) -> List[MissedTrade]:
        return list(reversed(self._trades))  # newest first

    def count(self) -> int:
        return len(self._trades)

    def to_api_list(self) -> list:
        return [
            {
                "snapshot_id":        t.snapshot_id,
                "direction":          t.direction,
                "symbol":             t.symbol,
                "zone_low":           t.zone_low,
                "zone_high":          t.zone_high,
                "price_at_setup":     t.price_at_setup,
                "price_when_missed":  t.price_when_missed,
                "missed_at":          t.missed_at,
                "chase_would_profit": t.chase_would_profit,
                "chase_rr":           round(t.chase_rr, 2),
                "reason":             t.reason,
                "lesson":             (
                    "Chasing would have worked — but RR was damaged."
                    if t.chase_would_profit
                    else "Correct to skip. Price reversed after breaking zone."
                ),
            }
            for t in self.all()
        ]


def build_missed_trade_record(
    snapshot_id: str,
    direction: str,
    symbol: str,
    zone_low: float,
    zone_high: float,
    price_at_setup: float,
    price_when_missed: float,
    tp1: float,
    tp2: float,
    stop_loss: float,
    reason: str,
) -> MissedTrade:
    """
    Construct a MissedTrade record.

    Evaluates whether chasing would have been profitable (for analytics only).
    The answer is NEVER a reason to chase — this is purely for learning.
    """
    # Would chasing have worked? Did price go to TP1 from the missed level?
    if direction == "LONG":
        chase_entry = price_when_missed
        chase_sl    = stop_loss
        chase_reward = tp1 - chase_entry
        chase_risk   = chase_entry - chase_sl
    else:
        chase_entry = price_when_missed
        chase_sl    = stop_loss
        chase_reward = chase_entry - tp1
        chase_risk   = chase_sl - chase_entry

    if chase_risk > 0:
        chase_rr = chase_reward / chase_risk
        chase_would_profit = chase_rr > 1.0
    else:
        chase_rr = 0.0
        chase_would_profit = False

    return MissedTrade(
        snapshot_id        = snapshot_id,
        direction          = direction,
        symbol             = symbol,
        zone_low           = zone_low,
        zone_high          = zone_high,
        price_at_setup     = price_at_setup,
        price_when_missed  = price_when_missed,
        price_at_tp1       = tp1,
        missed_at          = datetime.now(timezone.utc).isoformat(),
        chase_would_profit = chase_would_profit,
        chase_rr           = chase_rr,
        reason             = reason,
    )


# Module-level singleton
MISSED_STORE = MissedTradeStore()
