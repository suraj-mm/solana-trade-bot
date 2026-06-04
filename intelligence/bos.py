"""
BOS (Break of Structure) Engine.

Detects Bullish and Bearish Breaks of Structure.
Validates the break against volume, OI, and CVD context to assign a quality score.
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from database.models import SolMarketStructure, SolOhlcv, SolFeatureStore, SolBOS
from intelligence.validators import validate_bos_record
from utils.retry import async_retry

logger = logging.getLogger(__name__)


class BOSEngine:
    """
    Detects and persists Break of Structure events (BOS),
    with confluence scoring based on volume, Open Interest, and CVD.
    """

    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        """
        Initialize BOSEngine.

        Args:
            session_factory: Async database session factory
        """
        self.session_factory = session_factory
        self.max_retries = 3
        self.backoff_initial = 1.0

    async def process_latest(self, timestamp: datetime, timeframe: str = "1m", phase_ctx=None, **kwargs) -> None:
        """
        Process the latest OHLCV data against established swing points
        to detect structural breaks.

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

            # 2. Fetch the most recent Swing High and Swing Low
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

            bos_type = None
            if recent_high and candle.close > recent_high.structure_level:
                # Potential Bullish BOS
                # Make sure the swing wasn't detected AT this same timestamp to avoid circular logic
                if recent_high.timestamp < candle.timestamp:
                    bos_type = "BULLISH"
            elif recent_low and candle.close < recent_low.structure_level:
                # Potential Bearish BOS
                if recent_low.timestamp < candle.timestamp:
                    bos_type = "BEARISH"

            if bos_type:
                await self._validate_and_persist_bos(session, candle, bos_type, timeframe)

    async def _validate_and_persist_bos(
        self, 
        session: AsyncSession, 
        candle: SolOhlcv, 
        bos_type: str, 
        timeframe: str
    ) -> None:
        """
        Validates the BOS with volume/OI/CVD confluence and persists it.
        """
        # Fetch current context from feature store
        stmt_context = (
            select(SolFeatureStore)
            .where(SolFeatureStore.timestamp == candle.timestamp)
            .limit(1)
        )
        res_context = await session.execute(stmt_context)
        context = res_context.scalars().first()

        vol_conf = "WEAK"
        oi_conf = "WEAK"
        cvd_conf = "WEAK"
        quality_score = "LOW"

        if context:
            # Volume Confirmation
            if context.rvol and context.rvol > 1.2:
                vol_conf = "STRONG"
            
            # OI Confirmation
            if context.oi_delta and context.oi_delta > 0:
                oi_conf = "RISING"
            elif context.oi_delta and context.oi_delta < 0:
                oi_conf = "FALLING"

            # CVD Confirmation
            if bos_type == "BULLISH" and context.cvd and context.cvd > 0:
                cvd_conf = "STRONG"
            elif bos_type == "BEARISH" and context.cvd and context.cvd < 0:
                cvd_conf = "STRONG"

        # Determine Quality Score
        score = 0
        if vol_conf == "STRONG": score += 1
        if (bos_type == "BULLISH" and oi_conf == "RISING") or (bos_type == "BEARISH" and oi_conf == "RISING"):
            score += 1 # Generally rising OI on a breakout indicates strong commitment
        if cvd_conf == "STRONG": score += 1

        if score == 3:
            quality_score = "HIGH"
        elif score == 2:
            quality_score = "MEDIUM"
        else:
            quality_score = "LOW"

        record_data = {
            "timestamp": candle.timestamp,
            "timeframe": timeframe,
            "bos_type": bos_type,
            "internal_external_flag": "EXTERNAL",  # Simplifying for now
            "volume_confirmation": vol_conf,
            "oi_confirmation": oi_conf,
            "cvd_confirmation": cvd_conf,
            "quality_score": quality_score
        }

        validate_bos_record(record_data)
        await self._persist_record(record_data)

    @async_retry(retries=3, delay=1.0)
    async def _persist_record(self, data: dict[str, Any]) -> None:
        """Persist to database with retry logic."""
        async with self.session_factory() as session:
            record = SolBOS(
                timestamp=data["timestamp"],
                timeframe=data["timeframe"],
                bos_type=data["bos_type"],
                internal_external_flag=data["internal_external_flag"],
                volume_confirmation=data["volume_confirmation"],
                oi_confirmation=data["oi_confirmation"],
                cvd_confirmation=data["cvd_confirmation"],
                quality_score=data["quality_score"],
                created_at=datetime.utcnow()
            )
            await session.merge(record)
            await session.commit()
            logger.debug(f"Persisted {data['bos_type']} BOS at {data['timestamp']}")
