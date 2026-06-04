"""
=================================================
LEVEL 2: MARKET AWARENESS
=================================================

CORE QUESTION:
What is the market doing?

PURPOSE:
Transform raw facts into market state.

PROFESSIONAL TRADER PERSPECTIVE:
Before predicting direction, a trader defines the current condition. Is it trending or ranging?

EXPECTED EDGE:
Removes noise. Creates directional context.

CONSUMED INTELLIGENCE:
Level 1 (OHLCV, Volume, ATR, RVOL, VWAP, Funding, OI, Liquidations)

PRODUCED INTELLIGENCE:
Market State (Bullish, Bearish, Neutral, Trending, Ranging, Volatile, Calm)

DOWNSTREAM CONSUMERS:
Level 3 (Structure Awareness)

DECISION IMPACT:
Sets the context boundaries for structure interpretation.
"""

from typing import Dict, Any
from intelligence import RegimeEngine

class Level2MarketAwareness:
    def __init__(self, session_factory):
        self.session_factory = session_factory
        # Internally wraps RegimeEngine (and potentially TrendStateEngine)

    async def interpret(self, target_time, level_1_facts: Dict[str, Any]) -> Dict[str, Any]:
        """
        Transforms raw data into Market State.
        """
        async with self.session_factory() as session:
            regime_engine = RegimeEngine(session)
            await regime_engine.process_latest(target_time)

        raise NotImplementedError("Mathematical Model Not Implemented - Mock Values Rejected (Phase 2 Mandate)")
