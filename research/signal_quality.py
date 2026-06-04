"""
Signal Quality Ranking Engine.

Objectively ranks trade setups (A+, A, B, Low Quality) based on their statistical
historical expectancy rather than subjective opinion. 
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from database.models import SolSignalQuality
from intelligence.validators import validate_signal_quality_record
from utils.retry import async_retry

logger = logging.getLogger(__name__)


class SignalQualityEngine:
    """
    Ranks signals using real historical performance.
    """

    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory

    async def rank_signal(
        self,
        signal_id: str,
        historical_expectancy: float,
        confidence_score: float
    ) -> str:
        """
        Classifies a signal into a quality tier.
        In a full implementation, this queries recent similar signals and their expectancy.
        """
        
        tier = "LOW"
        if historical_expectancy > 0.5 and confidence_score > 80.0:
            tier = "A+"
        elif historical_expectancy > 0.2 and confidence_score > 70.0:
            tier = "A"
        elif historical_expectancy > 0.0:
            tier = "B"

        record_data = {
            "signal_id": signal_id,
            "quality_tier": tier,
            "confidence_score": confidence_score,
            "historical_expectancy": historical_expectancy
        }

        validate_signal_quality_record(record_data)
        await self._persist_record(record_data)
        
        return tier

    @async_retry(retries=3, delay=1.0)
    async def _persist_record(self, data: dict[str, Any]) -> None:
        async with self.session_factory() as session:
            record = SolSignalQuality(
                signal_id=data["signal_id"],
                quality_tier=data["quality_tier"],
                confidence_score=data["confidence_score"],
                historical_expectancy=data["historical_expectancy"],
                created_at=datetime.utcnow()
            )
            await session.merge(record)
            await session.commit()
