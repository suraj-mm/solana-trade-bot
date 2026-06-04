"""
PhaseContext — Shared Dataclass for Market Phase Intelligence
=============================================================
The canonical output of MarketPhaseEngine.
Injected into every downstream engine (Tiers 2–7) as a governing context.

Design rules:
- Immutable after construction (use frozen=True)
- Every downstream engine must gracefully handle phase == PHASE_UNKNOWN
  by using neutral pass-through multipliers (1.0)
- Higher timeframe (HTF) governs: if Daily=ACCUMULATION and 15m=DISTRIBUTION,
  the 15m sub_phase is stored as "RE_DISTRIBUTION" modifier, not overriding
  the governing HTF phase
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

# ── Phase Constants ──────────────────────────────────────────────────────────

PHASE_ACCUMULATION    = "ACCUMULATION"
PHASE_MANIPULATION    = "MANIPULATION"
PHASE_EXPANSION       = "EXPANSION"
PHASE_DISTRIBUTION    = "DISTRIBUTION"
PHASE_RE_ACCUMULATION = "RE_ACCUMULATION"
PHASE_RE_DISTRIBUTION = "RE_DISTRIBUTION"
PHASE_UNKNOWN         = "UNKNOWN"

ALL_PHASES = frozenset({
    PHASE_ACCUMULATION,
    PHASE_MANIPULATION,
    PHASE_EXPANSION,
    PHASE_DISTRIBUTION,
    PHASE_RE_ACCUMULATION,
    PHASE_RE_DISTRIBUTION,
    PHASE_UNKNOWN,
})

# ── Operator Bias Constants ──────────────────────────────────────────────────

BIAS_ACCUMULATING = "ACCUMULATING"
BIAS_DISTRIBUTING = "DISTRIBUTING"
BIAS_NEUTRAL      = "NEUTRAL"

# ── Phase Strength Constants ─────────────────────────────────────────────────

STRENGTH_WEAK     = "WEAK"
STRENGTH_MODERATE = "MODERATE"
STRENGTH_STRONG   = "STRONG"
STRENGTH_EXTREME  = "EXTREME"

# ── Sub-Phase Constants (Wyckoff Events) ─────────────────────────────────────

SUB_SPRING             = "SPRING"
SUB_TEST               = "TEST"
SUB_SIGN_OF_STRENGTH   = "SIGN_OF_STRENGTH"
SUB_LPS                = "LAST_POINT_OF_SUPPORT"
SUB_UPTHRUST           = "UPTHRUST"
SUB_SIGN_OF_WEAKNESS   = "SIGN_OF_WEAKNESS"
SUB_LPSY               = "LAST_POINT_OF_SUPPLY"
SUB_NONE               = "NONE"

# ── Score Multipliers per Phase × Trade Direction ────────────────────────────
# Used by SignalScoringEngine. Captures the phase-direction compatibility.
# 1.0 = neutral, >1 = favorable, <1 = unfavorable/penalized

PHASE_SCORE_MULTIPLIERS: dict[str, dict[str, float]] = {
    PHASE_ACCUMULATION: {
        "LONG":  1.2,   # Good: accumulation precedes expansion up
        "SHORT": 0.3,   # Bad:  shorting into institutional buying
    },
    PHASE_MANIPULATION: {
        "LONG":  1.8,   # Best: bullish manipulation → reversal long is THE setup
        "SHORT": 1.8,   # Best: bearish manipulation → reversal short is THE setup
        # Note: direction is determined by manipulation_type (BULLISH/BEARISH)
    },
    PHASE_EXPANSION: {
        "LONG":  1.4,   # Good: trend continuation long
        "SHORT": 0.5,   # Risky: fighting the expansion
    },
    PHASE_DISTRIBUTION: {
        "LONG":  0.2,   # Very bad: buying into distribution (buyer trap)
        "SHORT": 1.3,   # Good: distribution precedes markdown
    },
    PHASE_RE_ACCUMULATION: {
        "LONG":  1.5,   # Good: pullback entry in uptrend
        "SHORT": 0.4,   # Bad:  shorting a healthy pullback
    },
    PHASE_RE_DISTRIBUTION: {
        "LONG":  0.4,   # Bad:  buying a dead cat bounce
        "SHORT": 1.5,   # Good: rally entry in downtrend
    },
    PHASE_UNKNOWN: {
        "LONG":  1.0,   # Neutral: no phase data available
        "SHORT": 1.0,
    },
}


@dataclass(frozen=True)
class PhaseContext:
    """
    Immutable market phase context snapshot.

    Created by MarketPhaseEngine once per 15m bar.
    Passed downstream to every intelligence engine as read-only context.
    Downstream engines MUST NOT mutate this object.

    Attributes:
        phase:                  Governing market phase label
        phase_confidence:       0–100, classification confidence
        phase_strength:         WEAK | MODERATE | STRONG | EXTREME
        phase_duration_bars:    How many 15m bars in current phase
        sub_phase:              Wyckoff sub-event (SPRING, UPTHRUST, etc.)
        operator_bias:          ACCUMULATING | DISTRIBUTING | NEUTRAL
        manipulation_detected:  Whether manipulation is currently active
        manipulation_type:      BULLISH | BEARISH | None
        expansion_probability:  0–1, probability of imminent expansion
        range_high:             Upper bound of current phase range
        range_low:              Lower bound of current phase range
        poc:                    Point of Control (AMT)
        vah:                    Value Area High (AMT)
        val:                    Value Area Low (AMT)
        price_in_value_area:    Whether current price is inside VAH/VAL
        accumulation_score:     0–100 from AccumulationEngine
        distribution_score:     0–100 from DistributionEngine
        manipulation_score:     0–100 from ManipulationEngine
        narrative:              Human-readable phase description
        timeframe:              Timeframe this context was built from
        timestamp_ms:           Unix ms of the bar that generated this context
    """

    phase:                 str
    phase_confidence:      float
    phase_strength:        str
    phase_duration_bars:   int
    sub_phase:             Optional[str]
    operator_bias:         str
    manipulation_detected: bool
    manipulation_type:     Optional[str]
    expansion_probability: float
    range_high:            Optional[float]
    range_low:             Optional[float]
    poc:                   Optional[float]
    vah:                   Optional[float]
    val:                   Optional[float]
    price_in_value_area:   bool
    accumulation_score:    float
    distribution_score:    float
    manipulation_score:    float
    narrative:             str
    timeframe:             str
    timestamp_ms:          int

    # ── Convenience properties ───────────────────────────────────────────────

    @property
    def is_known(self) -> bool:
        """True when phase is classified (not UNKNOWN)."""
        return self.phase != PHASE_UNKNOWN

    @property
    def is_bullish_phase(self) -> bool:
        """True when phase favors long setups."""
        return self.phase in (PHASE_ACCUMULATION, PHASE_RE_ACCUMULATION, PHASE_EXPANSION)

    @property
    def is_bearish_phase(self) -> bool:
        """True when phase favors short setups."""
        return self.phase in (PHASE_DISTRIBUTION, PHASE_RE_DISTRIBUTION)

    @property
    def is_manipulation(self) -> bool:
        return self.phase == PHASE_MANIPULATION or self.manipulation_detected

    @property
    def is_expansion(self) -> bool:
        return self.phase == PHASE_EXPANSION

    def score_multiplier(self, direction: str) -> float:
        """
        Return the phase-aware score multiplier for a given trade direction.

        For MANIPULATION phases, the multiplier applies only when
        the trade direction matches the reversal direction.

        Args:
            direction: "LONG" or "SHORT"

        Returns:
            Multiplier float. 1.0 = neutral. >1 = favorable. <1 = penalized.
        """
        multipliers = PHASE_SCORE_MULTIPLIERS.get(self.phase, {})
        base = multipliers.get(direction, 1.0)

        # During MANIPULATION: only favorable if direction matches reversal
        if self.phase == PHASE_MANIPULATION and self.manipulation_type:
            if self.manipulation_type == "BULLISH" and direction == "LONG":
                return 2.0   # Hunt lows complete → LONG is THE setup
            elif self.manipulation_type == "BEARISH" and direction == "SHORT":
                return 2.0   # Hunt highs complete → SHORT is THE setup
            else:
                return 0.4   # Trading opposite to the manipulation reversal

        return base

    def to_dict(self) -> dict:
        """Serialise for API/DB write."""
        return {
            "phase":                  self.phase,
            "phase_confidence":       self.phase_confidence,
            "phase_strength":         self.phase_strength,
            "phase_duration_bars":    self.phase_duration_bars,
            "sub_phase":              self.sub_phase,
            "operator_bias":          self.operator_bias,
            "manipulation_detected":  self.manipulation_detected,
            "manipulation_type":      self.manipulation_type,
            "expansion_probability":  self.expansion_probability,
            "range_high":             self.range_high,
            "range_low":              self.range_low,
            "poc":                    self.poc,
            "vah":                    self.vah,
            "val":                    self.val,
            "price_in_value_area":    self.price_in_value_area,
            "accumulation_score":     self.accumulation_score,
            "distribution_score":     self.distribution_score,
            "manipulation_score":     self.manipulation_score,
            "narrative":              self.narrative,
            "timeframe":              self.timeframe,
            "timestamp_ms":           self.timestamp_ms,
        }


# ── Null / Unknown PhaseContext ───────────────────────────────────────────────
# Used during cold start, before enough historical bars are available.
# All downstream multipliers receive 1.0 (neutral pass-through).

NULL_PHASE_CONTEXT = PhaseContext(
    phase                 = PHASE_UNKNOWN,
    phase_confidence      = 0.0,
    phase_strength        = STRENGTH_WEAK,
    phase_duration_bars   = 0,
    sub_phase             = None,
    operator_bias         = BIAS_NEUTRAL,
    manipulation_detected = False,
    manipulation_type     = None,
    expansion_probability = 0.0,
    range_high            = None,
    range_low             = None,
    poc                   = None,
    vah                   = None,
    val                   = None,
    price_in_value_area   = False,
    accumulation_score    = 0.0,
    distribution_score    = 0.0,
    manipulation_score    = 0.0,
    narrative             = "Insufficient data for phase classification.",
    timeframe             = "15m",
    timestamp_ms          = 0,
)
