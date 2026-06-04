"""
Premium / Discount (PD) Array Engine.

Calculates external structure ranges and defines Premium, Discount, and Equilibrium zones.
Used to filter trade probability (e.g., buying in discount, selling in premium).
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from database.models import SolPDArray, SolOhlcv, SolMarketStructure
from intelligence.validators import validate_pd_array_record
from utils.retry import async_retry

logger = logging.getLogger(__name__)


class PDArrayEngine:
    """
    Manages Premium, Discount, and Equilibrium zones dynamically based on external market structure.
    """

    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        """
        Initialize PDArrayEngine.

        Args:
            session_factory: Async database session factory
        """
        self.session_factory = session_factory

    async def process_latest(self, timestamp: datetime, timeframe: str = "1m") -> None:
        """
        Update the current PD Array status based on the latest candle and external swings.
        """
        ts_ms = int(timestamp.timestamp() * 1000)

        async with self.session_factory() as session:
            # 1. Fetch latest candle
            stmt_candle = (
                select(SolOhlcv)
                .where(SolOhlcv.timeframe == timeframe, SolOhlcv.timestamp == ts_ms)
                .limit(1)
            )
            res_candle = await session.execute(stmt_candle)
            candle = res_candle.scalars().first()
            if not candle:
                return

            # 2. Fetch the most recent Major (External) Swing High and Swing Low
            # For this stub, we use the last HIGH and last LOW structure points.
            # In a full implementation, internal/external flags would be strictly enforced.
            stmt_high = (
                select(SolMarketStructure)
                .where(SolMarketStructure.timeframe == timeframe, SolMarketStructure.swing_type == "SWING_HIGH")
                .order_by(SolMarketStructure.timestamp.desc())
                .limit(1)
            )
            res_high = await session.execute(stmt_high)
            recent_high = res_high.scalars().first()

            stmt_low = (
                select(SolMarketStructure)
                .where(SolMarketStructure.timeframe == timeframe, SolMarketStructure.swing_type == "SWING_LOW")
                .order_by(SolMarketStructure.timestamp.desc())
                .limit(1)
            )
            res_low = await session.execute(stmt_low)
            recent_low = res_low.scalars().first()

            if not recent_high or not recent_low:
                return

            # Note: The "range" is defined by the absolute highest and lowest of the last identified swings.
            # However, if price makes a new high/low beyond the swing before a new swing is confirmed,
            # we should dynamically expand the range.
            range_high = max(recent_high.structure_level, candle.high)
            range_low = min(recent_low.structure_level, candle.low)

            if range_high <= range_low:
                return

            equilibrium = (range_high + range_low) / 2.0
            range_size = range_high - range_low
            
            # Define exact threshold limits for Premium/Discount (e.g. upper 50%, lower 50%)
            # Can be fine-tuned to upper 33%, lower 33% if desired.
            premium_zone = equilibrium + (range_size * 0.05) # 5% buffer around eq
            discount_zone = equilibrium - (range_size * 0.05)

            # Determine where current price sits
            current_price = candle.close
            state = "EQUILIBRIUM"

            if current_price >= premium_zone:
                state = "PREMIUM"
            elif current_price <= discount_zone:
                state = "DISCOUNT"

            record_data = {
                "timestamp": candle.timestamp,
                "timeframe": timeframe,
                "range_high": range_high,
                "range_low": range_low,
                "equilibrium": equilibrium,
                "premium_zone": premium_zone,
                "discount_zone": discount_zone,
                "premium_discount_state": state
            }
            
            validate_pd_array_record(record_data)
            await self._persist_record(record_data)

    @async_retry(retries=3, delay=1.0)
    async def _persist_record(self, data: dict[str, Any]) -> None:
        async with self.session_factory() as session:
            record = SolPDArray(
                timestamp=data["timestamp"],
                timeframe=data["timeframe"],
                range_high=data["range_high"],
                range_low=data["range_low"],
                equilibrium=data["equilibrium"],
                premium_zone=data["premium_zone"],
                discount_zone=data["discount_zone"],
                premium_discount_state=data["premium_discount_state"],
                created_at=datetime.utcnow()
            )
            await session.merge(record)
            await session.commit()
            # Suppressing debug log here as it happens every minute and could get noisy
            # logger.debug(f"Persisted PD Array at {data['timestamp']}: {data['premium_discount_state']}")
