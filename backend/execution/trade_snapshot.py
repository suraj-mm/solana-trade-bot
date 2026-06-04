"""
Trade Plan Snapshot — Phase 4.5 (Architectural Fix)
=====================================================
THE CORE OF IMMUTABLE TRADE PLANNING.

A TradePlanSnapshot is created ONCE when a valid setup is detected.
It is NEVER recalculated. It is NEVER modified.
The market moves. The plan stays frozen.

Only three things can end a plan:
  1. Price hits the entry zone and trade becomes ACTIVE
  2. Price breaks the invalidation level (hard SL) → INVALIDATED
  3. Price runs away without touching zone → MISSED
  4. Manual override via API

This module provides:
  - TradePlanSnapshot  dataclass
  - ActivePlanStore    singleton in-memory store
"""
from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, List, Optional

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Frozen snapshot dataclass
# ---------------------------------------------------------------------------

@dataclass
class FrozenScenario:
    """One of the 3 execution scenarios — frozen at plan creation time."""
    label: str                 # A | B | C
    style: str                 # AGGRESSIVE | RETEST | DEEP_PULLBACK
    entry: float
    stop_loss: float
    tp1: float
    tp2: float
    tp3: float
    rr: float
    probability: float
    grade: str
    reasons: List[str] = field(default_factory=list)


@dataclass
class TradePlanSnapshot:
    """
    Immutable record of a complete trade plan.

    Created once. Never recalculated. Serves as the single source of truth
    for all entry, SL, TP, and probability values shown to the trader.
    """
    # Identity
    snapshot_id: str
    created_at: datetime
    price_at_setup: float      # live price at the MOMENT the plan was frozen

    # Direction
    direction: str             # LONG | SHORT
    symbol: str

    # Entry zone (FROZEN — never changes)
    entry_zone_low: float
    entry_zone_high: float
    entry_type: str            # FVG_RETEST | OB_RETEST | MARKET_ENTRY | ...
    chosen_scenario: str       # A | B | C

    # Risk levels (FROZEN)
    stop_loss: float           # hard stop — if broken, plan is INVALIDATED
    tp1: float
    tp2: float
    tp3: float
    expected_rr: float
    probability: float
    confidence_grade: str      # A+ | A | B | C

    # Context snapshot (frozen at creation time)
    daily_bias: str
    h4_bias: str
    h1_bias: str
    m15_bias: str
    htf_alignment: str
    context_score: float
    context_narrative: str

    # Analysis (frozen)
    confluence_reasons: List[str]
    invalidation_triggers: List[str]
    smart_score: float
    atr_at_setup: float        # ATR when plan was built — for reference only

    # All 3 scenarios (frozen)
    scenarios: List[FrozenScenario] = field(default_factory=list)

    # State
    is_active: bool = True
    invalidated_at: Optional[datetime] = None
    invalidation_reason: Optional[str] = None
    missed_at: Optional[datetime] = None
    missed_reason: Optional[str] = None

    @property
    def age_minutes(self) -> float:
        """How many minutes old is this plan?"""
        now = datetime.now(timezone.utc)
        created = self.created_at
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        return round((now - created).total_seconds() / 60, 1)

    @property
    def zone_midpoint(self) -> float:
        return round((self.entry_zone_low + self.entry_zone_high) / 2, 3)

    def invalidate(self, reason: str) -> None:
        """Permanently invalidate this plan. Cannot be undone."""
        self.is_active = False
        self.invalidated_at = datetime.now(timezone.utc)
        self.invalidation_reason = reason
        logger.warning(
            f"[TradePlan] INVALIDATED: {self.snapshot_id} | Reason: {reason}"
        )

    def mark_missed(self, reason: str) -> None:
        """Mark this plan as a missed trade. Cannot be undone."""
        self.is_active = False
        self.missed_at = datetime.now(timezone.utc)
        self.missed_reason = reason
        logger.info(
            f"[TradePlan] MISSED: {self.snapshot_id} | Reason: {reason}"
        )

    def to_dict(self) -> dict:
        """Full serialisation for the API response."""
        return {
            "snapshot_id":      self.snapshot_id,
            "created_at":       self.created_at.isoformat(),
            "price_at_setup":   self.price_at_setup,
            "age_minutes":      self.age_minutes,
            "direction":        self.direction,
            "symbol":           self.symbol,
            "entry_zone_low":   self.entry_zone_low,
            "entry_zone_high":  self.entry_zone_high,
            "entry_type":       self.entry_type,
            "chosen_scenario":  self.chosen_scenario,
            "stop_loss":        self.stop_loss,
            "tp1":              self.tp1,
            "tp2":              self.tp2,
            "tp3":              self.tp3,
            "expected_rr":      self.expected_rr,
            "probability":      self.probability,
            "confidence_grade": self.confidence_grade,
            "daily_bias":       self.daily_bias,
            "h4_bias":          self.h4_bias,
            "h1_bias":          self.h1_bias,
            "m15_bias":         self.m15_bias,
            "htf_alignment":    self.htf_alignment,
            "context_score":    self.context_score,
            "context_narrative": self.context_narrative,
            "confluence_reasons": self.confluence_reasons,
            "invalidation_triggers": self.invalidation_triggers,
            "smart_score":      self.smart_score,
            "atr_at_setup":     self.atr_at_setup,
            "is_active":        self.is_active,
            "invalidated_at":   self.invalidated_at.isoformat() if self.invalidated_at else None,
            "invalidation_reason": self.invalidation_reason,
            "missed_at":        self.missed_at.isoformat() if self.missed_at else None,
            "missed_reason":    self.missed_reason,
            "scenarios": [
                {
                    "label":       s.label,
                    "style":       s.style,
                    "entry":       s.entry,
                    "stop_loss":   s.stop_loss,
                    "tp1":         s.tp1,
                    "tp2":         s.tp2,
                    "tp3":         s.tp3,
                    "rr":          s.rr,
                    "probability": s.probability,
                    "grade":       s.grade,
                    "reasons":     s.reasons,
                }
                for s in self.scenarios
            ],
        }


