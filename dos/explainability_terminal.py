"""
Explainable AI Terminal.

Formats SHAP values and AI explanations into clean, presentation-ready 
terminal outputs (e.g. "Top Contributors: OI Expansion +17").
"""
from __future__ import annotations

import logging
import uuid
import json
from datetime import datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from database.models import SolAiExplanationTerminal
from intelligence.validators import validate_ai_explanation_terminal_record
from utils.retry import async_retry

logger = logging.getLogger(__name__)


class ExplainableAITerminal:
    """
    Presentation layer for AI reasoning logic.
    """

    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory

    async def format_explanation(
        self,
        signal_id: str,
        timestamp_ms: int,
        confidence_score: float,
        raw_explanations: dict[str, Any]
    ) -> dict[str, Any]:
        """
        Cleans raw SHAP logic into direct terminal outputs.
        """
        top_contributors = {}
        for feature, value in raw_explanations.items():
            if value > 0:
                # Mock transforming raw shap into human points (+17)
                points = int(value * 100)
                if "oi" in feature.lower():
                    top_contributors["OI Expansion"] = f"+{points}"
                elif "sweep" in feature.lower():
                    top_contributors["Strong Sweep"] = f"+{points}"
                elif "fvg" in feature.lower():
                    top_contributors["Bullish FVG"] = f"+{points}"
                elif "cvd" in feature.lower():
                    top_contributors["Positive CVD"] = f"+{points}"
                else:
                    top_contributors[feature.capitalize()] = f"+{points}"
                    
        explanation_terminal_id = str(uuid.uuid4())

        record_data = {
            "explanation_terminal_id": explanation_terminal_id,
            "signal_id": signal_id,
            "timestamp": timestamp_ms,
            "confidence_score": confidence_score,
            "top_contributors": top_contributors
        }

        validate_ai_explanation_terminal_record(record_data)
        await self._persist_record(record_data)
        
        logger.debug(f"Formatted AI Explanations for signal {signal_id}.")
        return record_data

    @async_retry(retries=3, delay=1.0)
    async def _persist_record(self, data: dict[str, Any]) -> None:
        async with self.session_factory() as session:
            record = SolAiExplanationTerminal(
                explanation_terminal_id=data["explanation_terminal_id"],
                signal_id=data["signal_id"],
                timestamp=data["timestamp"],
                confidence_score=data["confidence_score"],
                top_contributors=data["top_contributors"],
                created_at=datetime.utcnow()
            )
            await session.merge(record)
            await session.commit()
