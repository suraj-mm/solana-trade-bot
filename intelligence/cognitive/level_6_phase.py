"""
=================================================
LEVEL 6: MARKET PHASE AWARENESS
=================================================

CORE QUESTION:
What cycle is the market in?

PURPOSE:
Determine market operating phase.

PROFESSIONAL TRADER PERSPECTIVE:
A Wyckoff trader knows that phase outranks structure. A bullish setup in a distribution phase is a trap.

EXPECTED EDGE:
Prevents using wrong logic in wrong phase.

CONSUMED INTELLIGENCE:
Level 5 (Location Score), Volume, OI, Funding, CVD, Liquidity, Structure, Volatility

PRODUCED INTELLIGENCE:
Market Phase (Accumulation, Manipulation, Expansion, Distribution, Re-Accumulation, Re-Distribution)

DOWNSTREAM CONSUMERS:
Level 7 (Orderflow Awareness)

DECISION IMPACT:
Overrides or contextualizes all lower levels (3, 4, 5).
"""

from typing import Dict, Any
from intelligence.market_phase import (
    AccumulationEngine, DistributionEngine, ManipulationEngine, 
    MarketPhaseEngine, CompositeOperatorEngine
)
from intelligence.market_phase.phase_context import NULL_PHASE_CONTEXT

class Level6MarketPhaseAwareness:
    def __init__(self, session_factory):
        self.session_factory = session_factory

    async def understand(self, target_time, level_5_location: Dict[str, Any]) -> Dict[str, Any]:
        """
        Executes Phase Intelligence.
        While this runs at Level 6 logically, it processes the lower-level observations 
        to dictate the true contextual phase of the market.
        """
        acc_eng = AccumulationEngine(self.session_factory)
        await acc_eng.process_latest(target_time, timeframe="15m")

        dist_eng = DistributionEngine(self.session_factory)
        await dist_eng.process_latest(target_time, timeframe="15m")

        manip_eng = ManipulationEngine(self.session_factory)
        await manip_eng.process_latest(target_time, timeframe="15m")

        phase_eng = MarketPhaseEngine(self.session_factory)
        phase_ctx = await phase_eng.process_latest(target_time, timeframe="15m")

        comp_op = CompositeOperatorEngine(self.session_factory)
        await comp_op.process_latest(
            target_time,
            timeframe="15m",
            phase_ctx=phase_ctx,
            accumulation_score=phase_ctx.accumulation_score,
            distribution_score=phase_ctx.distribution_score,
            manipulation_score=phase_ctx.manipulation_score
        )

        raise NotImplementedError("Mathematical Model Not Implemented - Mock Values Rejected (Phase 2 Mandate)")