# ---------------------------------------------------------------------------
# Active Plan Store — singleton, module-level
# ---------------------------------------------------------------------------

class ActivePlanStore:
    """
    In-memory store for the ONE active trade plan.

    Design:
    - Only ONE plan is active at a time.
    - The plan is NEVER recalculated after creation.
    - History of recent plans is kept for audit trail.
    """
    MAX_HISTORY = 20

    def __init__(self) -> None:
        self._active: Optional[TradePlanSnapshot] = None
        self._history: List[TradePlanSnapshot] = []

    @property
    def active(self) -> Optional[TradePlanSnapshot]:
        return self._active

    def set(self, plan: TradePlanSnapshot) -> None:
        """Register a new frozen plan as the active plan."""
        if self._active is not None:
            # Archive the old plan
            self._history.append(self._active)
            if len(self._history) > self.MAX_HISTORY:
                self._history.pop(0)
        self._active = plan
        logger.info(
            f"[ActivePlanStore] New plan frozen: {plan.snapshot_id} "
            f"| Price at setup: {plan.price_at_setup} "
            f"| Zone: {plan.entry_zone_low}–{plan.entry_zone_high} "
            f"| SL: {plan.stop_loss} | TP2: {plan.tp2}"
        )

    def clear(self) -> None:
        """Remove the active plan without archiving (forced reset)."""
        if self._active:
            self._history.append(self._active)
        self._active = None
        logger.info("[ActivePlanStore] Active plan cleared.")

    def history(self) -> List[TradePlanSnapshot]:
        return list(self._history)

    def has_active(self) -> bool:
        return self._active is not None and self._active.is_active


# Module-level singleton — imported by terminal_api.py
PLAN_STORE = ActivePlanStore()


# ---------------------------------------------------------------------------
# Factory: build TradePlanSnapshot from TradePlan output
# ---------------------------------------------------------------------------

def snapshot_from_plan(plan, context, live_price: float, atr: float) -> TradePlanSnapshot:
    """
    Freeze a TradePlan into an immutable TradePlanSnapshot.

    Called ONCE when a new setup is detected. Never called again until the
    plan is invalidated or missed.

    Args:
        plan:       TradePlan from TradePlanner.build()
        context:    ContextResult from MarketContextEngine.evaluate()
        live_price: Current market price AT THE MOMENT OF PLAN CREATION
        atr:        ATR AT THE MOMENT OF PLAN CREATION
    """
    chosen = plan.chosen

    frozen_scenarios = [
        FrozenScenario(
            label=s.label,
            style=s.style,
            entry=s.entry,
            stop_loss=s.stop_loss,
            tp1=s.tp1,
            tp2=s.tp2,
            tp3=s.tp3,
            rr=s.rr,
            probability=s.probability,
            grade=s.grade,
            reasons=list(s.reasons),
        )
        for s in plan.scenarios
    ]

    def _grade(prob: float) -> str:
        if prob >= 85: return "A+"
        if prob >= 75: return "A"
        if prob >= 60: return "B"
        return "C"

    return TradePlanSnapshot(
        snapshot_id      = str(uuid.uuid4())[:8].upper(),
        created_at       = datetime.now(timezone.utc),
        price_at_setup   = live_price,
        direction        = plan.direction,
        symbol           = plan.symbol,
        entry_zone_low   = chosen.entry - atr * 0.3,
        entry_zone_high  = chosen.entry + atr * 0.3,
        entry_type       = chosen.style,
        chosen_scenario  = chosen.label,
        stop_loss        = chosen.stop_loss,
        tp1              = chosen.tp1,
        tp2              = chosen.tp2,
        tp3              = chosen.tp3,
        expected_rr      = chosen.rr,
        probability      = chosen.probability,
        confidence_grade = _grade(chosen.probability),
        daily_bias       = context.daily_bias,
        h4_bias          = context.h4_bias,
        h1_bias          = context.h1_bias,
        m15_bias         = context.m15_bias,
        htf_alignment    = context.alignment,
        context_score    = context.context_score,
        context_narrative = context.narrative,
        confluence_reasons   = list(chosen.reasons),
        invalidation_triggers = list(plan.invalidation_reasons),
        smart_score      = 0.0,   # filled by SmartEntryEngine when evaluated
        atr_at_setup     = atr,
        scenarios        = frozen_scenarios,
        is_active        = True,
    )
