"""
PHASE 11.5 MODULE 8: CAPITAL GATE V2
====================================
The absolute gatekeeper. Requires 1000+ REAL live forward trades.
Enforces tests from False Edge Detector, Regime Survival, and Shadow ML Arena.
"""
from __future__ import annotations
import logging
from typing import Dict, Any

from sqlalchemy.orm import sessionmaker
from sqlalchemy.ext.asyncio import AsyncSession

from intelligence.statistical.edge_stability_engine import EdgeStabilityEngine
from intelligence.statistical.regime_survival_engine import RegimeSurvivalEngine
from intelligence.statistical.confidence_honesty_engine import ConfidenceHonestyEngine
from intelligence.ml.shadow_ml_arena import ShadowMLArena
from intelligence.statistical.false_edge_detector import FalseEdgeDetector
from intelligence.statistical.setup_survival_engine import SetupSurvivalEngine

logger = logging.getLogger(__name__)

class CapitalReadinessEngine:
    def __init__(
        self, 
        session_factory: sessionmaker[AsyncSession],
        stability: EdgeStabilityEngine,
        survival: RegimeSurvivalEngine,
        honesty: ConfidenceHonestyEngine,
        arena: ShadowMLArena,
        false_edge: FalseEdgeDetector,
        setup_surv: SetupSurvivalEngine
    ):
        self.session_factory = session_factory
        self.stability = stability
        self.survival = survival
        self.honesty = honesty
        self.arena = arena
        self.false_edge = false_edge
        self.setup_surv = setup_surv

    async def evaluate_readiness(self) -> Dict[str, Any]:
        """
        Determines BEYORA's capital readiness: NOT READY, MICRO READY, SMALL READY, SCALE READY.
        """
        try:
            stab = await self.stability.calculate_stability()
            surv = await self.survival.calculate_survival()
            hon = await self.honesty.verify_honesty()
            ar = await self.arena.evaluate_arena()
            fe = await self.false_edge.detect_false_edges()
            ss = await self.setup_surv.run_survival_test()

            sample_size = hon.get("sample_size", 0)
            if sample_size < 1000:
                return {
                    "readiness": "NOT READY",
                    "reason": f"FAILED: Requires 1000+ real trades. Only have {sample_size}."
                }
                
            reasons = []

            # Edge Stability Check
            if stab.get("stability_status") in ["EDGE_COLLAPSE", "EDGE_DECAY"]:
                reasons.append(f"FAILED: Edge is decaying over time ({stab.get('stability_status')}).")
                
            # Regime Survival Check
            survival_score = surv.get("survival_score", 0.0)
            if survival_score < 50.0:
                reasons.append(f"FAILED: Edge fails in >50% of market regimes (Score: {survival_score}%).")
                
            # Calibration Check
            ece = hon.get("expected_calibration_error", 100.0)
            if ece > 15.0:
                reasons.append(f"FAILED: Confidence is dishonest. Calibration Error: {ece}%.")
                
            # False Edge Check
            if not fe.get("is_clean", False):
                reasons.append("FAILED: Curve-fitting detected by False Edge Engine.")
                for alert in fe.get("false_edge_alerts", []):
                    reasons.append(f" - {alert}")
                    
            # Shadow ML Check
            ml_acc = ar.get("accuracy", 0.0)
            if ml_acc < 50.0:
                reasons.append(f"FAILED: Shadow ML cannot outperform random baseline (Acc: {ml_acc}%).")

            if reasons:
                logger.warning("[CapitalGate V2] SYSTEM FAILED AUDIT. NOT READY FOR CAPITAL.")
                return {
                    "readiness": "NOT READY",
                    "reasons": reasons
                }

            # If it passed all lethal checks, figure out scale
            if survival_score > 80 and ece < 5.0 and stab.get("stability_status") == "EDGE_IMPROVEMENT":
                readiness = "SCALE READY"
            elif survival_score > 60:
                readiness = "SMALL READY"
            else:
                readiness = "MICRO READY"

            logger.info(f"[CapitalGate V2] AUDIT PASSED: {readiness}")
            return {
                "readiness": readiness,
                "reasons": ["All Phase 11.5 extreme stress tests passed."]
            }

        except Exception as e:
            logger.error(f"[CapitalGate V2] Engine failure: {e}")
            return {"readiness": "NOT READY", "reasons": ["Internal error during audit."]}

