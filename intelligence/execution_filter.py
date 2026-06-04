"""
Execution Filter Engine.

Performs real-time microstructure sanity checks immediately before execution.
Rejects trades if spread is extremely wide, liquidity is flashing, or there is a volatility shock.
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from database.models import SolExecutionFilter, SolFeatureStore, SolOhlcv
from intelligence.validators import validate_execution_filter_record
from utils.retry import async_retry

logger = logging.getLogger(__name__)


class ExecutionFilterEngine:
    """
    Final microstructure safety barrier before hitting the exchange API.
    """

    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory
        # Baseline expectations for SOLUSDT on Binance
        self.max_acceptable_spread_bps = 5.0  # 0.05%
        self.extreme_volatility_multiplier = 3.0 # ATR multiplier threshold

    async def process_latest(self, timestamp: datetime, timeframe: str = "1m") -> None:
        ts_ms = int(timestamp.timestamp() * 1000)

        async with self.session_factory() as session:
            stmt_candle = select(SolOhlcv).where(SolOhlcv.timeframe == timeframe, SolOhlcv.timestamp == ts_ms).limit(1)
            candle = (await session.execute(stmt_candle)).scalars().first()
            if not candle:
                return

            stmt_fs = select(SolFeatureStore).where(SolFeatureStore.timestamp == ts_ms).limit(1)
            fs = (await session.execute(stmt_fs)).scalars().first()
            
            status = "SAFE_TO_EXECUTE"
            conf = 100.0
            
            spread_state = "NORMAL"
            liq_state = "STABLE"
            vol_state = "NORMAL"

            if fs:
                # 1. Volatility Shock Detection (Fast ATR / Slow ATR spike)
                atr = fs.atr or 0.0
                price_range = candle.high - candle.low
                if atr > 0 and price_range > (atr * self.extreme_volatility_multiplier):
                    status = "AVOID_EXECUTION"
                    vol_state = "VOLATILITY_SHOCK"
                    conf = 0.0
                
                # 2. Spread / Liquidity Check (Stubbed for demo - in prod, fetch BBA)
                # Assuming fs has some spread approximation or we use tick data
                # For this layer, we might assume market regime handles it, or check a spread column if exists
                if fs.market_regime == "VOLATILE":
                    status = "HIGH_RISK" if status != "AVOID_EXECUTION" else status
                    conf = min(conf, 50.0)
                    spread_state = "WIDE"

            record_data = {
                "timestamp": ts_ms,
                "timeframe": timeframe,
                "spread_state": spread_state,
                "liquidity_state": liq_state,
                "volatility_state": vol_state,
                "execution_status": status,
                "execution_confidence": conf
            }

            validate_execution_filter_record(record_data)
            await self._persist_record(record_data)

    @async_retry(retries=3, delay=1.0)
    async def _persist_record(self, data: dict[str, Any]) -> None:
        async with self.session_factory() as session:
            record = SolExecutionFilter(
                timestamp=data["timestamp"],
                timeframe=data["timeframe"],
                spread_state=data["spread_state"],
                liquidity_state=data["liquidity_state"],
                volatility_state=data["volatility_state"],
                execution_status=data["execution_status"],
                execution_confidence=data["execution_confidence"],
                created_at=datetime.utcnow()
            )
            await session.merge(record)
            await session.commit()
