"""
Trade Output Engine — Phase 4.5
=================================
Replaces the simplistic "LONG, Entry: 180" output with a full institutional
execution brief. This is what a professional futures trader needs to act.
"""
from __future__ import annotations
import logging
from dataclasses import dataclass, field
from typing import List, Optional

from backend.execution.trade_planner    import TradePlan
from backend.execution.execution_planner import ExecutionReadiness
from backend.execution.market_context   import ContextResult

logger = logging.getLogger(__name__)


@dataclass
class TradeOutputBrief:
    # Core identity
    symbol:    str
    direction: str

    # Price context
    current_price:    float
    optimal_zone_low: float
    optimal_zone_high: float
    entry_type:        str     # FVG_RETEST | OB_RETEST | MARKET_ENTRY ...

    # Execution status
    status:    str             # WAITING_FOR_RETEST | WAITING_FOR_CONFIRMATION | READY_TO_EXECUTE | INVALIDATED

    # Risk parameters
    stop_loss:    float
    tp1:          float
    tp2:          float
    tp3:          float
    expected_rr:  float
    probability:  float
    confidence:   str          # A+ | A | B | C

    # Qualitative
    reasons:             List[str]
    invalidation_levels: List[str]
    context_narrative:   str
    smart_score:         float
    scenario_label:      str   # A | B | C

    # Multi-scenario detail
    scenarios: list = field(default_factory=list)


class TradeOutputEngine:
    """
    Assembles the final institutional-grade trade brief from all Phase 4.5 engines.
    Consumed by the API layer and rendered in the UI.
    """

    STATUS_LABELS = {
        "WAITING_FOR_RETEST":      "⏳ WAITING FOR RETEST",
        "WAITING_FOR_CONFIRMATION": "🔍 WAITING FOR CONFIRMATION",
        "READY_TO_EXECUTE":        "🟢 READY TO EXECUTE",
        "INVALIDATED":             "🔴 INVALIDATED — DO NOT TRADE",
    }

    def __init__(
        self,
        plan:      TradePlan,
        readiness: ExecutionReadiness,
        context:   ContextResult,
    ):
        self.plan      = plan
        self.readiness = readiness
        self.context   = context

    def _grade_from_probability(self, prob: float) -> str:
        if prob >= 85:   return "A+"
        if prob >= 75:   return "A"
        if prob >= 60:   return "B"
        return "C"

    def build(self) -> TradeOutputBrief:
        chosen = self.plan.chosen

        # Scenario detail for UI rendering
        scenario_rows = []
        for s in self.plan.scenarios:
            scenario_rows.append({
                "label":       s.label,
                "style":       s.style,
                "entry":       s.entry,
                "rr":          s.rr,
                "probability": s.probability,
                "grade":       s.grade,
                "reasons":     s.reasons,
            })

        return TradeOutputBrief(
            symbol         = self.plan.symbol,
            direction      = self.plan.direction,
            current_price  = self.readiness.entry_zone_low,   # proxy — filled by API layer from live feed
            optimal_zone_low  = self.readiness.entry_zone_low,
            optimal_zone_high = self.readiness.entry_zone_high,
            entry_type     = chosen.style,
            status         = self.STATUS_LABELS.get(self.readiness.state, self.readiness.state),
            stop_loss      = chosen.stop_loss,
            tp1            = chosen.tp1,
            tp2            = chosen.tp2,
            tp3            = chosen.tp3,
            expected_rr    = chosen.rr,
            probability    = chosen.probability,
            confidence     = self._grade_from_probability(chosen.probability),
            reasons        = self.readiness.reasons,
            invalidation_levels = self.plan.invalidation_reasons,
            context_narrative   = self.context.narrative,
            smart_score    = self.readiness.smart_score,
            scenario_label = chosen.label,
            scenarios      = scenario_rows,
        )

    def to_api_dict(self) -> dict:
        """Serialises brief into API-ready dict for terminal_api.py."""
        brief = self.build()
        return {
            "symbol":             brief.symbol,
            "direction":          brief.direction,
            "current_price":      brief.current_price,
            "optimal_entry_zone": f"{brief.optimal_zone_low:.3f} – {brief.optimal_zone_high:.3f}",
            "entry_type":         brief.entry_type,
            "status":             brief.status,
            "stop_loss":          brief.stop_loss,
            "tp1":                brief.tp1,
            "tp2":                brief.tp2,
            "tp3":                brief.tp3,
            "expected_rr":        brief.expected_rr,
            "probability":        brief.probability,
            "confidence":         brief.confidence,
            "reasons":            brief.reasons,
            "invalidation_levels": brief.invalidation_levels,
            "context_narrative":  brief.context_narrative,
            "smart_score":        brief.smart_score,
            "chosen_scenario":    brief.scenario_label,
            "scenarios":          brief.scenarios,
            "htf_alignment":      self.context.alignment,
            "context_score":      self.context.context_score,
        }
