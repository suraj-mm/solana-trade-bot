"""
Session-Aware AI Engine.

Learns and applies session-specific market behaviors, routing inference
to models trained specifically on liquidity dynamics of Asia, London, or NY sessions.
"""
from __future__ import annotations

import logging
import uuid
from datetime import datetime
from typing import Any, Dict

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from database.models import SolSessionModel
from intelligence.validators import validate_session_model_record
from utils.retry import async_retry

logger = logging.getLogger(__name__)


class SessionAwareAIEngine:
    """
    Manages model selection and inference based on active geographical sessions.
    """

    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory
        # Map of session names to active model IDs
        self.active_models: Dict[str, str] = {
            "ASIA": "model-lgbm-asia-v2",
            "LONDON": "model-xgb-london-v1",
            "NEW_YORK": "model-cb-ny-v1",
            "OVERLAP": "model-xgb-overlap-v1"
        }

    async def evaluate_session_signal(
        self,
        timestamp_ms: int,
        feature_vector: dict[str, Any],
        current_session: str
    ) -> dict[str, Any]:
        """
        Routes the feature vector to the correct session-specific model.
        """
        session_name = current_session.upper()
        model_version = self.active_models.get(session_name, "model-xgb-global-v1")
        
        # Mock prediction logic
        prediction = 0.65
        confidence = 0.70
        
        session_model_id = str(uuid.uuid4())

        record_data = {
            "session_model_id": session_model_id,
            "timestamp": timestamp_ms,
            "session_name": session_name,
            "model_version": model_version,
            "prediction": prediction,
            "confidence": confidence
        }

        validate_session_model_record(record_data)
        await self._persist_record(record_data)
        
        logger.debug(f"Session {session_name} routed to {model_version}. Prediction: {prediction}")
        return record_data

    @async_retry(retries=3, delay=1.0)
    async def _persist_record(self, data: dict[str, Any]) -> None:
        async with self.session_factory() as session:
            record = SolSessionModel(
                session_model_id=data["session_model_id"],
                timestamp=data["timestamp"],
                session_name=data["session_name"],
                model_version=data["model_version"],
                prediction=data["prediction"],
                confidence=data["confidence"],
                created_at=datetime.utcnow()
            )
            await session.merge(record)
            await session.commit()
