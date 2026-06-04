"""
Open Interest Intelligence Engine for SOLUSDT Binance Futures.

Analyzes open interest trends, velocity, acceleration, and divergence from
price movements. Open Interest (OI) represents the total number of contracts
held by traders, providing insight into trend strength and reversal signals.

Key insights:
- Price ↑ + OI ↑: Trend confirmation
- Price ↑ + OI ↓: Weak/weakening trend
- Price ↓ + OI ↑: Short pressure/capitulation
- Price flat + OI spike: Compression/expansion setup

This module:
1. Fetches current OI from Binance API
2. Calculates delta, velocity, acceleration metrics
3. Maintains rolling averages (5m, 15m, 1h)
4. Detects OI divergence from price movements
5. Persists to PostgreSQL with deduplication
6. Implements retry, validation, and logging
"""
from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import Optional

from sqlalchemy import and_, desc
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from config import RETRY_BACKOFF_SECONDS, MAX_RETRY_ATTEMPTS
from database.models import SolOpenInterest, SolOhlcv
from utils.logging import configure_logging
from utils.retry import async_retry
from state_manager.state_publisher import StatePublisher

logger = logging.getLogger(__name__)


@dataclass
class OpenInterestData:
    """Container for open interest metrics."""

    timestamp: int  # milliseconds
    open_interest: float
    oi_delta: float
    oi_velocity: float | None = None
    oi_acceleration: float | None = None
    rolling_oi_5m: float | None = None
    rolling_oi_15m: float | None = None
    rolling_oi_1h: float | None = None
    divergence_flag: bool = False
    divergence_type: str | None = None

    def __post_init__(self) -> None:
        """Validate data integrity."""
        if self.timestamp <= 0:
            raise ValueError(f"Invalid timestamp: {self.timestamp}")
        if self.open_interest < 0:
            raise ValueError(f"OI cannot be negative: {self.open_interest}")


