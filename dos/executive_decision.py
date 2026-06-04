"""
Executive Decision Layer.

The apex of the Decision Operating System. Fuses AI rankings, risk context, and 
market structure into ONE final institutional verdict.
"""
from __future__ import annotations

import logging
import uuid
from datetime import datetime
from typing import Any, Dict

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from database.models import SolExecutiveDecision
from intelligence.validators import validate_executive_decision_record
from utils.retry import async_retry

logger = logging.getLogger(__name__)


class ExecutiveDecisionLayer:
    """
    Synthesizes massive intelligence sets into a single verdict.
    """

    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory

    async def generate_verdict(
        self,
        signal_id: str,
        timestamp_ms: int,
        ai_rank: str,
        probability: float,
        expected_rr: float,
        risk_state: str,
        bias: str
    ) -> dict[str, Any]:
        """
        Calculates the final operational verdict and absolute invalidations.
        """
        verdict = "NEUTRAL"
        
        if risk_state == "CRITICAL":
            verdict = "AVOID_TRADING"
        elif ai_rank == "A+" and expected_rr >= 2.5:
            verdict = "HIGH_CONVICTION_LONG" if bias == "BULLISH" else "HIGH_CONVICTION_SHORT"
        elif ai_rank in ["A", "B"] and expected_rr >= 1.5:
            verdict = "MODERATE_LONG" if bias == "BULLISH" else "MODERATE_SHORT"
        else:
            verdict = "NEUTRAL"

        reasoning = {
            "ai_rank": ai_rank,
            "bias": bias,
            "risk_state": risk_state,
            "explanation": f"Signal ranked {ai_rank} under {risk_state} risk with {bias} bias."
        }

        invalidation_criteria = {
            "price_level": "Sweep low broken" if bias == "BULLISH" else "Sweep high broken",
            "flow_level": "OI collapse or CVD divergence",
            "structural": "Market structure shift against bias"
        }

        decision_id = str(uuid.uuid4())

        record_data = {
            "decision_id": decision_id,
            "signal_id": signal_id,
            "timestamp": timestamp_ms,
            "verdict": verdict,
            "probability": probability,
            "expected_rr": expected_rr,
            "risk_level": risk_state,
            "reasoning": reasoning,
            "invalidation_criteria": invalidation_criteria
        }

        validate_executive_decision_record(record_data)
        await self._persist_record(record_data)
        
        logger.info(f"Signal {signal_id} Executive Verdict: {verdict}")
        return record_data

    @async_retry(retries=3, delay=1.0)
    async def _persist_record(self, data: dict[str, Any]) -> None:
        async with self.session_factory() as session:
            record = SolExecutiveDecision(
                decision_id=data["decision_id"],
                signal_id=data["signal_id"],
                timestamp=data["timestamp"],
                verdict=data["verdict"],
                probability=data["probability"],
                expected_rr=data["expected_rr"],
                risk_level=data["risk_level"],
                reasoning=data["reasoning"],
                invalidation_criteria=data["invalidation_criteria"],
                created_at=datetime.utcnow()
            )
            await session.merge(record)
            await session.commit()
