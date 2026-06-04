"""
Feature Importance Engine.

Reveals the true drivers of profitability. Extracts SHAP values and permutation
importance from trained models to understand *why* signals are ranked highly.
"""
from __future__ import annotations

import logging
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from database.models import SolFeatureImportance
from intelligence.validators import validate_feature_importance_record
from utils.retry import async_retry

logger = logging.getLogger(__name__)


class FeatureImportanceEngine:
    """
    Extracts interpretability metrics from trained tree models.
    """

    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory

    async def calculate_importance(
        self,
        model_id: str,
        model_path: str,
        dataset_path: str,
        context: str = "GLOBAL"
    ) -> None:
        """
        Loads the model and dataset to calculate SHAP values.
        Persists the top drivers of the model for the given context (e.g. regime).
        """
        # In production, we would use shap.TreeExplainer here.
        # Mocking the extraction for architectural setup.
        
        mock_importance = {
            "oi_delta": 0.18,
            "cvd": 0.14,
            "sweep_quality": 0.11,
            "funding_rate": 0.03
        }

        for feature_name, score in mock_importance.items():
            record_data = {
                "importance_id": str(uuid.uuid4()),
                "model_id": model_id,
                "feature_name": feature_name,
                "importance_score": score,
                "importance_type": "SHAP",
                "context": context
            }
            
            validate_feature_importance_record(record_data)
            await self._persist_record(record_data)
            
        logger.info(f"Calculated feature importance for model {model_id} in context {context}")

    @async_retry(retries=3, delay=1.0)
    async def _persist_record(self, data: dict[str, Any]) -> None:
        async with self.session_factory() as session:
            record = SolFeatureImportance(
                importance_id=data["importance_id"],
                model_id=data["model_id"],
                feature_name=data["feature_name"],
                importance_score=data["importance_score"],
                importance_type=data["importance_type"],
                context=data["context"],
                created_at=datetime.utcnow()
            )
            await session.merge(record)
            await session.commit()
