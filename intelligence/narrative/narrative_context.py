"""
NarrativeContext — Tier 2.5 frozen dataclass.
Answers the three professional trader questions:
  1. What is happening?
  2. Why is it happening?
  3. What is likely next?

BEYORA EVOLUTION: Added canonical 4-state narrative_state for Narrative-First Architecture.
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import Optional


# Narrative type constants (legacy — kept for backwards compatibility)
NT_ACCUMULATION       = "ACCUMULATION_NARRATIVE"
NT_EXPANSION_BULLISH  = "EXPANSION_BULLISH"
NT_EXPANSION_BEARISH  = "EXPANSION_BEARISH"
NT_DISTRIBUTION       = "DISTRIBUTION_NARRATIVE"
NT_MANIP_BULLISH      = "MANIPULATION_BULLISH"
NT_MANIP_BEARISH      = "MANIPULATION_BEARISH"
NT_RE_ACCUMULATION    = "RE_ACCUMULATION"
NT_RE_DISTRIBUTION    = "RE_DISTRIBUTION"
NT_CONSOLIDATION      = "CONSOLIDATION"
NT_UNKNOWN            = "UNKNOWN"

# ── BEYORA EVOLUTION: Canonical 4-State Narrative ────────────────────────────
# These are the ONLY allowed states for the Narrative-First Decision Architecture
NS_ACCUMULATING   = "ACCUMULATING"     # Institutions building positions
NS_DISTRIBUTING   = "DISTRIBUTING"     # Institutions offloading positions
NS_TRENDING_UP    = "TRENDING_UP"      # Sustained bullish expansion
NS_TRENDING_DOWN  = "TRENDING_DOWN"    # Sustained bearish expansion
NS_UNKNOWN        = "UNKNOWN"          # Insufficient data

ALL_NARRATIVE_STATES = frozenset({
    NS_ACCUMULATING, NS_DISTRIBUTING, NS_TRENDING_UP, NS_TRENDING_DOWN, NS_UNKNOWN
})

# Mapping from legacy NT_ types → canonical NS_ states
NT_TO_NS_MAP: dict[str, str] = {
    NT_ACCUMULATION:      NS_ACCUMULATING,
    NT_RE_ACCUMULATION:   NS_ACCUMULATING,
    NT_DISTRIBUTION:      NS_DISTRIBUTING,
    NT_RE_DISTRIBUTION:   NS_DISTRIBUTING,
    NT_EXPANSION_BULLISH: NS_TRENDING_UP,
    NT_MANIP_BULLISH:     NS_TRENDING_UP,
    NT_EXPANSION_BEARISH: NS_TRENDING_DOWN,
    NT_MANIP_BEARISH:     NS_TRENDING_DOWN,
    NT_CONSOLIDATION:     NS_UNKNOWN,
    NT_UNKNOWN:           NS_UNKNOWN,
}


@dataclass(frozen=True)
class NarrativeContext:
    """Immutable market narrative produced by MarketNarrativeEngine."""

    # Core Classification (legacy — preserved for backwards compatibility)
    narrative_type:       str   = NT_UNKNOWN

    # ── BEYORA EVOLUTION: Canonical 4-State Classification ───────────────────
    # These fields are used by all Narrative-First engines (Tiers 2.6–2.9)
    narrative_state:            str   = NS_UNKNOWN   # ACCUMULATING|DISTRIBUTING|TRENDING_UP|TRENDING_DOWN
    narrative_state_confidence: float = 0.0          # 0–100

    # The Three Questions
    what_is_happening:    str   = "Insufficient data for narrative."
    why_is_it_happening:  str   = "Unknown."
    what_is_likely_next:  str   = "Monitor for phase clarity."

    # Confidence
    narrative_confidence: float = 0.0
    narrative_strength:   str   = "WEAK"   # STRONG | MODERATE | WEAK

    # Recommended Action
    recommended_bias:     str   = "NEUTRAL"  # LONG | SHORT | NEUTRAL | WAIT
    recommended_action:   str   = "No action."

    # Source Components
    phase_component:      str   = "UNKNOWN"
    context_component:    str   = "UNKNOWN"
    structure_component:  str   = "UNKNOWN"
    liquidity_component:  str   = "NONE"

    # Full narrative paragraph
    full_narrative:       str   = ""

    # ── Helpers ───────────────────────────────────────────────────────────────
    def is_tradeable(self) -> bool:
        return (
            self.narrative_type != NT_UNKNOWN
            and self.narrative_type != NT_CONSOLIDATION
            and self.narrative_confidence >= 40.0
            and self.recommended_bias in ("LONG", "SHORT")
        )

    def is_directional(self) -> bool:
        """True when narrative has a clear trending direction."""
        return self.narrative_state in (NS_TRENDING_UP, NS_TRENDING_DOWN)

    def is_trending_up(self) -> bool:
        return self.narrative_state == NS_TRENDING_UP

    def is_trending_down(self) -> bool:
        return self.narrative_state == NS_TRENDING_DOWN

    def narrative_multiplier(self, direction: str) -> float:
        """Score multiplier for given trade direction based on narrative."""
        if self.recommended_bias == direction:
            if self.narrative_strength == "STRONG":   return 1.4
            if self.narrative_strength == "MODERATE": return 1.2
            return 1.0
        if self.recommended_bias not in (direction, "NEUTRAL", "WAIT"):
            return 0.5   # Narrative explicitly opposes this direction
        return 0.9       # Neutral/wait slightly reduces score

    def to_db_dict(self) -> dict:
        return {
            "narrative_type":       self.narrative_type,
            "what_is_happening":    self.what_is_happening,
            "why_is_it_happening":  self.why_is_it_happening,
            "what_is_likely_next":  self.what_is_likely_next,
            "narrative_confidence": self.narrative_confidence,
            "narrative_strength":   self.narrative_strength,
            "recommended_bias":     self.recommended_bias,
            "recommended_action":   self.recommended_action,
            "phase_component":      self.phase_component,
            "context_component":    self.context_component,
            "structure_component":  self.structure_component,
            "liquidity_component":  self.liquidity_component,
            "full_narrative":       self.full_narrative,
        }


NULL_NARRATIVE_CONTEXT = NarrativeContext()
