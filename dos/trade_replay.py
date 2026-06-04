"""
Trade Replay System.

Reconstructs historical signals by fetching exactly what the market structure, 
liquidity profile, and AI reasoning looked like at the moment the decision was made.
"""
from __future__ import annotations

import logging
import uuid
import json
from datetime import datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from database.models import SolTradeReplay
from intelligence.validators import validate_trade_replay_record
from utils.retry import async_retry

logger = logging.getLogger(__name__)


class TradeReplaySystem:
    """
    Timeline reconstruction engine for historical deep dives.
    """

    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory

    async def generate_replay(
        self,
        signal_id: str,
        timestamp_ms: int,
        market_structure: dict[str, Any],
        ai_reasoning: dict[str, Any]
    ) -> dict[str, Any]:
        """
        Snapshots the state vectors to allow absolute exact replay of the event.
        """
        reconstruction_data = {
            "market_structure": market_structure,
            "ai_reasoning": ai_reasoning,
            "reconstruction_timestamp": datetime.utcnow().isoformat()
        }

        replay_id = str(uuid.uuid4())

        record_data = {
            "replay_id": replay_id,
            "signal_id": signal_id,
            "timestamp": timestamp_ms,
            "reconstruction_data": reconstruction_data
        }

        validate_trade_replay_record(record_data)
        await self._persist_record(record_data)
        
        logger.info(f"Replay successfully generated for Signal {signal_id}")
        return record_data

    @async_retry(retries=3, delay=1.0)
    async def _persist_record(self, data: dict[str, Any]) -> None:
        async with self.session_factory() as session:
            record = SolTradeReplay(
                replay_id=data["replay_id"],
                signal_id=data["signal_id"],
                timestamp=data["timestamp"],
                reconstruction_data=data["reconstruction_data"],
                created_at=datetime.utcnow()
            )
            await session.merge(record)
            await session.commit()
