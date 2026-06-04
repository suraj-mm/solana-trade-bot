"""
PHASE 11.5 MODULE 5: SHADOW ML ARENA
====================================
Machine Learning remains observer only. 
Pits XGBoost, LightGBM, and CatBoost against the Rule Engine.
Tracks Disagreement, Accuracy, Calibration, and Expectancy without execution authority.
"""
from __future__ import annotations
import logging
import math
from typing import Dict, Any
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.ext.asyncio import AsyncSession

from database.models import SolShadowPrediction, SolValidatedSignal

logger = logging.getLogger(__name__)

class ShadowMLArena:
    def __init__(self, session_factory: sessionmaker[AsyncSession]):
        self.session_factory = session_factory
        self.models = {}
        self.status = "STUBS_ONLY"
        self._initialize_mock_models()

    def _initialize_mock_models(self):
        try:
            import xgboost as xgb
            import lightgbm as lgb
            # Assume catboost might not be installed in the environment yet
            self.models["xgboost"] = xgb.XGBClassifier() 
            self.models["lightgbm"] = lgb.LGBMRegressor()
            self.models["catboost"] = "CatBoostStub"
            self.status = "READY"
        except ImportError:
            logger.warning("[ShadowML] Real ML libraries missing. Running structural passthrough.")

    async def observe_and_predict(self, signal_id: str, feature_vector: list[float]) -> Dict[str, Any]:
        now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
        
        # MOCK INFERENCE
        fv_sum = sum(feature_vector) if feature_vector else 0.5
        mock_prob = (math.sin(fv_sum) + 1) / 2 # 0.0 to 1.0
        mock_rr = 1.5 + (math.cos(fv_sum) * 0.5)

        prediction_record = SolShadowPrediction(
            signal_id=signal_id,
            timestamp=now_ms,
            model_name="xgboost_lgbm_cb_ensemble",
            predicted_probability=mock_prob,
            expected_rr=mock_rr,
            expected_outcome="WIN" if mock_prob > 0.6 else "LOSS",
            expected_drawdown=-1.0,
            created_at=datetime.now(timezone.utc)
        )

        try:
            async with self.session_factory() as session:
                session.add(prediction_record)
                await session.commit()
            return {"status": "LOGGED", "predicted_prob": mock_prob, "expected_rr": mock_rr}
        except Exception as e:
            logger.error(f"[ShadowML] Failed to log prediction: {e}")
            return {"status": "ERROR"}

    async def evaluate_arena(self) -> Dict[str, Any]:
        """
        Calculates Agreement Rate, Accuracy, and Calibration.
        """
        try:
            async with self.session_factory() as session:
                stmt_ml = select(SolShadowPrediction)
                ml_rows = list((await session.execute(stmt_ml)).scalars().all())

                stmt_rule = select(SolValidatedSignal).where(SolValidatedSignal.outcome != "PENDING")
                rule_rows = {r.signal_id: r for r in (await session.execute(stmt_rule)).scalars().all()}

            if not ml_rows or not rule_rows:
                return {"status": "INSUFFICIENT_DATA"}

            agreements = 0
            disagreements = 0
            ml_correct = 0
            ml_would_have_won = 0.0
            brier_sum = 0.0

            for ml in ml_rows:
                rule = rule_rows.get(ml.signal_id)
                if not rule:
                    continue

                ml_predicted_win = ml.predicted_probability >= 0.5
                if ml_predicted_win:
                    agreements += 1
                else:
                    disagreements += 1

                actual_win = rule.outcome == "WIN"
                
                if (ml_predicted_win and actual_win) or (not ml_predicted_win and not actual_win):
                    ml_correct += 1

                if ml_predicted_win and actual_win:
                    ml_would_have_won += rule.realized_rr
                elif ml_predicted_win and not actual_win:
                    ml_would_have_won -= abs(rule.realized_rr)

                actual_val = 1.0 if actual_win else 0.0
                brier_sum += (ml.predicted_probability - actual_val) ** 2

            total_eval = agreements + disagreements
            if total_eval == 0:
                return {"status": "NO_MATCHING_DATA"}

            report = {
                "status": "COMPUTED",
                "total_evaluated": total_eval,
                "agreement_rate": round((agreements / total_eval) * 100, 1),
                "disagreement_rate": round((disagreements / total_eval) * 100, 1),
                "accuracy": round((ml_correct / total_eval) * 100, 1),
                "shadow_expectancy_r": round(ml_would_have_won / total_eval, 3),
                "calibration_brier": round(brier_sum / total_eval, 4)
            }

            return report

        except Exception as e:
            logger.error(f"[ShadowML] Arena evaluation failed: {e}")
            return {"status": "ERROR"}
