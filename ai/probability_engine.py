"""
Probability Engine.

The live inference layer. Consumes real-time deterministic signals and their extracted
features, queries the active model, and returns rigorous probabilistic forecasts.
"""
from __future__ import annotations

import logging
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from database.models import SolSignalProbability
from intelligence.validators import validate_signal_probability_record
from utils.retry import async_retry

logger = logging.getLogger(__name__)


class ProbabilityEngine:
    """
    Translates raw model output into final probabilistic ranks for execution.
    """

    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory
        # In production, the active calibrated model would be loaded into memory here.

    async def evaluate_signal(
        self,
        signal_id: str,
        feature_vector: dict[str, Any],
        active_model_id: str
    ) -> dict[str, Any]:
        """
        Runs the feature vector through the model and applies calibration logic.
        """
        # Mock model inference
        # In reality: prob_win = active_model.predict_proba([vector])[0][1]
        
        prob_win = 0.79 # Mock prediction
        prob_loss = 1.0 - prob_win
        expected_rr = 2.8 # Mock regression output
        
        # Determine expected quality tier
        if prob_win > 0.8 and expected_rr >= 2.0:
            predicted_quality = "A+"
        elif prob_win > 0.65 and expected_rr >= 1.5:
            predicted_quality = "A"
        elif prob_win > 0.5 and expected_rr >= 1.0:
            predicted_quality = "B"
        else:
            predicted_quality = "Weak"

        prob_id = str(uuid.uuid4())

        record_data = {
            "prob_id": prob_id,
            "signal_id": signal_id,
            "model_id": active_model_id,
            "prob_win": prob_win,
            "prob_loss": prob_loss,
            "expected_rr": expected_rr,
            "predicted_quality": predicted_quality
        }

        validate_signal_probability_record(record_data)
        await self._persist_record(record_data)
        
        logger.info(f"Signal {signal_id} evaluated: {prob_win*100:.1f}% Win, Quality: {predicted_quality}")
        return record_data

    @async_retry(retries=3, delay=1.0)
    async def _persist_record(self, data: dict[str, Any]) -> None:
        async with self.session_factory() as session:
            record = SolSignalProbability(
                prob_id=data["prob_id"],
                signal_id=data["signal_id"],
                model_id=data["model_id"],
                prob_win=data["prob_win"],
                prob_loss=data["prob_loss"],
                expected_rr=data["expected_rr"],
                predicted_quality=data["predicted_quality"],
                created_at=datetime.utcnow()
            )
            await session.merge(record)
            await session.commit()
