"""
Risk Command Center.

Institutional risk cockpit. Analyzes macro portfolio state, volatility metrics, 
and signal concentration to output strict operational danger states (e.g. SAFE, CRITICAL).
"""
from __future__ import annotations

import logging
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from database.models import SolRiskTerminal
from intelligence.validators import validate_risk_terminal_record
from utils.retry import async_retry

logger = logging.getLogger(__name__)


class RiskCommandCenter:
    """
    Dictates the macro systemic risk state for the DOS API.
    """

    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory

    async def evaluate_system_risk(
        self,
        timestamp_ms: int,
        expected_volatility: float,
        signal_concentration: float
    ) -> dict[str, Any]:
        """
        Calculates the current global operational risk level.
        """
        # Base logic
        if expected_volatility > 0.05 or signal_concentration > 0.8:
            current_risk_state = "CRITICAL"
        elif expected_volatility > 0.03 or signal_concentration > 0.5:
            current_risk_state = "HIGH_RISK"
        elif expected_volatility > 0.015:
            current_risk_state = "CAUTION"
        else:
            current_risk_state = "SAFE"

        risk_id = str(uuid.uuid4())

        record_data = {
            "risk_id": risk_id,
            "timestamp": timestamp_ms,
            "current_risk_state": current_risk_state,
            "expected_volatility": round(expected_volatility, 4),
            "signal_concentration": round(signal_concentration, 2)
        }

        validate_risk_terminal_record(record_data)
        await self._persist_record(record_data)
        
        if current_risk_state in ["HIGH_RISK", "CRITICAL"]:
            logger.warning(f"Risk Command escalating to {current_risk_state}")
        else:
            logger.debug(f"Risk Command state: {current_risk_state}")
            
        return record_data

    @async_retry(retries=3, delay=1.0)
    async def _persist_record(self, data: dict[str, Any]) -> None:
        async with self.session_factory() as session:
            record = SolRiskTerminal(
                risk_id=data["risk_id"],
                timestamp=data["timestamp"],
                current_risk_state=data["current_risk_state"],
                expected_volatility=data["expected_volatility"],
                signal_concentration=data["signal_concentration"],
                created_at=datetime.utcnow()
            )
            await session.merge(record)
            await session.commit()
