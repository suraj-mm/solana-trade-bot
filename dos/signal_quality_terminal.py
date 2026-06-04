"""
Signal Quality Terminal.

Displays statistically validated signal quality combining real-time AI ranking
with historical backtested reliability.
"""
from __future__ import annotations

import logging
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from database.models import SolSignalTerminal
from intelligence.validators import validate_signal_terminal_record
from utils.retry import async_retry

logger = logging.getLogger(__name__)


class SignalQualityTerminal:
    """
    Exposes validated statistical confidence for a specific signal type.
    """

    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory

    async def register_terminal_state(
        self,
        signal_id: str,
        timestamp_ms: int,
        current_rank: str,
        historical_stats: dict[str, Any]
    ) -> dict[str, Any]:
        """
        Combines rank and historical data to measure true statistical confidence.
        """
        win_rate = historical_stats.get("win_rate", 0.0)
        sample_size = historical_stats.get("sample_size", 0)
        
        # Penalize reliability if sample size is too small
        reliability_score = min(1.0, (sample_size / 100.0)) * win_rate

        terminal_id = str(uuid.uuid4())

        record_data = {
            "terminal_id": terminal_id,
            "signal_id": signal_id,
            "timestamp": timestamp_ms,
            "current_rank": current_rank,
            "historical_win_rate": win_rate,
            "sample_size": sample_size,
            "reliability_score": round(reliability_score, 4)
        }

        validate_signal_terminal_record(record_data)
        await self._persist_record(record_data)
        
        logger.debug(f"Signal {signal_id} Terminal Updated. Reliability: {reliability_score}")
        return record_data

    @async_retry(retries=3, delay=1.0)
    async def _persist_record(self, data: dict[str, Any]) -> None:
        async with self.session_factory() as session:
            record = SolSignalTerminal(
                terminal_id=data["terminal_id"],
                signal_id=data["signal_id"],
                timestamp=data["timestamp"],
                current_rank=data["current_rank"],
                historical_win_rate=data["historical_win_rate"],
                sample_size=data["sample_size"],
                reliability_score=data["reliability_score"],
                created_at=datetime.utcnow()
            )
            await session.merge(record)
            await session.commit()
