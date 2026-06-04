"""
ContextSnapshot — Tier 2 frozen dataclass.
Immutable source of truth for multi-timeframe bias, session, BTC, dominance.
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class ContextSnapshot:
    # ── Multi-TF Bias Cascade ─────────────────────────────────────────────────
    daily_bias:         str = "NEUTRAL"   # BULLISH | BEARISH | NEUTRAL
    h4_bias:            str = "NEUTRAL"
    h1_bias:            str = "NEUTRAL"
    m15_bias:           str = "NEUTRAL"
    m5_bias:            str = "NEUTRAL"
    htf_governing_bias: str = "NEUTRAL"   # Dominant HTF direction
    bias_alignment:     str = "MIXED"     # ALIGNED | MIXED | OPPOSED
    bias_strength:      str = "WEAK"      # STRONG | MODERATE | WEAK

    # ── Session ───────────────────────────────────────────────────────────────
    session_name:        str  = "OFF_HOURS"
    session_phase:       str  = "MID"
    session_bias:        str  = "NEUTRAL"
    manipulation_window: bool = False
    expansion_window:    bool = False
    session_pattern:     str  = "NONE"

    # ── BTC Correlation ───────────────────────────────────────────────────────
    btc_correlation:     float = 0.0
    btc_divergence:      bool  = False
    btc_divergence_type: str   = "NONE"
    btc_lead_lag:        int   = 0

    # ── Dominance ─────────────────────────────────────────────────────────────
    btc_dominance:    float = 0.0
    btc_d_trend:      str   = "FLAT"
    usdt_dominance:   float = 0.0
    usdt_d_trend:     str   = "FLAT"
    dominance_signal: str   = "NEUTRAL"

    # ── Composite Score ───────────────────────────────────────────────────────
    context_score:     float = 0.0
    context_grade:     str   = "D"
    context_alignment: str   = "CONFLICTED"
    context_narrative: str   = "No context data available."

    # ── Helpers ───────────────────────────────────────────────────────────────
    def is_bullish_context(self) -> bool:
        return self.htf_governing_bias == "BULLISH" and self.bias_alignment in ("ALIGNED", "MOSTLY_ALIGNED")

    def is_bearish_context(self) -> bool:
        return self.htf_governing_bias == "BEARISH" and self.bias_alignment in ("ALIGNED", "MOSTLY_ALIGNED")

    def context_multiplier(self, direction: str) -> float:
        """Score multiplier for a given trade direction based on context."""
        if direction == "LONG":
            if self.is_bullish_context(): return 1.3
            if self.is_bearish_context(): return 0.5
        elif direction == "SHORT":
            if self.is_bearish_context(): return 1.3
            if self.is_bullish_context(): return 0.5
        return 1.0

    def to_db_dict(self) -> dict:
        return {
            "daily_bias":          self.daily_bias,
            "h4_bias":             self.h4_bias,
            "h1_bias":             self.h1_bias,
            "m15_bias":            self.m15_bias,
            "m5_bias":             self.m5_bias,
            "htf_governing_bias":  self.htf_governing_bias,
            "bias_alignment":      self.bias_alignment,
            "bias_strength":       self.bias_strength,
            "session_name":        self.session_name,
            "session_phase":       self.session_phase,
            "manipulation_window": self.manipulation_window,
            "expansion_window":    self.expansion_window,
            "session_pattern":     self.session_pattern,
            "btc_correlation":     self.btc_correlation,
            "btc_divergence":      self.btc_divergence,
            "btc_divergence_type": self.btc_divergence_type,
            "btc_lead_lag":        self.btc_lead_lag,
            "btc_dominance":       self.btc_dominance,
            "btc_d_trend":         self.btc_d_trend,
            "usdt_dominance":      self.usdt_dominance,
            "usdt_d_trend":        self.usdt_d_trend,
            "dominance_signal":    self.dominance_signal,
            "context_score":       self.context_score,
            "context_grade":       self.context_grade,
            "context_alignment":   self.context_alignment,
            "context_narrative":   self.context_narrative,
        }


NULL_CONTEXT_SNAPSHOT = ContextSnapshot()
