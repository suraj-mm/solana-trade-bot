"""
=================================================
LEVEL 3: STRUCTURE AWARENESS
=================================================

CORE QUESTION:
What story is price telling?

PURPOSE:
Price becomes narrative.

PROFESSIONAL TRADER PERSPECTIVE:
A professional chart reader looks for Break of Structure (BOS), CHOCH, and Swing points to define the structural narrative.

EXPECTED EDGE:
Transforms candles into a story.

CONSUMED INTELLIGENCE:
Level 2 (Market State), Swing Highs, Swing Lows, BOS, CHOCH, Trend State

PRODUCED INTELLIGENCE:
Market Narrative (Continuation, Reversal, Trend Shift, Weak Trend, Strong Trend)

DOWNSTREAM CONSUMERS:
Level 4 (Liquidity Awareness)

DECISION IMPACT:
Observation and Narrative creation.
"""

from typing import Dict, Any
from intelligence import SwingStructureEngine, BOSEngine, CHOCHEngine

class Level3StructureAwareness:
    def __init__(self, session_factory):
        self.session_factory = session_factory

    async def understand(self, target_time, level_2_state: Dict[str, Any], phase_ctx=None) -> Dict[str, Any]:
        """
        Executes structure detection.
        phase_ctx is provided (if available) for phase-aware structural detection.
        """
        swing_eng = SwingStructureEngine(self.session_factory)
        await swing_eng.process_latest(target_time, phase_ctx=phase_ctx)

        bos_eng = BOSEngine(self.session_factory)
        await bos_eng.process_latest(target_time, phase_ctx=phase_ctx)

        choch_eng = CHOCHEngine(self.session_factory)
        await choch_eng.process_latest(target_time, phase_ctx=phase_ctx)

        raise NotImplementedError("Mathematical Model Not Implemented - Mock Values Rejected (Phase 2 Mandate)")
