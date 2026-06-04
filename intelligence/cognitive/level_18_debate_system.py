"""
LEVEL 18: DEBATE SYSTEM
BEYORA PHASE X REBUILD

Implements a quantified multi-thesis debate using distinct score vectors
for the Bull, Bear, and Liquidity perspectives.

Architecture:
  - Bull Agent: scores only factors that support LONG thesis
  - Bear Agent: scores only factors that support SHORT thesis
  - Liquidity Agent: scores only factors related to stop-hunt / manipulation risk
  - Committee Decision: the winning thesis by aggregate score

No LLM calls. No randomness. Pure weighted scoring of real market metrics.
The agent that scores highest wins. If margin is < 10 points, the trade
is classified as CONTESTED and confidence is penalised.
"""
from __future__ import annotations
import logging
from typing import Dict, Any

logger = logging.getLogger(__name__)


class Level18DebateSystem:
    def __init__(self, session_factory):
        self.session_factory = session_factory

    async def debate(self, target_time, level_17_learning: Dict[str, Any]) -> Dict[str, Any]:
        """
        Constructs competing bull, bear, and liquidity theses.
        Returns committee decision and margin of victory.
        """
        try:
            direction    = level_17_learning.get("recommended_direction", "NONE")
            conf_score   = float(level_17_learning.get("confluence_score", 0))
            phase        = level_17_learning.get("dominant_phase", "UNKNOWN")
            oi_trend     = float(level_17_learning.get("oi_trend", 0))
            cvd_trend    = float(level_17_learning.get("cvd_trend", 0))
            vol_expansion = float(level_17_learning.get("volume_expansion", 1.0))
            challenge    = float(level_17_learning.get("challenge_score", 0))
            mem_winrate  = level_17_learning.get("memory_win_rate") or 0.5

            # ── Bull Agent ───────────────────────────────────────────────
            bull_score = 0.0
            if phase in ("ACCUMULATION", "RE_ACCUMULATION", "EXPANSION"):
                bull_score += 30.0
            if cvd_trend > 0:
                bull_score += 20.0
            if oi_trend > 0:
                bull_score += 15.0
            if vol_expansion > 1.2:
                bull_score += 15.0
            if conf_score > 60:
                bull_score += 20.0

            # ── Bear Agent ────────────────────────────────────────────────
            bear_score = 0.0
            if phase in ("DISTRIBUTION", "RE_DISTRIBUTION"):
                bear_score += 30.0
            if cvd_trend < 0:
                bear_score += 20.0
            if oi_trend < 0:
                bear_score += 15.0
            if vol_expansion < 1.0:
                bear_score += 15.0
            if challenge > 40:
                bear_score += 20.0

            # ── Liquidity / Manipulation Risk Agent ───────────────────────
            liq_score = 0.0
            if phase == "MANIPULATION":
                liq_score += 40.0
            if vol_expansion > 2.0:  # extreme volume = potential stop hunt
                liq_score += 20.0
            if challenge > 60:
                liq_score += 20.0
            if mem_winrate < 0.4:
                liq_score += 20.0

            # ── Committee Decision ────────────────────────────────────────
            scores = {"BULL": bull_score, "BEAR": bear_score, "LIQUIDITY_RISK": liq_score}
            winner = max(scores, key=scores.get)
            margin = scores[winner] - sorted(scores.values())[-2]

            if margin < 10.0:
                committee_decision = "CONTESTED"
                confidence_penalty = -15.0
            else:
                committee_decision = winner
                confidence_penalty = 0.0

            # Alignment check: does committee agree with primary direction?
            direction_alignment = (
                (direction == "LONG" and winner == "BULL") or
                (direction == "SHORT" and winner == "BEAR")
            )

            logger.info(
                f"[L18 Debate] Bull={bull_score:.0f} Bear={bear_score:.0f} "
                f"Liq={liq_score:.0f} Winner={winner}({margin:.0f}pt) "
                f"Aligned={direction_alignment}"
            )

            return {
                **level_17_learning,
                "debate_bull_score":        bull_score,
                "debate_bear_score":        bear_score,
                "debate_liq_score":         liq_score,
                "debate_winner":            winner,
                "debate_margin":            margin,
                "committee_decision":       committee_decision,
                "direction_alignment":      direction_alignment,
                "debate_confidence_penalty": confidence_penalty,
            }

        except Exception as e:
            logger.error(f"[L18 Debate] Error: {e}", exc_info=True)
            return {
                **level_17_learning,
                "committee_decision":  "CONTESTED",
                "direction_alignment": False,
                "debate_confidence_penalty": -20.0,
            }
