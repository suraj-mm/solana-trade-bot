"""
Cumulative Volume Delta (CVD) Engine for SOLUSDT Binance Futures.

Calculates cumulative buy/sell volume deltas across multiple timeframes.
CVD reveals aggressive order flow direction and identifies divergence
from price movements (potential reversals).

Key divergence signals:
- Price makes higher high but CVD makes lower high = bearish divergence (reversal)
- Price makes lower low but CVD makes higher low = bullish divergence (reversal)

CVD is calculated from individual trade ticks:
- Buy trades (buyer aggressor): contribute to buy volume
- Sell trades (seller aggressor): contribute to sell volume
- Delta = buy_volume - sell_volume
- Cumulative = running sum from start of day

This module:
1. Aggregates trade ticks into OHLCV candles by timeframe
2. Calculates buy/sell volume per candle
3. Computes delta volume and cumulative delta
4. Detects divergence from price action
5. Persists to PostgreSQL for analysis
6. Implements validation and error handling
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Optional

from sqlalchemy import and_, desc, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from config import TIMEFRAMES, RETRY_BACKOFF_SECONDS, MAX_RETRY_ATTEMPTS
from database.models import SolTradeTick, SolCVD, SolOhlcv
from utils.logging import configure_logging
from utils.retry import async_retry
from state_manager.state_publisher import StatePublisher

logger = logging.getLogger(__name__)


@dataclass
class CVDData:
    """Container for CVD metrics."""

    timestamp: int  # milliseconds
    timeframe: str
    buy_volume: float
    sell_volume: float
    delta_volume: float
    cumulative_delta: float
    delta_divergence: bool = False
    divergence_type: str | None = None

    def __post_init__(self) -> None:
        """Validate data integrity."""
        if self.timestamp <= 0:
            raise ValueError(f"Invalid timestamp: {self.timestamp}")
        if not isinstance(self.timeframe, str):
            raise ValueError(f"Invalid timeframe: {self.timeframe}")
        if self.buy_volume < 0:
            raise ValueError(f"Buy volume cannot be negative: {self.buy_volume}")
        if self.sell_volume < 0:
            raise ValueError(f"Sell volume cannot be negative: {self.sell_volume}")


class CVDEngine:
    """
    Cumulative Volume Delta (CVD) engine for SOLUSDT futures.

    Tracks buy/sell volume imbalances and cumulative deltas across
    multiple timeframes. Detects order flow divergence from price.

    Architecture:
    - Multi-timeframe CVD calculation (1m, 5m, 15m, 1h, 4h, 1d)
    - Real-time aggregation from individual trade ticks
    - Divergence detection (price divergence from volume)
    - PostgreSQL UPSERT for deduplication
    - Exponential backoff retry for failures
    """

    def __init__(
        self,
        session_factory: sessionmaker[AsyncSession],
        max_retries: int = MAX_RETRY_ATTEMPTS,
        backoff_initial: float = RETRY_BACKOFF_SECONDS,
        publisher: StatePublisher | None = None,
    ) -> None:
        """
        Initialize CVD Engine.

        Args:
            session_factory: SQLAlchemy async session factory
            max_retries: Maximum retry attempts
            backoff_initial: Initial backoff delay in seconds
            publisher: Optional StatePublisher for Redis architecture
        """
        self.session_factory = session_factory
        self.max_retries = max_retries
        self.backoff_initial = backoff_initial
        self.publisher = publisher

        logger.info("CVDEngine initialized")

    @staticmethod
    def _timeframe_to_milliseconds(timeframe: str) -> int:
        """Convert timeframe string to milliseconds."""
        mapping = {
            "1m": 60_000,
            "5m": 5 * 60_000,
            "15m": 15 * 60_000,
            "1h": 60 * 60_000,
            "4h": 4 * 60 * 60_000,
            "1d": 24 * 60 * 60_000,
        }
        return mapping.get(timeframe, 60_000)

    @staticmethod
    def _align_timestamp(timestamp: int, timeframe_ms: int) -> int:
        """Align timestamp to candle start."""
        return (timestamp // timeframe_ms) * timeframe_ms

    async def calculate_cvd(
        self, candle_timestamp: int, timeframe: str
    ) -> CVDData | None:
        """
        Calculate CVD for a specific candle.

        Aggregates all trade ticks within the candle period and calculates
        buy volume, sell volume, delta, and cumulative delta.

        Args:
            candle_timestamp: Candle start timestamp in milliseconds
            timeframe: Timeframe string (1m, 5m, etc.)

        Returns:
            CVDData if successful, None if insufficient data
        """
        try:
            timeframe_ms = self._timeframe_to_milliseconds(timeframe)
            candle_end = candle_timestamp + timeframe_ms

            async with self.session_factory() as session:
                # Get all trades in this candle period
                trade_stmt = (
                    SolTradeTick.__table__.select()
                    .where(
                        and_(
                            SolTradeTick.timestamp >= candle_timestamp,
                            SolTradeTick.timestamp < candle_end,
                        )
                    )
                    .order_by(SolTradeTick.timestamp)
                )

                trade_result = await session.execute(trade_stmt)
                trades = trade_result.fetchall()

                if not trades:
                    return None

                # Calculate buy/sell volume
                buy_volume = sum(
                    trade.quote_value for trade in trades if trade.is_buyer_aggressor
                )
                sell_volume = sum(
                    trade.quote_value for trade in trades if trade.is_seller_aggressor
                )

                delta_volume = buy_volume - sell_volume

                # Calculate cumulative delta (from start of day)
                day_start = (candle_timestamp // (24 * 60 * 60_000)) * (24 * 60 * 60_000)
                cumulative_stmt = (
                    SolCVD.__table__.select()
                    .where(
                        and_(
                            SolCVD.timestamp >= day_start,
                            SolCVD.timestamp < candle_timestamp,
                            SolCVD.timeframe == timeframe,
                        )
                    )
                    .order_by(desc(SolCVD.timestamp))
                    .limit(1)
                )

                cumulative_result = await session.execute(cumulative_stmt)
                prev_row = cumulative_result.fetchone()

                cumulative_delta = (
                    (prev_row.cumulative_delta if prev_row else 0.0) + delta_volume
                )

                # Detect divergence
                divergence_flag, divergence_type = await self._detect_divergence(
                    candle_timestamp, timeframe, delta_volume
                )

                return CVDData(
                    timestamp=candle_timestamp,
                    timeframe=timeframe,
                    buy_volume=buy_volume,
                    sell_volume=sell_volume,
                    delta_volume=delta_volume,
                    cumulative_delta=cumulative_delta,
                    delta_divergence=divergence_flag,
                    divergence_type=divergence_type,
                )

        except Exception as e:
            logger.error(f"Failed to calculate CVD for {timeframe}: {e}")
            return None

    async def _detect_divergence(
        self, candle_timestamp: int, timeframe: str, current_delta: float
    ) -> tuple[bool, str | None]:
        """
        Detect CVD divergence from price movements.

        Divergence signals:
        - Price higher high + CVD lower high = bearish divergence
        - Price lower low + CVD higher low = bullish divergence

        Args:
            candle_timestamp: Current candle timestamp
            timeframe: Current timeframe
            current_delta: Current delta volume

        Returns:
            Tuple of (divergence_flag, divergence_type)
        """
        try:
            async with self.session_factory() as session:
                # Get previous 2 candles for comparison
                price_stmt = (
                    SolOhlcv.__table__.select()
                    .where(SolOhlcv.timeframe == timeframe)
                    .order_by(desc(SolOhlcv.timestamp))
                    .limit(3)
                )

                price_result = await session.execute(price_stmt)
                price_candles = price_result.fetchall()

                cvd_stmt = (
                    SolCVD.__table__.select()
                    .where(SolCVD.timeframe == timeframe)
                    .order_by(desc(SolCVD.timestamp))
                    .limit(3)
                )

                cvd_result = await session.execute(cvd_stmt)
                cvd_candles = cvd_result.fetchall()

                if len(price_candles) < 3 or len(cvd_candles) < 2:
                    return False, None

                # Check for higher high / lower high divergence
                current_price_high = float(price_candles[0].high)
                previous_price_high = float(price_candles[1].high)
                prev_prev_price_high = float(price_candles[2].high)

                current_cvd_delta = current_delta
                previous_cvd_delta = cvd_candles[0].delta_volume

                # Price makes higher high but CVD makes lower high
                if (current_price_high > previous_price_high > prev_prev_price_high and
                    current_cvd_delta < previous_cvd_delta):
                    return True, "BEARISH"

                # Price makes lower low but CVD makes higher low
                current_price_low = float(price_candles[0].low)
                previous_price_low = float(price_candles[1].low)
                prev_prev_price_low = float(price_candles[2].low)

                if (current_price_low < previous_price_low < prev_prev_price_low and
                    current_cvd_delta > previous_cvd_delta):
                    return True, "BULLISH"

                return False, None

        except Exception as e:
            logger.warning(f"Divergence detection failed: {e}")
            return False, None

    async def persist_cvd_data(self, data: CVDData) -> bool:
        """
        Persist CVD data to PostgreSQL.

        Uses UPSERT to handle duplicate timestamps per timeframe.

        Args:
            data: CVDData to persist

        Returns:
            True if successful, False otherwise
        """

        @async_retry(
            retries=self.max_retries,
            delay=self.backoff_initial,
            on_retry=lambda exc, attempt: logger.warning(
                f"CVD persistence failed (attempt {attempt}): {exc}. Retrying..."
            ),
        )
        async def _persist() -> bool:
            try:
                from sqlalchemy import delete as sa_delete
                async with self.session_factory() as session:
                    values = dict(
                        timestamp=data.timestamp,
                        timeframe=data.timeframe,
                        buy_volume=data.buy_volume,
                        sell_volume=data.sell_volume,
                        delta_volume=data.delta_volume,
                        cumulative_delta=data.cumulative_delta,
                        delta_divergence=data.delta_divergence,
                        divergence_type=data.divergence_type,
                    )
                    await session.execute(
                        sa_delete(SolCVD).where(
                            SolCVD.timestamp == data.timestamp,
                            SolCVD.timeframe == data.timeframe,
                        )
                    )
                    await session.execute(SolCVD.__table__.insert().values(**values))
                    await session.commit()

                    logger.debug(f"Persisted CVD: {data.timeframe} @ {data.timestamp}")
                    return True

            except Exception as e:
                logger.error(f"Failed to persist CVD: {e}")
                raise

        return await _persist()

    async def calculate_and_persist_cvd(
        self, candle_timestamp: int, timeframe: str
    ) -> bool:
        """
        Calculate CVD and persist to database.

        Args:
            candle_timestamp: Candle timestamp in milliseconds
            timeframe: Timeframe string

        Returns:
            True if successful, False otherwise
        """
        try:
            cvd_data = await self.calculate_cvd(candle_timestamp, timeframe)

            if cvd_data:
                await self.persist_cvd_data(cvd_data)
                logger.info(
                    f"CVD {timeframe}: Delta={cvd_data.delta_volume:.2f} | "
                    f"Cumulative={cvd_data.cumulative_delta:.2f} | "
                    f"Divergence={cvd_data.divergence_flag}"
                )
                
                # Phase X: Push to Redis State Architecture
                if self.publisher:
                    try:
                        redis_data = {
                            "c0_delta": cvd_data.delta_volume,
                            "trend_20": cvd_data.cumulative_delta,  # rough approximation for testing
                        }
                        await self.publisher.publish_cvd(timeframe, redis_data)
                    except Exception as redis_e:
                        logger.warning(f"Failed to publish CVD to Redis: {redis_e}")

                return True

            return False

        except Exception as e:
            logger.error(f"Error in calculate_and_persist_cvd: {e}")
            return False

    async def process_completed_candles(self, completed_candle_timestamp: int) -> None:
        """
        Process CVD for all completed timeframes.

        Called when a new candle completes (from Phase 1 collector).

        Args:
            completed_candle_timestamp: Timestamp of completed candle
        """
        logger.debug(f"Processing CVD for candle @ {completed_candle_timestamp}")

        tasks = []
        for timeframe in TIMEFRAMES:
            # Align timestamp to candle start
            timeframe_ms = self._timeframe_to_milliseconds(timeframe)
            aligned_ts = self._align_timestamp(completed_candle_timestamp, timeframe_ms)

            task = self.calculate_and_persist_cvd(aligned_ts, timeframe)
            tasks.append(task)

        # Execute all calculations concurrently
        import asyncio
        results = await asyncio.gather(*tasks, return_exceptions=True)

        successful = sum(1 for r in results if r is True)
        logger.debug(f"CVD processing complete: {successful}/{len(TIMEFRAMES)} timeframes")
