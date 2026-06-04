"""
AI Ranking Layer.

Converts ensemble probabilities and expected risk-reward metrics into strict 
categorical execution ranks (A+, A, B, C, REJECT) for the final execution engine.
"""
from __future__ import annotations

import logging
import uuid
import json
from datetime import datetime
from typing import Any, Dict

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from database.models import SolSignalRanking
from intelligence.validators import validate_signal_ranking_record
from utils.retry import async_retry

logger = logging.getLogger(__name__)


class SignalRanker:
    """
    Final governance layer deciding if a signal deserves capital.
    """

    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory

    async def rank_signal(
        self,
        signal_id: str,
        timestamp_ms: int,
        ensemble_data: dict[str, Any],
        regime_fit: str,
        session_fit: str
    ) -> dict[str, Any]:
        """
        Categorizes the signal based on its probabilistic and contextual fit.
        """
        prob_win = ensemble_data["final_prob_win"]
        expected_rr = ensemble_data["final_expected_rr"]

        # Base Thresholds
        if prob_win >= 0.80 and expected_rr >= 2.5:
            final_rank = "A+"
        elif prob_win >= 0.70 and expected_rr >= 2.0:
            final_rank = "A"
        elif prob_win >= 0.60 and expected_rr >= 1.5:
            final_rank = "B"
        elif prob_win >= 0.52 and expected_rr >= 1.0:
            final_rank = "C"
        else:
            final_rank = "REJECT"

        # Demote based on poor regime or session fit
        if regime_fit == "POOR" or session_fit == "POOR":
            if final_rank in ["A+", "A"]:
                final_rank = "B"
            else:
                final_rank = "REJECT"

        reasoning = {
            "prob_win": prob_win,
            "expected_rr": expected_rr,
            "regime_fit": regime_fit,
            "session_fit": session_fit,
            "demotion_applied": (regime_fit == "POOR" or session_fit == "POOR")
        }

        ranking_id = str(uuid.uuid4())

        record_data = {
            "ranking_id": ranking_id,
            "signal_id": signal_id,
            "timestamp": timestamp_ms,
            "final_rank": final_rank,
            "reasoning": reasoning
        }

        validate_signal_ranking_record(record_data)
        await self._persist_record(record_data)
        
        logger.info(f"Signal {signal_id} Final Rank: {final_rank}")
        return record_data

    @async_retry(retries=3, delay=1.0)
    async def _persist_record(self, data: dict[str, Any]) -> None:
        async with self.session_factory() as session:
            record = SolSignalRanking(
                ranking_id=data["ranking_id"],
                signal_id=data["signal_id"],
                timestamp=data["timestamp"],
                final_rank=data["final_rank"],
                reasoning=data["reasoning"],
                created_at=datetime.utcnow()
            )
            await session.merge(record)
            await session.commit()
