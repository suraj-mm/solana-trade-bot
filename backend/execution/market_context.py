"""
Market Context Engine — Phase 4.5
====================================
Evaluates multi-timeframe bias alignment.
Trade only WITH higher timeframe structure — never against it.

Output:  ALIGNED_BULLISH | ALIGNED_BEARISH | MIXED | NEUTRAL
"""
from __future__ import annotations
import logging
from dataclasses import dataclass
from typing import Dict

logger = logging.getLogger(__name__)

BIAS_BULL    = "BULLISH"
BIAS_BEAR    = "BEARISH"
BIAS_NEUTRAL = "NEUTRAL"


@dataclass
class ContextResult:
    daily_bias:   str
    h4_bias:      str
    h1_bias:      str
    m15_bias:     str
    alignment:    str          # ALIGNED_BULLISH | ALIGNED_BEARISH | MIXED | NEUTRAL
    context_score: float       # 0–100
    narrative:    str


class MarketContextEngine:
    """
    Reads bias from the existing market_state snapshot per timeframe.
    Does NOT call external APIs or modify any existing intelligence engine.
    """

    TIMEFRAME_WEIGHTS = {
        "daily": 40,
        "h4":    30,
        "h1":    20,
        "m15":   10,
    }

    def __init__(self, market_state: dict):
        self.state = market_state

    def _extract_bias(self, tf_key: str) -> str:
        """Read bias string from the state snapshot for a given timeframe key."""
        raw = self.state.get(f"{tf_key}_bias", self.state.get("trend", BIAS_NEUTRAL)).upper()
        if "BULL" in raw:
            return BIAS_BULL
        if "BEAR" in raw:
            return BIAS_BEAR
        return BIAS_NEUTRAL

    def _compute_alignment(self, biases: Dict[str, str]) -> tuple[str, float]:
        bull_score = sum(
            w for tf, w in self.TIMEFRAME_WEIGHTS.items()
            if biases.get(tf) == BIAS_BULL
        )
        bear_score = sum(
            w for tf, w in self.TIMEFRAME_WEIGHTS.items()
            if biases.get(tf) == BIAS_BEAR
        )
        total = bull_score + bear_score

        if bull_score >= 70:
            return "ALIGNED_BULLISH",  round(bull_score, 1)
        if bear_score >= 70:
            return "ALIGNED_BEARISH",  round(bear_score, 1)
        if total == 0:
            return "NEUTRAL",          0.0
        return "MIXED",                round(max(bull_score, bear_score), 1)

    def _build_narrative(self, biases: Dict[str, str], alignment: str) -> str:
        tf_labels = {"daily": "Daily", "h4": "4H", "h1": "1H", "m15": "15M"}
        lines     = [f"{tf_labels[tf]}: {b}" for tf, b in biases.items()]
        summary   = "\n".join(lines)

        if alignment == "ALIGNED_BULLISH":
            return f"{summary}\n→ Full timeframe alignment BULLISH. Excellent long opportunities."
        if alignment == "ALIGNED_BEARISH":
            return f"{summary}\n→ Full timeframe alignment BEARISH. Excellent short opportunities."
        if alignment == "MIXED":
            conflicts = [tf_labels[tf] for tf, b in biases.items() if b == BIAS_BEAR and biases.get("daily") == BIAS_BULL]
            return f"{summary}\n→ Mixed signals. Lower timeframes conflicting with higher TF bias. Exercise caution."
        return f"{summary}\n→ No clear bias. Avoid trading until structure clarifies."

    def evaluate(self) -> ContextResult:
        biases = {
            "daily": self._extract_bias("daily"),
            "h4":    self._extract_bias("h4"),
            "h1":    self._extract_bias("h1"),
            "m15":   self._extract_bias("m15"),
        }

        alignment, context_score = self._compute_alignment(biases)
        narrative                = self._build_narrative(biases, alignment)

        return ContextResult(
            daily_bias    = biases["daily"],
            h4_bias       = biases["h4"],
            h1_bias       = biases["h1"],
            m15_bias      = biases["m15"],
            alignment     = alignment,
            context_score = context_score,
            narrative     = narrative,
        )