class OpenInterestEngine:
    """
    Open Interest analysis engine for SOLUSDT perpetual futures.

    Tracks OI trends, detects divergence from price movements, and identifies
    potential reversal or continuation signals.

    Architecture:
    - Async-first for high-frequency market data
    - Exponential backoff retry for API/DB failures
    - Batch calculation of rolling averages
    - Automatic divergence detection
    - PostgreSQL UPSERT for deduplication
    """

    def __init__(
        self,
        session_factory: sessionmaker[AsyncSession],
        max_retries: int = MAX_RETRY_ATTEMPTS,
        backoff_initial: float = RETRY_BACKOFF_SECONDS,
        publisher: StatePublisher | None = None,
    ) -> None:
        """
        Initialize Open Interest Engine.

        Args:
            session_factory: SQLAlchemy async session factory
            max_retries: Maximum retry attempts for API/DB operations
            backoff_initial: Initial backoff delay in seconds
            publisher: Optional StatePublisher for Redis architecture
        """
        self.session_factory = session_factory
        self.max_retries = max_retries
        self.backoff_initial = backoff_initial
        self.publisher = publisher
        self._previous_oi: float | None = None
        self._previous_velocity: float | None = None

        logger.info("OpenInterestEngine initialized")

    async def fetch_current_oi(self, client) -> float:
        """
        Fetch current open interest from Binance.

        Args:
            client: Binance AsyncClient instance

        Returns:
            Current open interest value

        Raises:
            Exception: If API call fails after max retries
        """

        @async_retry(
            retries=self.max_retries,
            delay=self.backoff_initial,
            on_retry=lambda exc, attempt: logger.warning(
                f"OI fetch failed (attempt {attempt}): {exc}. Retrying..."
            ),
        )
        async def _fetch() -> float:
            try:
                # Binance API for open interest
                data = await client.get_open_interest("SOLUSDT")
                if not data or "openInterest" not in data:
                    raise ValueError("Invalid OI data from Binance")
                return float(data["openInterest"])
            except Exception as e:
                logger.error(f"Failed to fetch OI from Binance: {e}")
                raise

        return await _fetch()

    async def calculate_oi_metrics(
        self, current_oi: float, timestamp: int, price: float
    ) -> OpenInterestData:
        """
        Calculate OI metrics: delta, velocity, acceleration, divergence.

        Args:
            current_oi: Current open interest value
            timestamp: Timestamp in milliseconds
            price: Current price for divergence detection

        Returns:
            OpenInterestData with calculated metrics
        """
        # Calculate delta (change from previous OI)
        oi_delta = (
            current_oi - self._previous_oi if self._previous_oi is not None else 0.0
        )

        # Calculate velocity (rate of OI change)
        oi_velocity = (
            oi_delta / 60000 if self._previous_oi is not None else 0.0
        )  # per minute

        # Calculate acceleration (rate of change of velocity)
        oi_acceleration = None
        if self._previous_velocity is not None:
            oi_acceleration = oi_velocity - self._previous_velocity

        # Fetch rolling averages from database
        rolling_oi_5m = await self._calculate_rolling_oi(timestamp, 5 * 60 * 1000)
        rolling_oi_15m = await self._calculate_rolling_oi(timestamp, 15 * 60 * 1000)
        rolling_oi_1h = await self._calculate_rolling_oi(timestamp, 60 * 60 * 1000)

        # Detect OI divergence from price
        divergence_flag, divergence_type = await self._detect_divergence(
            current_oi, oi_delta, price, timestamp
        )

        # Update state for next call
        self._previous_oi = current_oi
        self._previous_velocity = oi_velocity

        return OpenInterestData(
            timestamp=timestamp,
            open_interest=current_oi,
            oi_delta=oi_delta,
            oi_velocity=oi_velocity,
            oi_acceleration=oi_acceleration,
            rolling_oi_5m=rolling_oi_5m,
            rolling_oi_15m=rolling_oi_15m,
            rolling_oi_1h=rolling_oi_1h,
            divergence_flag=divergence_flag,
            divergence_type=divergence_type,
        )

    async def _calculate_rolling_oi(self, current_timestamp: int, window_ms: int) -> float:
        """
        Calculate rolling average OI over specified window.

        Args:
            current_timestamp: Current timestamp in milliseconds
            window_ms: Rolling window in milliseconds

        Returns:
            Rolling average OI, or None if insufficient data
        """
        try:
            async with self.session_factory() as session:
                # Query OI records within window
                start_time = current_timestamp - window_ms
                stmt = (
                    SolOpenInterest.__table__.select()
                    .where(
                        and_(
                            SolOpenInterest.timestamp >= start_time,
                            SolOpenInterest.timestamp <= current_timestamp,
                        )
                    )
                    .order_by(desc(SolOpenInterest.timestamp))
                )

                result = await session.execute(stmt)
                rows = result.fetchall()

                if not rows:
                    return None

                # Calculate simple moving average
                total_oi = sum(row.open_interest for row in rows)
                return total_oi / len(rows)

        except Exception as e:
            logger.error(f"Failed to calculate rolling OI: {e}")
            return None

    async def _detect_divergence(
        self, current_oi: float, oi_delta: float, current_price: float, timestamp: int
    ) -> tuple[bool, str | None]:
        """
        Detect OI divergence from price movements.

        Divergence signals:
        - Price up + OI down = weak/weakening trend
        - Price down + OI up = short pressure/capitulation
        - Price flat + OI spike = compression/expansion

        Args:
            current_oi: Current open interest
            oi_delta: Change in OI
            current_price: Current price
            timestamp: Current timestamp

        Returns:
            Tuple of (divergence_flag, divergence_type)
        """
        try:
            async with self.session_factory() as session:
                # Get previous OI and price
                oi_stmt = (
                    SolOpenInterest.__table__.select()
                    .order_by(desc(SolOpenInterest.timestamp))
                    .limit(1)
                )
                oi_result = await session.execute(oi_stmt)
                prev_oi_row = oi_result.fetchone()

                price_stmt = (
                    SolOhlcv.__table__.select()
                    .where(SolOhlcv.timeframe == "1m")
                    .order_by(desc(SolOhlcv.timestamp))
                    .limit(2)
                )
                price_result = await session.execute(price_stmt)
                price_rows = price_result.fetchall()

                if not prev_oi_row or len(price_rows) < 2:
                    return False, None

                prev_oi = prev_oi_row.open_interest
                prev_price = float(price_rows[1].close)
                curr_price = float(price_rows[0].close)

                # Calculate direction
                price_up = curr_price > prev_price
                price_down = curr_price < prev_price
                oi_up = oi_delta > 0
                oi_down = oi_delta < 0

                # Detect divergence
                if price_up and oi_down:
                    return True, "BEARISH"  # Weak trend
                elif price_down and oi_up:
                    return True, "BULLISH"  # Short pressure
                elif not price_up and not price_down and oi_up:
                    return True, "NEUTRAL"  # Compression setup

                return False, None

        except Exception as e:
            logger.warning(f"Divergence detection failed: {e}")
            return False, None

    async def persist_oi_data(self, data: OpenInterestData) -> bool:
        """
        Persist open interest data to PostgreSQL.

        Uses UPSERT (ON CONFLICT) to handle duplicate timestamps.

        Args:
            data: OpenInterestData to persist

        Returns:
            True if successful, False otherwise
        """

        @async_retry(
            retries=self.max_retries,
            delay=self.backoff_initial,
            on_retry=lambda exc, attempt: logger.warning(
                f"OI persistence failed (attempt {attempt}): {exc}. Retrying..."
            ),
        )
        async def _persist() -> bool:
            try:
                from sqlalchemy import delete as sa_delete
                async with self.session_factory() as session:
                    values = dict(
                        timestamp=data.timestamp,
                        open_interest=data.open_interest,
                        oi_delta=data.oi_delta,
                        oi_velocity=data.oi_velocity,
                        oi_acceleration=data.oi_acceleration,
                        rolling_oi_5m=data.rolling_oi_5m,
                        rolling_oi_15m=data.rolling_oi_15m,
                        rolling_oi_1h=data.rolling_oi_1h,
                        divergence_flag=data.divergence_flag,
                        divergence_type=data.divergence_type,
                    )
                    await session.execute(
                        sa_delete(SolOpenInterest).where(
                            SolOpenInterest.timestamp == data.timestamp
                        )
                    )
                    await session.execute(SolOpenInterest.__table__.insert().values(**values))
                    await session.commit()

                    logger.debug(f"Persisted OI data: {data.timestamp}")
                    return True

            except Exception as e:
                logger.error(f"Failed to persist OI data: {e}")
                raise

        return await _persist()

    async def start(self, client, fetch_interval_seconds: float = 60) -> None:
        """
        Start continuous OI monitoring loop.

        Fetches OI at regular intervals, calculates metrics, and persists.

        Args:
            client: Binance AsyncClient instance
            fetch_interval_seconds: Interval between OI fetches (default 60s)
        """
        logger.info(
            f"Starting OpenInterestEngine with {fetch_interval_seconds}s interval"
        )

        try:
            while True:
                try:
                    current_timestamp = int(asyncio.get_event_loop().time() * 1000)
                    current_price = 0.0  # Would be fetched from latest candle

                    # Fetch current OI
                    current_oi = await self.fetch_current_oi(client)

                    # Calculate metrics
                    oi_data = await self.calculate_oi_metrics(
                        current_oi, current_timestamp, current_price
                    )

                    # Persist to database
                    await self.persist_oi_data(oi_data)

                    # Phase X: Push to Redis State Architecture
                    if self.publisher:
                        try:
                            redis_data = {
                                "c1_delta": oi_data.oi_delta,
                                "trend_20": oi_data.oi_velocity or 0.0,
                            }
                            await self.publisher.publish_oi(redis_data)
                        except Exception as redis_e:
                            logger.warning(f"Failed to publish OI to Redis: {redis_e}")

                    logger.info(
                        f"OI: {oi_data.open_interest:.0f} | "
                        f"Delta: {oi_data.oi_delta:.0f} | "
                        f"Divergence: {oi_data.divergence_flag}"
                    )

                    # Wait for next fetch
                    await asyncio.sleep(fetch_interval_seconds)

                except asyncio.CancelledError:
                    logger.info("OpenInterestEngine cancelled")
                    break
                except Exception as e:
                    logger.error(f"Error in OI loop: {e}")
                    await asyncio.sleep(fetch_interval_seconds)

        except Exception as e:
            logger.error(f"Fatal error in OpenInterestEngine: {e}")
            raise
