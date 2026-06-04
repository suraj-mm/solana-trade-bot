"""
PHASE 11 MODULE: EDGE SCORE ENGINE
==================================
Synthesizes all validation metrics into a single Edge Score (0-100).
Inputs: Leaderboard (Expectancy, PF), Truth Engine (ECE), Discovery Lab (Durability).
"""
from __future__ import annotations
import logging
from typing import Dict, Any

from sqlalchemy.orm import sessionmaker
from sqlalchemy.ext.asyncio import AsyncSession

from intelligence.statistical.setup_leaderboard_engine import SetupLeaderboardEngine
from intelligence.statistical.confidence_truth_engine import ConfidenceTruthEngine
from intelligence.statistical.edge_discovery_lab import EdgeDiscoveryLab
from intelligence.statistical.live_signal_observatory import LiveSignalObservatory

logger = logging.getLogger(__name__)

class EdgeScoreEngine:
    def __init__(
        self, 
        session_factory: sessionmaker[AsyncSession],
        lead_engine: SetupLeaderboardEngine,
        truth_engine: ConfidenceTruthEngine,
        disc_engine: EdgeDiscoveryLab
    ):
        self.session_factory = session_factory
        self.lead_engine = lead_engine
        self.truth_engine = truth_engine
        self.disc_engine = disc_engine

    async def calculate_edge_score(self) -> Dict[str, Any]:
        """
        Calculates the definitive 0-100 Edge Score for BEYORA.
        """
        try:
            lead_res = await self.lead_engine.generate_leaderboard()
            truth_res = await self.truth_engine.generate_truth_report()
            disc_res = await self.disc_engine.run_discovery()

            # 1. Base check: Minimum sample size
            # We must pull raw count from the DB for the 1000 limit, or sum leaderboard
            sample_size = truth_res.get("sample_size", 0)
            if sample_size < 1000:
                logger.warning(f"[EdgeScore] Insufficient validated trades ({sample_size}/1000).")
                return {
                    "edge_score": 0.0,
                    "status": "INSUFFICIENT_DATA",
                    "reason": f"Only {sample_size}/1000 required trades."
                }

            # If leaderboard failed due to insufficient setups, fail out.
            if lead_res.get("status") != "COMPUTED":
                return {"edge_score": 0.0, "status": "NO_PROFITABLE_SETUPS"}

            top_setup = lead_res.get("top_setups", [])[0] if lead_res.get("top_setups") else None
            if not top_setup:
                return {"edge_score": 0.0, "status": "NO_PROFITABLE_SETUPS"}

            # 2. Expectancy Component (0-35 points)
            # Use top setup's expectancy
            expectancy = top_setup.get("expectancy_r", 0.0)
            exp_score = max(0, min(35, (expectancy / 0.5) * 35))

            # 3. Consistency/Profit Factor Component (0-25 points)
            pf = top_setup.get("profit_factor", 0.0)
            pf_score = 25 if pf >= 999 else max(0, min(25, (pf / 2.0) * 25))

            # 4. Calibration Component (0-20 points)
            ece = truth_res.get("expected_calibration_error", 100.0)
            if ece < 5.0:
                cal_score = 20
            elif ece < 15.0:
                cal_score = 10
            else:
                cal_score = 0

            # 5. Durability Component (0-20 points)
            # High durability if multiple clusters are profitable
            clusters = disc_res.get("top_clusters", [])
            profitable_clusters = sum(1 for c in clusters if c.get("expectancy_r", 0) > 0)
            dur_score = min(20, (profitable_clusters / 5) * 20)

            total_score = round(exp_score + pf_score + cal_score + dur_score, 2)

            if total_score < 21: category = "NO EDGE"
            elif total_score < 41: category = "WEAK EDGE"
            elif total_score < 61: category = "POTENTIAL EDGE"
            elif total_score < 81: category = "VALIDATED EDGE"
            else: category = "EXCEPTIONAL EDGE"

            logger.info(f"[EdgeScore] Calculated: {total_score}/100 ({category})")

            return {
                "status": "COMPUTED",
                "edge_score": total_score,
                "category": category,
                "components": {
                    "expectancy_pts": round(exp_score, 2),
                    "consistency_pts": round(pf_score, 2),
                    "calibration_pts": round(cal_score, 2),
                    "durability_pts": round(dur_score, 2)
                }
            }

        except Exception as e:
            logger.error(f"[EdgeScore] Error: {e}")
            return {"status": "ERROR", "edge_score": 0.0}
