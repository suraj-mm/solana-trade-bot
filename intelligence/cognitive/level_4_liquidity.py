"""
=================================================
LEVEL 4: LIQUIDITY AWARENESS
=================================================

CORE QUESTION:
Where is the money?

PURPOSE:
Markets seek liquidity. Understand what price is hunting.

PROFESSIONAL TRADER PERSPECTIVE:
An institutional trader doesn't just look at structure, they look at where stops rest and where liquidity pools have accumulated.

EXPECTED EDGE:
Predicts probable destination.

CONSUMED INTELLIGENCE:
Level 3 (Market Narrative), Equal Highs/Lows, Pools, Sweeps, Orderbook

PRODUCED INTELLIGENCE:
Liquidity Map (Targets, Magnets, Sweeps, Traps)

DOWNSTREAM CONSUMERS:
Level 5 (Smart Money Location)

DECISION IMPACT:
Provides directional magnetism and trap zones.
"""

from typing import Dict, Any
from intelligence import LiquidityEngine, SweepsEngine
from intelligence.sweep_intelligence import SweepIntelligenceEngine, NULL_SWEEP_SNAPSHOT

class Level4LiquidityAwareness:
    def __init__(self, session_factory):
        self.session_factory = session_factory

    async def understand(self, target_time, level_3_narrative: Dict[str, Any], phase_ctx=None, context_snap=None, narrative_ctx=None) -> Dict[str, Any]:
        """
        Executes liquidity and sweep detection.
        """
        liq_eng = LiquidityEngine(self.session_factory)
        await liq_eng.process_latest(target_time, phase_ctx=phase_ctx)

        swp_eng = SweepsEngine(self.session_factory)
        await swp_eng.process_latest(target_time, phase_ctx=phase_ctx)

        swp_intel = SweepIntelligenceEngine(self.session_factory)
        try:
            sweep_snap = await swp_intel.process_latest(
                target_time, 
                timeframe="15m", 
                phase_ctx=phase_ctx,
                context_snapshot=context_snap,
                narrative_ctx=narrative_ctx
            )
        except Exception:
            sweep_snap = NULL_SWEEP_SNAPSHOT

        raise NotImplementedError("Mathematical Model Not Implemented - Mock Values Rejected (Phase 2 Mandate)")
