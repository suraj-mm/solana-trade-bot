"""
PHASE 11.1 MODULE 6: CONFIDENCE HONESTY ENFORCER
================================================
Verifies confidence truthfulness.
Groups signals by 10% tiers and calculates Expected Calibration Error.
If confidence deviates significantly, it actively raises an ENFORCEMENT flag 
to auto-reduce confidence in live trading.
"""
from __future__ import annotations
import logging
from typing import Dict, Any

from sqlalchemy import select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.ext.asyncio import AsyncSession

from database.models import SolValidatedSignal

logger = logging.getLogger(__name__)

class ConfidenceHonestyEnforcer:
    def __init__(self, session_factory: sessionmaker[AsyncSession]):
        self.session_factory = session_factory
        self.ece_threshold = 15.0 # Max allowed deviation

    async def enforce_honesty(self) -> Dict[str, Any]:
        """
        Calculates ECE and Brier Score. Generates enforcement actions if dishonest.
        """
        try:
            async with self.session_factory() as session:
                stmt = select(SolValidatedSignal).where(SolValidatedSignal.outcome.in_(["WIN", "LOSS"]))
                rows = list((await session.execute(stmt)).scalars().all())

            total = len(rows)
            if total == 0:
                return {"status": "NO_DATA"}

            buckets = {
                "50-60%": {"min": 50, "max": 60, "count": 0, "wins": 0, "conf_sum": 0.0},
                "60-70%": {"min": 60, "max": 70, "count": 0, "wins": 0, "conf_sum": 0.0},
                "70-80%": {"min": 70, "max": 80, "count": 0, "wins": 0, "conf_sum": 0.0},
                "80-90%": {"min": 80, "max": 90, "count": 0, "wins": 0, "conf_sum": 0.0},
                "90-100%": {"min": 90, "max": 100, "count": 0, "wins": 0, "conf_sum": 0.0}
            }

            brier_score_sum = 0.0

            for r in rows:
                conf = r.confidence_score or 50.0
                outcome_val = 1.0 if r.outcome == "WIN" else 0.0
                
                predicted_prob = conf / 100.0
                brier_score_sum += (predicted_prob - outcome_val) ** 2

                for b_name, b_data in buckets.items():
                    if b_data["min"] <= conf < b_data["max"] or (b_data["max"] == 100 and conf == 100):
                        b_data["count"] += 1
                        b_data["conf_sum"] += conf
                        if r.outcome == "WIN":
                            b_data["wins"] += 1
                        break

            ece_sum = 0.0
            bucket_stats = {}
            enforcement_actions = []

            for b_name, b_data in buckets.items():
                if b_data["count"] > 0:
                    actual_wr = (b_data["wins"] / b_data["count"]) * 100.0
                    expected_wr = b_data["conf_sum"] / b_data["count"]
                    error = abs(actual_wr - expected_wr)
                    
                    ece_sum += error * b_data["count"]
                    
                    # Individual bucket enforcement
                    if error > self.ece_threshold and actual_wr < expected_wr:
                        penalty = round(error, 1)
                        enforcement_actions.append(f"Bucket {b_name} overconfident. Recommended penalty: -{penalty}%.")

                    bucket_stats[b_name] = {
                        "sample_size": b_data["count"],
                        "expected_win_rate": round(expected_wr, 1),
                        "actual_win_rate": round(actual_wr, 1),
                        "calibration_error": round(error, 1)
                    }

            ece = ece_sum / total
            brier_score = brier_score_sum / total
            
            if ece > self.ece_threshold:
                status = "FAILED"
                enforcement_actions.append(f"GLOBAL ENFORCEMENT: System ECE ({ece:.1f}%) exceeds {self.ece_threshold}%. Auto-reduction required.")
            else:
                status = "PASS"

            return {
                "status": status,
                "sample_size": total,
                "expected_calibration_error": round(ece, 2),
                "brier_score": round(brier_score, 4),
                "enforcement_actions": enforcement_actions,
                "tiers": bucket_stats
            }

        except Exception as e:
            logger.error(f"[ConfidenceEnforcer] Check failed: {e}")
            return {"status": "ERROR"}
