"""
Ensemble Engine.

Combines multiple models (XGBoost, LightGBM, CatBoost) via weighted voting
and probability averaging to output a singular, highly robust prediction.
"""
from __future__ import annotations

import logging
import uuid
import json
from datetime import datetime
from typing import Any, List, Dict

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from database.models import SolEnsemblePrediction
from intelligence.validators import validate_ensemble_prediction_record
from utils.retry import async_retry

logger = logging.getLogger(__name__)


class EnsembleEngine:
    """
    Aggregates predictions from constituent models into a final structural probability.
    """

    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory
        # Pre-determined performance weights for Stacking
        self.model_weights = {
            "xgboost_v1": 0.50,
            "lightgbm_v1": 0.30,
            "catboost_v1": 0.20
        }

    async def aggregate_predictions(
        self,
        signal_id: str,
        timestamp_ms: int,
        predictions: List[Dict[str, Any]]
    ) -> dict[str, Any]:
        """
        Takes raw predictions from multiple models and computes the weighted ensemble prediction.
        """
        final_prob_win = 0.0
        final_expected_rr = 0.0
        
        constituent_models = []

        for pred in predictions:
            model_id = pred["model_id"]
            prob_win = pred["prob_win"]
            expected_rr = pred["expected_rr"]
            
            weight = self.model_weights.get(model_id, 0.0)
            
            final_prob_win += prob_win * weight
            final_expected_rr += expected_rr * weight
            
            constituent_models.append({
                "model_id": model_id,
                "weight": weight,
                "prob_win": prob_win,
                "expected_rr": expected_rr
            })

        ensemble_id = str(uuid.uuid4())

        record_data = {
            "ensemble_id": ensemble_id,
            "signal_id": signal_id,
            "timestamp": timestamp_ms,
            "final_prob_win": round(final_prob_win, 4),
            "final_expected_rr": round(final_expected_rr, 4),
            "constituent_models": constituent_models
        }

        validate_ensemble_prediction_record(record_data)
        await self._persist_record(record_data)
        
        logger.info(f"Signal {signal_id} Ensembled: P(Win)={final_prob_win:.2f}, E[RR]={final_expected_rr:.2f}")
        return record_data

    @async_retry(retries=3, delay=1.0)
    async def _persist_record(self, data: dict[str, Any]) -> None:
        async with self.session_factory() as session:
            record = SolEnsemblePrediction(
                ensemble_id=data["ensemble_id"],
                signal_id=data["signal_id"],
                timestamp=data["timestamp"],
                final_prob_win=data["final_prob_win"],
                final_expected_rr=data["final_expected_rr"],
                constituent_models=data["constituent_models"],
                created_at=datetime.utcnow()
            )
            await session.merge(record)
            await session.commit()
