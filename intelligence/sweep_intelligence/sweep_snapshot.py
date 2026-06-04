"""
Sweep Intelligence Snapshot — Phase Frozen Dataclass
=====================================================
Single immutable snapshot describing the full interpretation
of a liquidity sweep event.

CRITICAL: Once created this object is FROZEN.
No engine may mutate sweep intelligence after classification.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


# ── Classification Constants ──────────────────────────────────────────────────
# Sweep Classes
SWEEP_CLASS_WEAK        = "WEAK"
SWEEP_CLASS_MODERATE    = "MODERATE"
SWEEP_CLASS_STRONG      = "STRONG"
SWEEP_CLASS_ELITE       = "ELITE"
SWEEP_CLASS_ENGINEERED  = "ENGINEERED"  # Institutional footprint confirmed

# Sweep Intent
INTENT_LIQUIDITY_COLLECTION  = "LIQUIDITY_COLLECTION"
INTENT_STOP_HUNT             = "STOP_HUNT"
INTENT_POSITION_BUILD        = "POSITION_BUILD"
INTENT_SHORT_SQUEEZE         = "SHORT_SQUEEZE"
INTENT_LONG_SQUEEZE          = "LONG_SQUEEZE"
INTENT_BREAKOUT_FUEL         = "BREAKOUT_FUEL"
INTENT_MANIPULATION          = "MANIPULATION"
INTENT_UNKNOWN               = "UNKNOWN"

# Acceptance State
ACCEPTANCE_ACCEPTED  = "ACCEPTED"
ACCEPTANCE_REJECTED  = "REJECTED"
ACCEPTANCE_PARTIAL   = "PARTIAL"
ACCEPTANCE_UNKNOWN   = "UNKNOWN"

# Trap Types
TRAP_LONGS       = "TRAPPED_LONGS"
TRAP_SHORTS      = "TRAPPED_SHORTS"
TRAP_LATE_BUYERS = "LATE_BUYERS"
TRAP_LATE_SELLS  = "LATE_SELLERS"
TRAP_NONE        = "NONE"

# Decision Impact
IMPACT_STRONG_LONG  = "STRONG_LONG"
IMPACT_STRONG_SHORT = "STRONG_SHORT"
IMPACT_WAIT_RETEST  = "WAIT_RETEST"
IMPACT_NO_TRADE     = "NO_TRADE"
IMPACT_INVALIDATED  = "INVALIDATED"
IMPACT_NEUTRAL      = "NEUTRAL"


@dataclass(frozen=True)
class SweepIntelligenceSnapshot:
    """
    Full interpretation of a single liquidity sweep event.

    All fields are read-only after creation.
    This snapshot flows into Confluence (Tier 10) and AI Ranker (Tier 12).
    """
    # ── Identity ──────────────────────────────────────────────────────────────
    timestamp:   int   = 0
    timeframe:   str   = "15m"
    sweep_type:  str   = "NONE"        # raw: BULLISH_SWEEP | BEARISH_SWEEP

    # ── Classification ────────────────────────────────────────────────────────
    sweep_class: str   = SWEEP_CLASS_WEAK
    sweep_intent: str  = INTENT_UNKNOWN
    intent_confidence: float = 0.0     # 0-100

    # ── Acceptance ───────────────────────────────────────────────────────────
    acceptance_state: str  = ACCEPTANCE_UNKNOWN
    acceptance_score: float = 0.0      # 0-100
    bars_post_sweep:  int   = 0

    # ── Quality ──────────────────────────────────────────────────────────────
    sweep_quality_score: float = 0.0   # 0-100
    phase_alignment:     float = 0.0   # component: 0-20
    volume_component:    float = 0.0   # component: 0-15
    oi_component:        float = 0.0   # component: 0-15
    cvd_component:       float = 0.0   # component: 0-15
    orderflow_component: float = 0.0   # component: 0-10
    session_component:   float = 0.0   # component: 0-10
    funding_component:   float = 0.0   # component: 0-10
    context_component:   float = 0.0   # component: 0-5

    # ── Psychology ───────────────────────────────────────────────────────────
    trap_type:              str   = TRAP_NONE
    trap_severity:          str   = "NONE"     # SEVERE|MODERATE|MILD|NONE
    psychological_pressure: float = 0.0        # 0-100
    trapped_side_estimate:  str   = "NONE"     # which side is now underwater
    fomo_detected:          bool  = False

    # ── Counter-Thesis (Self-Critic) ─────────────────────────────────────────
    counter_thesis:          str   = ""        # why this sweep might fail
    failure_probability:     float = 0.5       # 0-1
    confidence_reduction:    float = 0.0       # how much this reduces confluence
    invalidation_conditions: str   = ""        # what would invalidate this sweep trade

    # ── Historical Memory ────────────────────────────────────────────────────
    historical_win_rate:         float = 0.0
    historical_avg_rr:           float = 0.0
    continuation_probability:    float = 0.0
    historical_matches:          int   = 0

    # ── Decision ─────────────────────────────────────────────────────────────
    decision_impact:   str   = IMPACT_NEUTRAL
    sweep_confidence:  float = 0.0    # overall 0-100
    narrative_summary: str   = ""     # one-sentence plain English

    def is_actionable(self) -> bool:
        """Return True if sweep intelligence warrants attention."""
        return (
            self.sweep_quality_score >= 55
            and self.acceptance_state in (ACCEPTANCE_ACCEPTED, ACCEPTANCE_PARTIAL)
            and self.failure_probability <= 0.65
            and self.sweep_class not in (SWEEP_CLASS_WEAK,)
        )

    def confluence_contribution(self) -> float:
        """Contribution to master confluence score (0-10 points max)."""
        if self.sweep_quality_score == 0:
            return 0.0
        base = (self.sweep_quality_score / 100) * 8.0
        # Acceptance bonus
        if self.acceptance_state == ACCEPTANCE_ACCEPTED:
            base += 2.0
        elif self.acceptance_state == ACCEPTANCE_PARTIAL:
            base += 0.5
        # Counter-thesis penalty
        base -= self.confidence_reduction
        return max(0.0, min(10.0, base))

    def to_dict(self) -> dict:
        return {
            "timestamp":               self.timestamp,
            "timeframe":               self.timeframe,
            "sweep_type":              self.sweep_type,
            "sweep_class":             self.sweep_class,
            "sweep_intent":            self.sweep_intent,
            "intent_confidence":       self.intent_confidence,
            "acceptance_state":        self.acceptance_state,
            "acceptance_score":        self.acceptance_score,
            "sweep_quality_score":     self.sweep_quality_score,
            "trap_type":               self.trap_type,
            "trap_severity":           self.trap_severity,
            "psychological_pressure":  self.psychological_pressure,
            "counter_thesis":          self.counter_thesis,
            "failure_probability":     self.failure_probability,
            "historical_win_rate":     self.historical_win_rate,
            "historical_avg_rr":       self.historical_avg_rr,
            "decision_impact":         self.decision_impact,
            "sweep_confidence":        self.sweep_confidence,
            "narrative_summary":       self.narrative_summary,
        }


# Null sentinel — used when no sweep is active this bar
NULL_SWEEP_SNAPSHOT = SweepIntelligenceSnapshot(
    timestamp=0,
    timeframe="15m",
    sweep_type="NONE",
    sweep_class=SWEEP_CLASS_WEAK,
    sweep_intent=INTENT_UNKNOWN,
    acceptance_state=ACCEPTANCE_UNKNOWN,
    decision_impact=IMPACT_NEUTRAL,
    narrative_summary="No active sweep event.",
)
