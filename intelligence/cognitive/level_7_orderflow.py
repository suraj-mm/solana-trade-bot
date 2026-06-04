"""
=================================================
LEVEL 7: ORDERFLOW AWARENESS
=================================================

CORE QUESTION:
Who is winning?

PURPOSE:
Price can lie. Orderflow reveals intent.

PROFESSIONAL TRADER PERSPECTIVE:
A tape reader doesn't trust price action alone; they look at actual buying and selling volume to spot absorption and exhaustion.

EXPECTED EDGE:
Shows actual participation.

CONSUMED INTELLIGENCE:
Level 6 (Market Phase), CVD, Delta, Footprints, Absorption, Exhaustion, Icebergs

PRODUCED INTELLIGENCE:
Orderflow State (Buyer Control, Seller Control, Absorption, Exhaustion, Hidden Participation)

DOWNSTREAM CONSUMERS:
Level 8 (Context Awareness)

DECISION IMPACT:
Confirms or invalidates structural breakouts.
"""

from typing import Dict, Any
from intelligence.orderflow import OrderflowEngine, NULL_ORDERFLOW_SNAPSHOT

class Level7OrderflowAwareness:
    def __init__(self, session_factory):
        self.session_factory = session_factory

    async def understand(self, target_time, level_6_phase: Dict[str, Any], context_snap=None) -> Dict[str, Any]:
        """
        Executes Orderflow Intelligence.
        """
        phase_ctx = level_6_phase.get("phase_ctx")

        of_eng = OrderflowEngine(self.session_factory)
        try:
            of_snap = await of_eng.process_latest(
                target_time, 
                timeframe="15m", 
                phase_ctx=phase_ctx,
                context_snapshot=context_snap
            )
        except Exception:
            of_snap = NULL_ORDERFLOW_SNAPSHOT

        raise NotImplementedError("Mathematical Model Not Implemented - Mock Values Rejected (Phase 2 Mandate)")
