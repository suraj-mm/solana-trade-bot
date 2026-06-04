"""
=================================================
LEVEL 8: CONTEXT AWARENESS
=================================================

CORE QUESTION:
What is happening outside this chart?

PURPOSE:
Markets do not exist in isolation.

PROFESSIONAL TRADER PERSPECTIVE:
A trader with situational awareness checks the macro risk environment, sessions, and BTC dominance before executing a local setup.

EXPECTED EDGE:
Prevents tunnel vision.

CONSUMED INTELLIGENCE:
Level 7 (Orderflow), BTC, ETH, BTC Dominance, USDT Dominance, Sessions, Macro Events, Volatility Regimes

PRODUCED INTELLIGENCE:
Global Context (Correlation, Macro Risk, Session Bias, Context Score)

DOWNSTREAM CONSUMERS:
Level 9 (Trade Planning)

DECISION IMPACT:
Provides the final filtering parameter before a trade plan is created.
"""

from typing import Dict, Any
from intelligence.context import ContextAggregatorEngine, NULL_CONTEXT_SNAPSHOT
from intelligence.narrative import MarketNarrativeEngine, NULL_NARRATIVE_CONTEXT

class Level8ContextAwareness:
    def __init__(self, session_factory):
        self.session_factory = session_factory

    async def understand(self, target_time, level_7_orderflow: Dict[str, Any], phase_ctx=None) -> Dict[str, Any]:
        """
        Executes Context and Narrative Intelligence.
        """
        ctx_eng = ContextAggregatorEngine(self.session_factory)
        ctx_snap = await ctx_eng.process_latest(target_time, timeframe="15m")

        nar_eng = MarketNarrativeEngine(self.session_factory)
        nar_ctx = await nar_eng.process_latest(
            target_time, 
            timeframe="15m", 
            phase_ctx=phase_ctx, 
            context_snapshot=ctx_snap
        )

        raise NotImplementedError("Mathematical Model Not Implemented - Mock Values Rejected (Phase 2 Mandate)")
