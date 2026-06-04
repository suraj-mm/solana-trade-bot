"""
Market Narrative Engine.

Translates rigid quantitative structures into institutional analyst-style narratives.
"""
from __future__ import annotations

import logging
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from database.models import SolMarketNarrative
from intelligence.validators import validate_market_narrative_record
from utils.retry import async_retry

logger = logging.getLogger(__name__)


class MarketNarrativeEngine:
    """
    Generates human-readable market context narratives.
    """

    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory

    async def generate_narrative(
        self,
        timestamp_ms: int,
        market_state: str,
        bias: str,
        context: dict[str, Any]
    ) -> dict[str, Any]:
        """
        Creates a text narrative explaining what the market is doing.
        """
        # Narrative construction based on context flags
        sentences = []
        
        if market_state == "TRENDING" and bias == "BULLISH":
            sentences.append("Market is currently expanding after a successful liquidity sweep below major support.")
        elif market_state == "RANGING":
            sentences.append("Market is compressing within a defined range, awaiting structural commitment.")
        else:
            sentences.append(f"Market is {market_state.lower()} with a {bias.lower()} lean.")

        if context.get("oi_increasing", False):
            sentences.append("Open interest is increasing, suggesting new participation.")
        else:
            sentences.append("Open interest is flat or declining, suggesting hedging or position closure.")

        if context.get("cvd_bullish", False) and bias == "BULLISH":
            sentences.append("Orderflow remains buyer-dominant, supporting continuation.")

        narrative_text = " ".join(sentences)
        narrative_id = str(uuid.uuid4())

        record_data = {
            "narrative_id": narrative_id,
            "timestamp": timestamp_ms,
            "market_state": market_state,
            "narrative_text": narrative_text,
            "bias": bias
        }

        validate_market_narrative_record(record_data)
        await self._persist_record(record_data)
        
        logger.debug(f"Generated Narrative: {narrative_text}")
        return record_data

    @async_retry(retries=3, delay=1.0)
    async def _persist_record(self, data: dict[str, Any]) -> None:
        async with self.session_factory() as session:
            record = SolMarketNarrative(
                narrative_id=data["narrative_id"],
                timestamp=data["timestamp"],
                market_state=data["market_state"],
                narrative_text=data["narrative_text"],
                bias=data["bias"],
                created_at=datetime.utcnow()
            )
            await session.merge(record)
            await session.commit()
