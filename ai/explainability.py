"""
Explainability Engine.

Extracts local SHAP values for individual signal predictions and converts them
into human-readable institutional reasoning strings.
"""
from __future__ import annotations

import logging
import uuid
from datetime import datetime
from typing import Any, Dict

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from database.models import SolModelExplanation
from intelligence.validators import validate_model_explanation_record
from utils.retry import async_retry

logger = logging.getLogger(__name__)


class ExplainabilityEngine:
    """
    Creates human-readable explanations for AI decisions.
    """

    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory

    async def generate_explanation(
        self,
        signal_id: str,
        model_id: str,
        feature_vector: dict[str, Any]
    ) -> dict[str, Any]:
        """
        Calculates local SHAP values and constructs explanation text.
        """
        # Mock SHAP localized calculation
        # In reality, shap.TreeExplainer(model).shap_values(vector)
        
        top_features = {
            "oi_expansion": 0.15,
            "rvol": 0.08,
            "bullish_sweep": 0.05,
            "cvd_positive": 0.04
        }
        
        explanation_lines = []
        for feature, shap_val in top_features.items():
            if "oi" in feature:
                explanation_lines.append("Strong OI Expansion")
            elif "rvol" in feature:
                explanation_lines.append("High RVOL")
            elif "sweep" in feature:
                explanation_lines.append("Bullish Sweep")
            elif "cvd" in feature:
                explanation_lines.append("Positive CVD")
            else:
                explanation_lines.append(f"Favorable {feature}")

        explanation_text = " - " + "\n - ".join(explanation_lines)

        explanation_id = str(uuid.uuid4())

        record_data = {
            "explanation_id": explanation_id,
            "signal_id": signal_id,
            "model_id": model_id,
            "explanation_text": explanation_text,
            "top_features": top_features
        }

        validate_model_explanation_record(record_data)
        await self._persist_record(record_data)
        
        logger.debug(f"Signal {signal_id} explanation generated.")
        return record_data

    @async_retry(retries=3, delay=1.0)
    async def _persist_record(self, data: dict[str, Any]) -> None:
        async with self.session_factory() as session:
            record = SolModelExplanation(
                explanation_id=data["explanation_id"],
                signal_id=data["signal_id"],
                model_id=data["model_id"],
                explanation_text=data["explanation_text"],
                top_features=data["top_features"],
                created_at=datetime.utcnow()
            )
            await session.merge(record)
            await session.commit()
