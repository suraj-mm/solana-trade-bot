"""
Trade Planning Intelligence — Phase 1.2
========================================
Tier 9 of the BEYORA Intelligence Stack.

Generates 3 FROZEN trade plans per signal:
  - AGGRESSIVE: Limit at OB/FVG, tight stop below wick
  - BALANCED: Limit at midpoint, stop below structure
  - CONSERVATIVE: Market on confirmation candle, stop below swing

CRITICAL RULE: Once plans are frozen (is_locked=True),
entry/stop/target values NEVER change until trade closes or invalidates.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


# ── Plan Type Constants ────────────────────────────────────────────────────────
PLAN_AGGRESSIVE   = "AGGRESSIVE"
PLAN_BALANCED     = "BALANCED"
PLAN_CONSERVATIVE = "CONSERVATIVE"

ENTRY_LIMIT      = "LIMIT"
ENTRY_MARKET     = "MARKET"
ENTRY_STOP_LIMIT = "STOP_LIMIT"

STATUS_PENDING     = "PENDING"
STATUS_ACTIVE      = "ACTIVE"
STATUS_TRIGGERED   = "TRIGGERED"
STATUS_CLOSED_WIN  = "CLOSED_WIN"
STATUS_CLOSED_LOSS = "CLOSED_LOSS"
STATUS_INVALIDATED = "INVALIDATED"


@dataclass(frozen=True)
class TradePlan:
    """
    A single frozen trade plan.
    Once created with is_locked=True, no field may be mutated.
    """
    plan_type:          str             # AGGRESSIVE | BALANCED | CONSERVATIVE
    direction:          str             # LONG | SHORT
    entry_price:        float
    entry_type:         str             # LIMIT | MARKET | STOP_LIMIT
    stop_loss:          float
    stop_basis:         str             # ATR_BELOW_WICK | BELOW_STRUCTURE | etc.
    tp1:                float
    tp1_basis:          str
    tp2:                Optional[float] = None
    tp2_basis:          Optional[str]   = None
    tp3:                Optional[float] = None
    tp3_basis:          Optional[str]   = None
    risk_reward_tp1:    float           = 0.0
    risk_reward_tp2:    float           = 0.0
    risk_reward_tp3:    float           = 0.0
    risk_amount_pct:    float           = 1.0
    retest_required:    bool            = False
    retest_level:       Optional[float] = None
    retest_quality:     Optional[str]   = None
    plan_confidence:    float           = 0.0
    plan_grade:         str             = "C"
    invalidation_price: Optional[float] = None
    invalidation_reason: Optional[str]  = None

    def risk_distance(self) -> float:
        """Distance from entry to stop loss in price units."""
        return abs(self.entry_price - self.stop_loss)

    def reward_distance(self, tp: float) -> float:
        return abs(tp - self.entry_price)

    def calc_rr(self, tp: float) -> float:
        risk = self.risk_distance()
        return self.reward_distance(tp) / risk if risk > 0 else 0.0

    def is_valid(self) -> bool:
        """Basic sanity check on a trade plan."""
        if self.direction == "LONG":
            return self.stop_loss < self.entry_price < self.tp1
        else:
            return self.stop_loss > self.entry_price > self.tp1

    def to_dict(self) -> dict:
        return {
            "plan_type":          self.plan_type,
            "direction":          self.direction,
            "entry_price":        self.entry_price,
            "entry_type":         self.entry_type,
            "stop_loss":          self.stop_loss,
            "stop_basis":         self.stop_basis,
            "tp1":                self.tp1,
            "tp1_basis":          self.tp1_basis,
            "tp2":                self.tp2,
            "tp2_basis":          self.tp2_basis,
            "tp3":                self.tp3,
            "tp3_basis":          self.tp3_basis,
            "risk_reward_tp1":    self.risk_reward_tp1,
            "risk_reward_tp2":    self.risk_reward_tp2,
            "risk_reward_tp3":    self.risk_reward_tp3,
            "risk_amount_pct":    self.risk_amount_pct,
            "retest_required":    self.retest_required,
            "retest_level":       self.retest_level,
            "retest_quality":     self.retest_quality,
            "plan_confidence":    self.plan_confidence,
            "plan_grade":         self.plan_grade,
            "invalidation_price": self.invalidation_price,
        }


@dataclass(frozen=True)
class TradePlanSet:
    """All three frozen plans for one signal direction."""
    direction:    str
    aggressive:   Optional[TradePlan] = None
    balanced:     Optional[TradePlan] = None
    conservative: Optional[TradePlan] = None
    best_plan:    Optional[str]       = None   # Which plan is recommended
    timestamp:    int                 = 0

    def all_plans(self) -> list[TradePlan]:
        return [p for p in [self.aggressive, self.balanced, self.conservative] if p]

    def get_plan(self, plan_type: str) -> Optional[TradePlan]:
        return {
            PLAN_AGGRESSIVE:   self.aggressive,
            PLAN_BALANCED:     self.balanced,
            PLAN_CONSERVATIVE: self.conservative,
        }.get(plan_type)


# Null sentinel
NULL_TRADE_PLAN_SET = TradePlanSet(direction="NONE")
