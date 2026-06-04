"""
Market Phase Intelligence — Phase 1.1
=====================================
Tier 1 of the BEYORA Intelligence Stack.

Canonical hierarchy:
  Phase → Structure → Liquidity → Orderflow → Volume → Derivatives → SMC

No signal may be generated before market phase classification.
Every downstream engine must consume PhaseContext.
"""

from intelligence.market_phase.phase_context import (
    PhaseContext,
    PHASE_ACCUMULATION,
    PHASE_MANIPULATION,
    PHASE_EXPANSION,
    PHASE_DISTRIBUTION,
    PHASE_RE_ACCUMULATION,
    PHASE_RE_DISTRIBUTION,
    PHASE_UNKNOWN,
    BIAS_ACCUMULATING,
    BIAS_DISTRIBUTING,
    BIAS_NEUTRAL,
)
from intelligence.market_phase.market_phase_engine import MarketPhaseEngine
from intelligence.market_phase.accumulation_engine import AccumulationEngine
from intelligence.market_phase.distribution_engine import DistributionEngine
from intelligence.market_phase.manipulation_engine import ManipulationEngine
from intelligence.market_phase.composite_operator import CompositeOperatorEngine

__all__ = [
    "PhaseContext",
    "PHASE_ACCUMULATION",
    "PHASE_MANIPULATION",
    "PHASE_EXPANSION",
    "PHASE_DISTRIBUTION",
    "PHASE_RE_ACCUMULATION",
    "PHASE_RE_DISTRIBUTION",
    "PHASE_UNKNOWN",
    "BIAS_ACCUMULATING",
    "BIAS_DISTRIBUTING",
    "BIAS_NEUTRAL",
    "MarketPhaseEngine",
    "AccumulationEngine",
    "DistributionEngine",
    "ManipulationEngine",
    "CompositeOperatorEngine",
]
