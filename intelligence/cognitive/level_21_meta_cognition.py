"""
LEVEL 21: META COGNITION
BEYORA PHASE X REBUILD

The final wrapper before a signal is dispatched. Assesses the overall
coherence and bias of the system's thought process.
If cognitive dissonance is detected (e.g., Bull agent won the debate but
OI and Volume are plunging and Market phase is Distribution), it overrides
the execution and flags NO_TRADE.
"""
from __future__ import annotations
import logging
from typing import Dict, Any

logger = logging.getLogger(__name__)

# Minimum cognitive coherence required to take a trade
COHERENCE_THRESHOLD = 50.0

class Level21MetaCognition:
    def __init__(self, session_factory):
        self.session_factory = session_factory

    async def reflect(self, target_time, level_20_futures: Dict[str, Any]) -> Dict[str, Any]:
        """
        Analyzes the output of all 20 previous levels for logical contradictions.
        Returns the final trade verdict.
        """
        try:
            direction    = level_20_futures.get("recommended_direction", "NONE")
            conf_score   = float(level_20_futures.get("confluence_score", 0))
            debate_win   = level_20_futures.get("debate_winner", "UNKNOWN")
            debate_align = level_20_futures.get("direction_alignment", True)
            fat_tail     = level_20_futures.get("fat_tail_risk", False)
            challenge    = float(level_20_futures.get("challenge_score", 0))
            sizing_scale = float(level_20_futures.get("sizing_scale", 1.0))

            cognitive_coherence = 100.0
            dissonance_flags = []

            # 1. Did the debate committee agree with the primary direction?
            if not debate_align:
                cognitive_coherence -= 30.0
                dissonance_flags.append(f"Debate winner ({debate_win}) contradicts direction ({direction})")

            # 2. Is the self-critic pointing out massive flaws?
            if challenge > 50:
                cognitive_coherence -= 25.0
                dissonance_flags.append(f"High challenge score ({challenge})")

            # 3. Are we risking into a fat tail scenario?
            if fat_tail:
                cognitive_coherence -= 15.0
                dissonance_flags.append("High tail risk detected (potential reversal > 35%)")

            # Final check
            if conf_score < 60:
                cognitive_coherence -= 10.0
                dissonance_flags.append(f"Low raw confluence ({conf_score})")

            # Veto Logic
            trade_vetoed = level_20_futures.get("trade_vetoed", False)
            final_verdict = "EXECUTE"

            if trade_vetoed:
                final_verdict = "NO_TRADE (VETOED BY CRITIC)"
                sizing_scale = 0.0
            elif cognitive_coherence < COHERENCE_THRESHOLD:
                final_verdict = "NO_TRADE (COGNITIVE DISSONANCE)"
                sizing_scale = 0.0
            elif sizing_scale == 0.0:
                final_verdict = "NO_TRADE (ZERO SCALE)"

            logger.info(
                f"[L21 Meta] Coherence={cognitive_coherence:.0f}/100 "
                f"Verdict={final_verdict} Scale={sizing_scale:.2f}x "
                f"Flags={dissonance_flags}"
            )

            return {
                **level_20_futures,
                "cognitive_coherence": cognitive_coherence,
                "dissonance_flags":    dissonance_flags,
                "final_sizing_scale":  sizing_scale,
                "final_cognitive_verdict": final_verdict,
            }

        except Exception as e:
            logger.error(f"[L21 Meta] Error: {e}", exc_info=True)
            return {
                **level_20_futures,
                "cognitive_coherence": 0.0,
                "final_sizing_scale": 0.0,
                "final_cognitive_verdict": "NO_TRADE (ERROR)",
            }
