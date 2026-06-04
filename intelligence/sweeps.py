"""
Liquidity Sweep Engine.

Detects when price wicks into a liquidity zone and rejects,
identifying potential stop hunts and aggressive reversal events.
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from database.models import SolLiquidity, SolOhlcv, SolFeatureStore, SolLiquiditySweep
from intelligence.validators import validate_liquidity_sweep_record
from utils.retry import async_retry

logger = logging.getLogger(__name__)


class SweepsEngine:
    """
    Detects and persists Liquidity Sweeps, scoring them on aggression 
    and probability of reversal.
    """

    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        """
        Initialize SweepsEngine.

        Args:
            session_factory: Async database session factory
        """
        self.session_factory = session_factory
        self.max_retries = 3
        self.backoff_initial = 1.0

    async def process_latest(self, timestamp: datetime, timeframe: str = "1m", phase_ctx=None, **kwargs) -> None:
        """
        Process the latest OHLCV data to detect liquidity sweeps.

        Args:
            timestamp: The datetime of the candle to process.
            timeframe: The timeframe to analyze (default: 1m).
        """
        ts_ms = int(timestamp.timestamp() * 1000)

        async with self.session_factory() as session:
            # 1. Fetch latest candle
            stmt = (
                select(SolOhlcv)
                .where(SolOhlcv.timeframe == timeframe, SolOhlcv.timestamp == ts_ms)
                .limit(1)
            )
            res = await session.execute(stmt)
            candle = res.scalars().first()
            if not candle:
                return

            # 2. Fetch recently SWEPT liquidity pools to see if the sweep occurred in this candle
            # (LiquidityEngine runs just before this and updates the status to SWEPT)
            stmt_swept = (
                select(SolLiquidity)
                .where(SolLiquidity.timeframe == timeframe, SolLiquidity.sweep_status == "SWEPT")
                .order_by(SolLiquidity.timestamp.desc())
            )
            res_swept = await session.execute(stmt_swept)
            swept_pools = res_swept.scalars().all()

            for pool in swept_pools:
                sweep_type = None

                # A sweep is valid if price wicked past the level but closed back below/above it (rejection)
                if pool.liquidity_type == "BSL":
                    # Buy side liquidity -> Bearish sweep
                    if candle.high >= pool.liquidity_level and candle.close < pool.liquidity_level:
                        sweep_type = "BEARISH_SWEEP"
                elif pool.liquidity_type == "SSL":
                    # Sell side liquidity -> Bullish sweep
                    if candle.low <= pool.liquidity_level and candle.close > pool.liquidity_level:
                        sweep_type = "BULLISH_SWEEP"

                if sweep_type:
                    await self._validate_and_persist_sweep(session, candle, sweep_type, timeframe)
                    # We only process one major sweep per candle to avoid noise
                    break

    async def _validate_and_persist_sweep(
        self, 
        session: AsyncSession, 
        candle: SolOhlcv, 
        sweep_type: str, 
        timeframe: str
    ) -> None:
        """
        Validates the sweep against volume and CVD context.
        """
        # Fetch current context
        stmt_context = (
            select(SolFeatureStore)
            .where(SolFeatureStore.timestamp == candle.timestamp)
            .limit(1)
        )
        res_context = await session.execute(stmt_context)
        context = res_context.scalars().first()

        vol_reaction = "NORMAL"
        cvd_reaction = "NORMAL"
        reversal_prob = 0.5
        aggression_score = 0.5

        if context:
            # Volume analysis
            if context.rvol and context.rvol > 1.5:
                vol_reaction = "SPIKE"
                aggression_score += 0.2
            elif context.rvol and context.rvol < 0.8:
                vol_reaction = "LOW"
                aggression_score -= 0.2

            # CVD analysis
            if sweep_type == "BULLISH_SWEEP" and context.cvd and context.cvd < 0:
                cvd_reaction = "ABSORPTION"  # Negative CVD but price closed higher -> absorption
                reversal_prob += 0.2
            elif sweep_type == "BEARISH_SWEEP" and context.cvd and context.cvd > 0:
                cvd_reaction = "ABSORPTION"  # Positive CVD but price closed lower -> absorption
                reversal_prob += 0.2

        record_data = {
            "timestamp": candle.timestamp,
            "timeframe": timeframe,
            "sweep_type": sweep_type,
            "aggression_score": min(max(aggression_score, 0.0), 1.0),
            "volume_reaction": vol_reaction,
            "cvd_reaction": cvd_reaction,
            "orderbook_shift": "UNKNOWN",  # Requires tick-level orderbook alignment for true shift
            "reversal_probability": min(max(reversal_prob, 0.0), 1.0)
        }

        validate_liquidity_sweep_record(record_data)
        await self._persist_record(record_data)

    @async_retry(retries=3, delay=1.0)
    async def _persist_record(self, data: dict[str, Any]) -> None:
        """Persist to database with retry logic."""
        async with self.session_factory() as session:
            record = SolLiquiditySweep(
                timestamp=data["timestamp"],
                timeframe=data["timeframe"],
                sweep_type=data["sweep_type"],
                aggression_score=data["aggression_score"],
                volume_reaction=data["volume_reaction"],
                cvd_reaction=data["cvd_reaction"],
                orderbook_shift=data["orderbook_shift"],
                reversal_probability=data["reversal_probability"],
                created_at=datetime.utcnow()
            )
            await session.merge(record)
            await session.commit()
            logger.debug(f"Persisted {data['sweep_type']} at {data['timestamp']}")
