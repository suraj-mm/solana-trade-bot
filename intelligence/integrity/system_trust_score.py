"""
PHASE 11.1 MODULE 8: SYSTEM TRUST SCORE
=======================================
Calculates a definitive 0-100 Trust Score for BEYORA based on subsystem integrity.
Categories: Untrusted (0-20), Dangerous (21-40), Research Only (41-60), 
Paper Trade Stable (61-80), Evidence Trusted (81-100).
"""
from __future__ import annotations
import logging
from typing import Dict, Any

logger = logging.getLogger(__name__)

class SystemTrustScore:
    def __init__(self):
        pass

    def calculate_score(
        self,
        expectancy_status: str,
        phase_status: str,
        redis_status: str,
        memory_status: str,
        data_status: str,
        confidence_status: str
    ) -> Dict[str, Any]:
        """
        Calculates the trust score.
        Expects statuses like "PASS", "WARNING", "FAIL", "VERIFIED", "ERROR", "NO_DATA"
        """
        score = 100
        penalties = []

        def apply_penalty(status: str, fail_points: int, warn_points: int, module: str) -> int:
            if status in ["FAIL", "ERROR"]:
                penalties.append(f"{module} FAILED (-{fail_points})")
                return fail_points
            elif status == "WARNING":
                penalties.append(f"{module} WARNING (-{warn_points})")
                return warn_points
            elif status in ["NO_DATA", "INSUFFICIENT_DATA"]:
                # If we have no data to verify truth, we cannot trust it fully.
                penalties.append(f"{module} UNVERIFIED (-{warn_points})")
                return warn_points
            return 0

        # Expectancy is critical (-30)
        score -= apply_penalty(expectancy_status, 30, 10, "Expectancy Truth")
        
        # Redis/Stale state is critical (-20)
        score -= apply_penalty(redis_status, 20, 10, "Redis Guardian")
        
        # Data corruption is critical (-20)
        score -= apply_penalty(data_status, 20, 10, "Data Firewall")
        
        # Memory leaks degrade over time (-10)
        score -= apply_penalty(memory_status, 10, 5, "Memory Sentinel")
        
        # Phase accuracy (-10)
        score -= apply_penalty(phase_status, 10, 5, "Phase Accuracy")
        
        # Confidence calibration (-10)
        score -= apply_penalty(confidence_status, 10, 5, "Confidence Enforcer")

        score = max(0, score)

        if score <= 20: category = "Untrusted"
        elif score <= 40: category = "Dangerous"
        elif score <= 60: category = "Research Only"
        elif score <= 80: category = "Paper Trade Stable"
        else: category = "Evidence Trusted"

        return {
            "trust_score": score,
            "category": category,
            "penalties": penalties
        }
