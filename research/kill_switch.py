"""
Strategy Kill Switch Engine.

Monitors live/rolling strategy health and disables execution if the statistical 
edge decays, drawdowns breach thresholds, or market regimes become unstable.
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from database.models import SolStrategyStatus
from intelligence.validators import validate_strategy_status_record
from utils.retry import async_retry

logger = logging.getLogger(__name__)


class KillSwitchEngine:
    """
    Automated governance and capital protection.
    """

    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory
        # Thresholds
        self.max_drawdown_limit = 15.0 # 15%
        self.min_expectancy_limit = 0.05

    async def evaluate_strategy_health(
        self,
        strategy_name: str,
        current_drawdown: float,
        rolling_expectancy: float
    ) -> str:
        """
        Evaluates health and updates the global strategy status.
        """
        status = "SAFE"
        reason = "System nominal."

        if current_drawdown >= self.max_drawdown_limit:
            status = "DISABLED"
            reason = f"Max drawdown breached: {current_drawdown:.2f}%"
        elif rolling_expectancy < 0.0:
            status = "RESTRICTED"
            reason = f"Expectancy negative: {rolling_expectancy:.2f}"
        elif current_drawdown >= (self.max_drawdown_limit * 0.7):
            status = "WARNING"
            reason = "Approaching max drawdown."

        record_data = {
            "strategy_name": strategy_name,
            "status": status,
            "reason": reason
        }

        validate_strategy_status_record(record_data)
        await self._persist_record(record_data)
        
        if status != "SAFE":
            logger.warning(f"Strategy {strategy_name} status changed to {status}: {reason}")
            
        return status

    @async_retry(retries=3, delay=1.0)
    async def _persist_record(self, data: dict[str, Any]) -> None:
        async with self.session_factory() as session:
            record = SolStrategyStatus(
                strategy_name=data["strategy_name"],
                status=data["status"],
                reason=data["reason"],
                last_updated_at=datetime.utcnow()
            )
            await session.merge(record)
            await session.commit()
