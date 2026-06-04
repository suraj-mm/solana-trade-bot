"""
LEVEL 15: SELF CRITIC
BEYORA PHASE X REBUILD

Constructs a quantified counter-thesis against the primary trade idea.
Instead of mock values, it operates on real scored inputs to produce
a measurable Challenge Score that can veto the trade.

Logic:
- Pulls the primary bull/bear thesis strength from Confluence (L10).
- Constructs the weakest structural arguments against the thesis.
- Scores each weakness as a probability multiplier.
- If aggregate Challenge Score > threshold, the trade is REJECTED.
"""
import logging
from typing import Dict, Any

from intelligence.statistical.similarity_engine import SimilarityEngine
from intelligence.statistical.expectancy_engine import ExpectancyEngine
from intelligence.statistical.phase_performance_engine import PhasePerformanceEngine

logger = logging.getLogger(__name__)

# Rejection threshold: if failure probability > 65%, veto trade.
FAILURE_PROB_THRESHOLD = 0.65

class Level15SelfCritic:
    """
    Constructs a quantified counter-thesis using historical similarity and expectancy.
    Rejects heuristic checklists in favor of empirical failure rates.
    """
    def __init__(self, session_factory):
        self.session_factory = session_factory
        self.similarity_engine = SimilarityEngine(session_factory)
        self.expectancy_engine = ExpectancyEngine(session_factory)
        self.phase_engine = PhasePerformanceEngine(session_factory)

    async def criticize(
        self, 
        target_time, 
        level_14_psychology: Dict[str, Any],
        setup_type: str = "UNKNOWN",
        feature_vector: list[float] = None
    ) -> Dict[str, Any]:
        """
        Constructs the strongest possible counter-thesis using historical data.
        """
        try:
            direction = level_14_psychology.get("recommended_direction", "NONE")
            phase = level_14_psychology.get("dominant_phase", "UNKNOWN")

            # Gather Evidence
            exp_res = await self.expectancy_engine.compute_edge(setup_type)
            phase_res = await self.phase_engine.analyze_phase(phase)
            
            sim_res = None
            if feature_vector:
                sim_res = await self.similarity_engine.find_similar(feature_vector, direction)

            # Construct Theses
            bull_thesis = f"Setup {setup_type} Expectancy: {exp_res['expectancy']}R (Win Rate: {exp_res['win_rate']}%)"
            bear_thesis = f"Max historical drawdown for {setup_type} is {exp_res['max_drawdown_rr']}R"
            phase_thesis = f"Phase {phase} has historically yielded an expectancy of {phase_res['expectancy']}R"

            failure_probability = 1.0 - (exp_res['win_rate'] / 100.0)
            
            sim_failure_rate = 0.5
            if sim_res and sim_res.matched_setups > 0:
                sim_failure_rate = 1.0 - sim_res.win_rate
                bear_thesis += f" | {sim_res.matched_setups} similar setups failed {sim_failure_rate*100:.1f}% of the time."
                
                # Blend probabilities
                failure_probability = (failure_probability * 0.4) + (sim_failure_rate * 0.6)

            counter_thesis_strength = failure_probability * 100.0
            trade_vetoed = failure_probability > FAILURE_PROB_THRESHOLD

            if trade_vetoed:
                logger.warning(
                    f"[L15 Critic] VETOED. Failure Prob={failure_probability:.2f}. "
                    f"Bear Thesis: {bear_thesis}"
                )
            else:
                logger.info(f"[L15 Critic] SURVIVED. Failure Prob={failure_probability:.2f}")

            return {
                **level_14_psychology,
                "bull_thesis": bull_thesis,
                "bear_thesis": bear_thesis,
                "phase_thesis": phase_thesis,
                "counter_thesis_strength": round(counter_thesis_strength, 2),
                "failure_probability": round(failure_probability, 3),
                "historical_failure_rate": round(1.0 - (exp_res['win_rate'] / 100.0), 3),
                "trade_vetoed": trade_vetoed,
            }

        except Exception as e:
            logger.error(f"[L15 Critic] Error: {e}", exc_info=True)
            return {**level_14_psychology, "trade_vetoed": True, "failure_probability": 1.0}
