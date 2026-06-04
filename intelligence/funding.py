"""
Funding Rate Intelligence Engine for SOLUSDT Binance Futures.

Analyzes funding rates, detects extreme funding zones, and identifies
squeeze opportunities when extreme funding combines with high open interest.

Funding rates represent the cost of carrying positions:
- Positive funding: Long holders pay shorts (bullish market)
- Negative funding: Shorts pay longs (bearish market)
- Extreme funding: Potential reversal signal (overleveraged market)

Key signals:
- Extreme positive funding + high OI = long squeeze (potential drop)
- Extreme negative funding + high OI = short squeeze (potential spike)
- Funding momentum changes = shift in market sentiment

This module:
1. Fetches funding rate and historical data from Binance
2. Calculates delta, momentum, historical percentile
3. Detects extreme zones (top/bottom percentiles)
4. Identifies squeeze zones (extreme funding + high OI)
5. Maintains rolling averages for trend analysis
6. Persists to PostgreSQL with full retry/validation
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
from database.models import SolFunding, SolOpenInterest
from utils.logging import configure_logging
from utils.retry import async_retry

logger = logging.getLogger(__name__)

# Historical funding rate percentiles for extreme zone detection
POSITIVE_EXTREME_THRESHOLD = 75  # 75th percentile
NEGATIVE_EXTREME_THRESHOLD = 25  # 25th percentile


@dataclass
class FundingData:
    """Container for funding rate metrics."""

    timestamp: int  # milliseconds
    funding_rate: float  # Current 8-hour funding rate
    funding_delta: float | None = None
    funding_momentum: float | None = None
    funding_percentile: float | None = None
    extreme_zone: str | None = None  # 'POSITIVE_EXTREME' | 'NEGATIVE_EXTREME' | 'NEUTRAL'
    rolling_funding_8h: float | None = None
    rolling_funding_24h: float | None = None
    squeeze_indicator: bool = False

    def __post_init__(self) -> None:
        """Validate data integrity."""
        if self.timestamp <= 0:
            raise ValueError(f"Invalid timestamp: {self.timestamp}")
        if self.funding_percentile is not None and not (0 <= self.funding_percentile <= 100):
            raise ValueError(f"Percentile must be 0-100: {self.funding_percentile}")


class FundingEngine:
    """
    Funding rate analysis engine for SOLUSDT perpetual futures.

    Tracks funding rate trends, identifies extreme zones, and detects
    squeeze opportunities when combined with open interest data.

    Architecture:
    - Async-first design for market data
    - Historical percentile calculation (rolling window)
    - Squeeze detection with OI confirmation
    - Exponential backoff retry for API/DB failures
    - PostgreSQL UPSERT for deduplication
    """

    def __init__(
        self,
        session_factory: sessionmaker[AsyncSession],
        max_retries: int = MAX_RETRY_ATTEMPTS,
        backoff_initial: float = RETRY_BACKOFF_SECONDS,
    ) -> None:
        """
        Initialize Funding Engine.

        Args:
            session_factory: SQLAlchemy async session factory
            max_retries: Maximum retry attempts for API/DB operations
            backoff_initial: Initial backoff delay in seconds
        """
        self.session_factory = session_factory
        self.max_retries = max_retries
        self.backoff_initial = backoff_initial
        self._previous_funding: float | None = None

        logger.info("FundingEngine initialized")

    async def fetch_funding_rate(self, client) -> tuple[float, int]:
        """
        Fetch current funding rate from Binance.

        Args:
            client: Binance AsyncClient instance

        Returns:
            Tuple of (funding_rate, funding_time)

        Raises:
            Exception: If API call fails after max retries
        """

        @async_retry(
            retries=self.max_retries,
            delay=self.backoff_initial,
            on_retry=lambda exc, attempt: logger.warning(
                f"Funding fetch failed (attempt {attempt}): {exc}. Retrying..."
            ),
        )
        async def _fetch() -> tuple[float, int]:
            try:
                # Binance API for current funding rate
                data = await client.get_funding_rate(symbol="SOLUSDT")
                if not data or "fundingRate" not in data or "fundingTime" not in data:
                    raise ValueError("Invalid funding data from Binance")

                funding_rate = float(data["fundingRate"])
                funding_time = int(data["fundingTime"])
                return funding_rate, funding_time

            except Exception as e:
                logger.error(f"Failed to fetch funding rate: {e}")
                raise

        return await _fetch()

    async def calculate_funding_metrics(
        self, current_funding: float, timestamp: int
    ) -> FundingData:
        """
        Calculate funding metrics: delta, momentum, percentile, extreme zone.

        Args:
            current_funding: Current funding rate
            timestamp: Timestamp in milliseconds

        Returns:
            FundingData with calculated metrics
        """
        # Calculate delta (change from previous)
        funding_delta = (
            current_funding - self._previous_funding
            if self._previous_funding is not None
            else 0.0
        )

        # Calculate momentum (rate of change)
        funding_momentum = funding_delta / 60 if self._previous_funding is not None else 0.0

        # Calculate rolling averages
        rolling_funding_8h = await self._calculate_rolling_funding(timestamp, 8 * 60 * 60 * 1000)
        rolling_funding_24h = await self._calculate_rolling_funding(timestamp, 24 * 60 * 60 * 1000)

        # Calculate historical percentile
        funding_percentile = await self._calculate_percentile(current_funding, timestamp)

        # Determine extreme zone
        extreme_zone = self._determine_extreme_zone(funding_percentile)

        # Detect squeeze (extreme funding + high OI)
        squeeze_indicator = await self._detect_squeeze(current_funding, timestamp)

        # Update state
        self._previous_funding = current_funding

        return FundingData(
            timestamp=timestamp,
            funding_rate=current_funding,
            funding_delta=funding_delta,
            funding_momentum=funding_momentum,
            funding_percentile=funding_percentile,
            extreme_zone=extreme_zone,
            rolling_funding_8h=rolling_funding_8h,
            rolling_funding_24h=rolling_funding_24h,
            squeeze_indicator=squeeze_indicator,
        )

    async def _calculate_rolling_funding(
        self, current_timestamp: int, window_ms: int
    ) -> float | None:
        """
        Calculate rolling average funding rate over specified window.

        Args:
            current_timestamp: Current timestamp in milliseconds
            window_ms: Rolling window in milliseconds

        Returns:
            Rolling average funding rate, or None if insufficient data
        """
        try:
            async with self.session_factory() as session:
                start_time = current_timestamp - window_ms
                stmt = (
                    SolFunding.__table__.select()
                    .where(
                        and_(
                            SolFunding.timestamp >= start_time,
                            SolFunding.timestamp <= current_timestamp,
                        )
                    )
                    .order_by(desc(SolFunding.timestamp))
                )

                result = await session.execute(stmt)
                rows = result.fetchall()

                if not rows:
                    return None

                total_funding = sum(row.funding_rate for row in rows)
                return total_funding / len(rows)

        except Exception as e:
            logger.error(f"Failed to calculate rolling funding: {e}")
            return None

    async def _calculate_percentile(self, current_funding: float, timestamp: int) -> float | None:
        """
        Calculate percentile of current funding rate in historical distribution.

        Uses 30-day rolling window of funding data.

        Args:
            current_funding: Current funding rate
            timestamp: Current timestamp in milliseconds

        Returns:
            Percentile value (0-100), or None if insufficient data
        """
        try:
            async with self.session_factory() as session:
                # Get all funding data from last 30 days
                start_time = timestamp - (30 * 24 * 60 * 60 * 1000)
                stmt = (
                    SolFunding.__table__.select()
                    .where(SolFunding.timestamp >= start_time)
                    .order_by(SolFunding.timestamp)
                )

                result = await session.execute(stmt)
                rows = result.fetchall()

                if len(rows) < 100:  # Need minimum data points
                    return None

                funding_rates = sorted([row.funding_rate for row in rows])
                position = sum(1 for fr in funding_rates if fr <= current_funding)
                percentile = (position / len(funding_rates)) * 100

                return percentile

        except Exception as e:
            logger.error(f"Failed to calculate percentile: {e}")
            return None

    def _determine_extreme_zone(self, funding_percentile: float | None) -> str | None:
        """
        Determine if funding rate is in extreme zone.

        Args:
            funding_percentile: Historical percentile (0-100)

        Returns:
            'POSITIVE_EXTREME' | 'NEGATIVE_EXTREME' | 'NEUTRAL' | None
        """
        if funding_percentile is None:
            return None

        if funding_percentile >= POSITIVE_EXTREME_THRESHOLD:
            return "POSITIVE_EXTREME"
        elif funding_percentile <= NEGATIVE_EXTREME_THRESHOLD:
            return "NEGATIVE_EXTREME"
        else:
            return "NEUTRAL"

    async def _detect_squeeze(self, current_funding: float, timestamp: int) -> bool:
        """
        Detect squeeze zone: extreme funding + high OI.

        Squeeze signal = extreme funding rate combined with high open interest.
        Indicates overleveraged market likely to experience sharp reversal.

        Args:
            current_funding: Current funding rate
            timestamp: Current timestamp

        Returns:
            True if squeeze detected, False otherwise
        """
        try:
            # Check if funding is in extreme zone
            if abs(current_funding) < 0.001:  # Not extreme
                return False

            async with self.session_factory() as session:
                # Get latest OI data
                oi_stmt = (
                    SolOpenInterest.__table__.select()
                    .order_by(desc(SolOpenInterest.timestamp))
                    .limit(1)
                )
                oi_result = await session.execute(oi_stmt)
                oi_row = oi_result.fetchone()

                if not oi_row:
                    return False

                # High OI threshold (configurable)
                HIGH_OI_THRESHOLD = 50_000_000  # Adjust based on market conditions
                oi_high = oi_row.open_interest > HIGH_OI_THRESHOLD

                return oi_high and abs(current_funding) > 0.002

        except Exception as e:
            logger.warning(f"Squeeze detection failed: {e}")
            return False

    async def persist_funding_data(self, data: FundingData) -> bool:
        """
        Persist funding data to PostgreSQL.

        Uses UPSERT to handle duplicate timestamps.

        Args:
            data: FundingData to persist

        Returns:
            True if successful, False otherwise
        """

        @async_retry(
            retries=self.max_retries,
            delay=self.backoff_initial,
            on_retry=lambda exc, attempt: logger.warning(
                f"Funding persistence failed (attempt {attempt}): {exc}. Retrying..."
            ),
        )
        async def _persist() -> bool:
            from sqlalchemy import delete as sa_delete
            try:
                async with self.session_factory() as session:
                    values_dict = dict(
                        timestamp=data.timestamp,
                        funding_rate=data.funding_rate,
                        funding_delta=data.funding_delta,
                        funding_momentum=data.funding_momentum,
                        funding_percentile=data.funding_percentile,
                        extreme_zone=data.extreme_zone,
                        rolling_funding_8h=data.rolling_funding_8h,
                        rolling_funding_24h=data.rolling_funding_24h,
                        squeeze_indicator=data.squeeze_indicator,
                    )

                    await session.execute(
                        sa_delete(SolFunding).where(SolFunding.timestamp == data.timestamp)
                    )
                    await session.execute(SolFunding.__table__.insert().values(**values_dict))
                    await session.commit()

                    logger.debug(f"Persisted funding data: {data.timestamp}")
                    return True

            except Exception as e:
                logger.error(f"Failed to persist funding data: {e}")
                raise

        return await _persist()

    async def start(self, client, fetch_interval_seconds: float = 300) -> None:
        """
        Start continuous funding rate monitoring loop.

        Binance funding rates update every 8 hours, but we can poll more
        frequently to capture changes immediately after updates.

        Args:
            client: Binance AsyncClient instance
            fetch_interval_seconds: Interval between funding fetches (default 300s = 5m)
        """
        logger.info(
            f"Starting FundingEngine with {fetch_interval_seconds}s interval"
        )

        try:
            while True:
                try:
                    # Fetch funding rate
                    current_funding, funding_time = await self.fetch_funding_rate(client)

                    # Calculate metrics
                    funding_data = await self.calculate_funding_metrics(
                        current_funding, funding_time
                    )

                    # Persist to database
                    await self.persist_funding_data(funding_data)

                    zone_str = funding_data.extreme_zone or "NEUTRAL"
                    squeeze_str = "SQUEEZE" if funding_data.squeeze_indicator else "NORMAL"

                    logger.info(
                        f"Funding: {current_funding:.6f} ({zone_str}) | "
                        f"Percentile: {funding_data.funding_percentile:.1f}% | {squeeze_str}"
                    )

                    # Wait for next fetch
                    await asyncio.sleep(fetch_interval_seconds)

                except asyncio.CancelledError:
                    logger.info("FundingEngine cancelled")
                    break
                except Exception as e:
                    logger.error(f"Error in funding loop: {e}")
                    await asyncio.sleep(fetch_interval_seconds)

        except Exception as e:
            logger.error(f"Fatal error in FundingEngine: {e}")
            raise
