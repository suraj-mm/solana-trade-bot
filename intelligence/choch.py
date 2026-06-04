"""
CHOCH (Change of Character) Engine.

Detects early trend reversals by observing structural shifts 
combined with CVD divergences, liquidity sweeps, and funding extremes.
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from database.models import SolMarketStructure, SolOhlcv, SolFeatureStore, SolCHOCH, SolLiquiditySweep
from intelligence.validators import validate_choch_record
from utils.retry import async_retry

logger = logging.getLogger(__name__)


class CHOCHEngine:
    """
    Detects and persists Change of Character events (CHOCH) to identify early
    market reversals, scoring them based on confluence.
    """

    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        """
        Initialize CHOCHEngine.

        Args:
            session_factory: Async database session factory
        """
        self.session_factory = session_factory
        self.max_retries = 3
        self.backoff_initial = 1.0

    async def process_latest(self, timestamp: datetime, timeframe: str = "1m", phase_ctx=None, **kwargs) -> None:
        """
        Process the latest OHLCV data to detect a CHOCH event.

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

            # 2. Look for recent structural shifts (e.g., lower low after higher lows)
            stmt_swings = (
                select(SolMarketStructure)
                .where(SolMarketStructure.timeframe == timeframe)
                .order_by(SolMarketStructure.timestamp.desc())
                .limit(3)
            )
            res_swings = await session.execute(stmt_swings)
            recent_swings = list(res_swings.scalars().all())

            if len(recent_swings) < 3:
                return

            # Analyze recent swings to determine CHOCH
            # Bearish CHOCH: Price was making HH/HL, then makes a LL.
            # Bullish CHOCH: Price was making LL/LH, then makes a HH.
            choch_type = None

            # VERY simple heuristic for stub:
            last_swing = recent_swings[0]
            if last_swing.timestamp == candle.timestamp:
                if last_swing.higher_lower_flag == "LOWER_LOW" and recent_swings[1].higher_lower_flag in ("HIGHER_LOW", "HIGHER_HIGH"):
                    choch_type = "BEARISH"
                elif last_swing.higher_lower_flag == "HIGHER_HIGH" and recent_swings[1].higher_lower_flag in ("LOWER_HIGH", "LOWER_LOW"):
                    choch_type = "BULLISH"

            if choch_type:
                await self._validate_and_persist_choch(session, candle, choch_type, timeframe)

    async def _validate_and_persist_choch(
        self, 
        session: AsyncSession, 
        candle: SolOhlcv, 
        choch_type: str, 
        timeframe: str
    ) -> None:
        """
        Validates the CHOCH with CVD divergences and funding, scores it, and persists.
        """
        # Fetch current context
        stmt_context = (
            select(SolFeatureStore)
            .where(SolFeatureStore.timestamp == candle.timestamp)
            .limit(1)
        )
        res_context = await session.execute(stmt_context)
        context = res_context.scalars().first()

        # Check for recent sweeps (e.g. in the last 15 minutes)
        lookback_ms = candle.timestamp - (15 * 60 * 1000)
        stmt_sweeps = (
            select(SolLiquiditySweep)
            .where(SolLiquiditySweep.timeframe == timeframe, SolLiquiditySweep.timestamp >= lookback_ms)
            .limit(1)
        )
        res_sweeps = await session.execute(stmt_sweeps)
        recent_sweep = res_sweeps.scalars().first()

        cvd_divergence = False
        funding_extreme = False
        liquidity_sweep = recent_sweep is not None

        if context:
            # Example CVD Divergence detection (simplified)
            # If price made a new high but CVD is negative -> bearish div
            if choch_type == "BEARISH" and context.cvd and context.cvd < 0:
                cvd_divergence = True
            elif choch_type == "BULLISH" and context.cvd and context.cvd > 0:
                cvd_divergence = True

            # Funding Extreme
            if context.funding and abs(context.funding) > 0.001:  # Arbitrary threshold
                funding_extreme = True

        # Calculate Confluence Score
        score = 0.25 # Base weight for structural shift
        if cvd_divergence: score += 0.25
        if liquidity_sweep: score += 0.25
        if funding_extreme: score += 0.25

        record_data = {
            "timestamp": candle.timestamp,
            "timeframe": timeframe,
            "choch_type": choch_type,
            "confluence_score": min(score, 1.0),
            "cvd_divergence_flag": cvd_divergence,
            "liquidity_sweep_flag": liquidity_sweep,
            "funding_extreme_flag": funding_extreme
        }

        validate_choch_record(record_data)
        await self._persist_record(record_data)

    @async_retry(retries=3, delay=1.0)
    async def _persist_record(self, data: dict[str, Any]) -> None:
        """Persist to database with retry logic."""
        async with self.session_factory() as session:
            record = SolCHOCH(
                timestamp=data["timestamp"],
                timeframe=data["timeframe"],
                choch_type=data["choch_type"],
                confluence_score=data["confluence_score"],
                cvd_divergence_flag=data["cvd_divergence_flag"],
                liquidity_sweep_flag=data["liquidity_sweep_flag"],
                funding_extreme_flag=data["funding_extreme_flag"],
                created_at=datetime.utcnow()
            )
            await session.merge(record)
            await session.commit()
            logger.debug(f"Persisted {data['choch_type']} CHOCH at {data['timestamp']}")
