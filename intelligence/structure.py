"""
Swing Structure Engine.

Detects swing highs and lows dynamically.
Adapts swing sensitivity based on ATR and Market Regime.
Classifies swings into Higher Highs, Lower Highs, Higher Lows, Lower Lows.
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from database.models import SolMarketStructure, SolOhlcv, SolFeatureStore
from intelligence.validators import validate_market_structure_record
from utils.retry import async_retry

logger = logging.getLogger(__name__)


class SwingStructureEngine:
    """
    Detects and persists Swing Highs and Swing Lows based on OHLCV data,
    adjusting sensitivity based on ATR and Market Regime.
    """

    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        """
        Initialize SwingStructureEngine.

        Args:
            session_factory: Async database session factory
        """
        self.session_factory = session_factory
        self.max_retries = 3
        self.backoff_initial = 1.0

    async def process_latest(self, timestamp: datetime, timeframe: str = "1m", phase_ctx=None, **kwargs) -> None:
        """
        Process the latest OHLCV data to detect new swing points.
        Normally called after the latest candle and features are stored.

        Args:
            timestamp: The datetime of the candle to process.
            timeframe: The timeframe to analyze (default: 1m).
        """
        ts_ms = int(timestamp.timestamp() * 1000)

        async with self.session_factory() as session:
            # 1. Fetch recent OHLCV window (e.g., last 20 candles for context)
            stmt = (
                select(SolOhlcv)
                .where(SolOhlcv.timeframe == timeframe, SolOhlcv.timestamp <= ts_ms)
                .order_by(SolOhlcv.timestamp.desc())
                .limit(20)
            )
            res = await session.execute(stmt)
            candles = res.scalars().all()

            if len(candles) < 5:
                logger.debug(f"Not enough candles for swing detection on {timeframe}")
                return

            candles = list(reversed(candles))  # Chronological order

            # 2. Fetch current context (ATR, Regime) from feature store
            stmt_context = (
                select(SolFeatureStore)
                .where(SolFeatureStore.timestamp == ts_ms)
                .limit(1)
            )
            res_context = await session.execute(stmt_context)
            context = res_context.scalars().first()

            atr = context.atr if context and context.atr else 0.0
            regime = context.market_regime if context else "UNKNOWN"

            # 3. Adapt sensitivity based on regime
            # Default window is 2 bars left and right. Expand if HIGH VOLATILITY.
            window = 2
            if regime == "VOLATILE":
                window = 3
            elif regime == "LOW_VOL":
                window = 1

            # 4. Check if the candle at `len(candles) - 1 - window` is a swing
            target_idx = len(candles) - 1 - window
            if target_idx < window:
                return

            target_candle = candles[target_idx]
            
            is_swing_high = True
            is_swing_low = True

            for i in range(target_idx - window, target_idx + window + 1):
                if i == target_idx:
                    continue
                if candles[i].high >= target_candle.high:
                    is_swing_high = False
                if candles[i].low <= target_candle.low:
                    is_swing_low = False

            if is_swing_high:
                await self._handle_swing(session, target_candle, "SWING_HIGH", target_candle.high, atr, regime, timeframe)
            
            if is_swing_low:
                await self._handle_swing(session, target_candle, "SWING_LOW", target_candle.low, atr, regime, timeframe)

    async def _handle_swing(
        self, 
        session: AsyncSession, 
        candle: SolOhlcv, 
        swing_type: str, 
        level: float, 
        atr: float, 
        regime: str,
        timeframe: str
    ) -> None:
        """
        Classifies and persists the detected swing.
        """
        # Fetch the last swing of the same type to classify HH, HL, LH, LL
        stmt = (
            select(SolMarketStructure)
            .where(SolMarketStructure.timeframe == timeframe, SolMarketStructure.swing_type == swing_type)
            .order_by(SolMarketStructure.timestamp.desc())
            .limit(1)
        )
        res = await session.execute(stmt)
        last_swing = res.scalars().first()

        classification = "UNKNOWN"
        if swing_type == "SWING_HIGH":
            if last_swing and level > last_swing.structure_level:
                classification = "HIGHER_HIGH"
            else:
                classification = "LOWER_HIGH"
        else:
            if last_swing and level > last_swing.structure_level:
                classification = "HIGHER_LOW"
            else:
                classification = "LOWER_LOW"

        record_data = {
            "timestamp": candle.timestamp,
            "timeframe": timeframe,
            "swing_type": swing_type,
            "structure_level": level,
            "internal_external_flag": "INTERNAL",  # Defaulting to internal for simple detection
            "higher_lower_flag": classification,
            "atr_context": atr,
            "regime_context": regime,
        }

        validate_market_structure_record(record_data)
        await self._persist_record(record_data)

    @async_retry(retries=3, delay=1.0)
    async def _persist_record(self, data: dict[str, Any]) -> None:
        """Persist to database with retry logic."""
        async with self.session_factory() as session:
            record = SolMarketStructure(
                timestamp=data["timestamp"],
                timeframe=data["timeframe"],
                swing_type=data["swing_type"],
                structure_level=data["structure_level"],
                internal_external_flag=data["internal_external_flag"],
                higher_lower_flag=data["higher_lower_flag"],
                atr_context=data.get("atr_context"),
                regime_context=data.get("regime_context"),
                created_at=datetime.utcnow()
            )
            # Upsert logic (if using Postgres it would be different, but assuming session.merge for generic upsert here)
            await session.merge(record)
            await session.commit()
            logger.debug(f"Persisted {data['swing_type']} at {data['timestamp']}")
