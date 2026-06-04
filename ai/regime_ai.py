"""
Regime-Aware AI Engine.

Routes incoming signals to specialized machine learning models based on the
current macroscopic market regime (e.g., Trending, Ranging, Volatile).
"""
from __future__ import annotations

import logging
import uuid
from datetime import datetime
from typing import Any, Dict

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from database.models import SolRegimeModel
from intelligence.validators import validate_regime_model_record
from utils.retry import async_retry

logger = logging.getLogger(__name__)


class RegimeAwareAIEngine:
    """
    Manages model selection and inference based on market regimes.
    """

    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory
        # Map of regime names to active model IDs
        self.active_models: Dict[str, str] = {
            "TRENDING": "model-xgb-trending-v1",
            "RANGING": "model-lgbm-ranging-v1",
            "VOLATILE": "model-cb-volatile-v1",
            "COMPRESSION": "model-xgb-compression-v1"
        }

    async def evaluate_regime_signal(
        self,
        timestamp_ms: int,
        feature_vector: dict[str, Any],
        current_regime: str
    ) -> dict[str, Any]:
        """
        Routes the feature vector to the correct regime-specific model.
        """
        regime = current_regime.upper()
        model_version = self.active_models.get(regime, "model-xgb-global-v1")
        
        # Mock prediction logic (in reality, load model and call predict_proba)
        prediction = 0.72
        confidence = 0.85
        
        regime_model_id = str(uuid.uuid4())

        record_data = {
            "regime_model_id": regime_model_id,
            "timestamp": timestamp_ms,
            "regime": regime,
            "model_version": model_version,
            "prediction": prediction,
            "confidence": confidence
        }

        validate_regime_model_record(record_data)
        await self._persist_record(record_data)
        
        logger.debug(f"Regime {regime} routed to {model_version}. Prediction: {prediction}")
        return record_data

    @async_retry(retries=3, delay=1.0)
    async def _persist_record(self, data: dict[str, Any]) -> None:
        async with self.session_factory() as session:
            record = SolRegimeModel(
                regime_model_id=data["regime_model_id"],
                timestamp=data["timestamp"],
                regime=data["regime"],
                model_version=data["model_version"],
                prediction=data["prediction"],
                confidence=data["confidence"],
                created_at=datetime.utcnow()
            )
            await session.merge(record)
            await session.commit()
