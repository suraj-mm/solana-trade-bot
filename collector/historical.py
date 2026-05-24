"""
Historical OHLCV data collector from Binance Futures REST API.

Bootstraps initial data by fetching all historical candles for configured
timeframes with automatic pagination, rate-limit handling, and retry logic.

Handles the 1000-candle API limit through pagination and recovery from
transient failures.

Example:
    collector = HistoricalCollector()
    await collector.bootstrap()  # Fetch all timeframes
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from typing import Any

from binance import AsyncClient
from binance.error import ClientError

from config import (
    BINANCE_API_KEY,
    BINANCE_API_SECRET,
    HISTORICAL_LOOKBACK_DAYS,
    MAX_HISTORICAL_LIMIT,
    MAX_RETRY_ATTEMPTS,
    RETRY_BACKOFF_SECONDS,
    SYMBOL,
    TIMEFRAMES,
)
from database.repository import insert_ohlcv
from utils.retry import retry_with_backoff

logger = logging.getLogger(__name__)


class HistoricalCollector:
    """Fetches historical market data from Binance Futures."""

    def __init__(
        self,
        symbol: str = SYMBOL,
        timeframes: list[str] | None = None,
        lookback_days: int = HISTORICAL_LOOKBACK_DAYS,
    ) -> None:
        """
        Initialize the historical data collector.

        Args:
            symbol: Trading pair (default: SOLUSDT)
            timeframes: List of intervals to collect (default: from config)
            lookback_days: Number of days to fetch backwards (default: 365)
        """
        self.symbol = symbol
        self.timeframes = timeframes or TIMEFRAMES
        self.lookback_days = lookback_days
        self.total_fetched = 0

    async def _normalize_klines(
        self,
        raw_klines: list[list[Any]],
        timeframe: str,
    ) -> list[dict[str, Any]]:
        """
        Convert raw Binance kline response to normalized OHLCV records.

        Binance Futures kline response (index):
            0: Open time (ms)
            1: Open price
            2: High price
            3: Low price
            4: Close price
            5: Base asset volume (SOL)
            6: Close time (ms)
            7: Quote asset volume (USDT)
            8: Trade count
            9: Taker buy base asset volume
            10: Taker buy quote asset volume
            11: Unused

        Args:
            raw_klines: Raw API response from Binance
            timeframe: Kline interval string

        Returns:
            List of normalized record dicts
        """
        records: list[dict[str, Any]] = []
        for entry in raw_klines:
            try:
                record = {
                    "timestamp": int(entry[0]),
                    "timeframe": timeframe,
                    "open": float(entry[1]),
                    "high": float(entry[2]),
                    "low": float(entry[3]),
                    "close": float(entry[4]),
                    "volume": float(entry[5]),
                    "trade_count": int(entry[8]),
                    "quote_asset_volume": float(entry[7]),
                    "taker_buy_base": float(entry[9]),
                    "taker_buy_quote": float(entry[10]),
                }
                records.append(record)
            except (IndexError, ValueError, TypeError) as exc:
                logger.error("Failed to normalize kline entry: %s. Error: %s", entry, exc)
                continue

        return records

    async def _fetch_page(
        self,
        client: AsyncClient,
        interval: str,
        start_ts: int | None = None,
        end_ts: int | None = None,
    ) -> list[list[Any]]:
        """
        Fetch a single page of historical klines from Binance.

        Implements retry logic with exponential backoff for rate-limit and
        transient failures.

        Args:
            client: Async Binance client
            interval: Kline interval (e.g., '1m')
            start_ts: Start time in milliseconds
            end_ts: End time in milliseconds

        Returns:
            Raw kline data from API

        Raises:
            ClientError: If API error persists after retries
        """

        async def _fetch() -> list[list[Any]]:
            return await client.futures_klines(
                symbol=self.symbol,
                interval=interval,
                startTime=start_ts,
                endTime=end_ts,
                limit=MAX_HISTORICAL_LIMIT,
            )

        try:
            return await retry_with_backoff(
                _fetch,
                max_attempts=MAX_RETRY_ATTEMPTS,
                backoff_seconds=RETRY_BACKOFF_SECONDS,
                on_retry=lambda attempt, exc: logger.warning(
                    "Retry %d/%d for %s: %s", attempt, MAX_RETRY_ATTEMPTS, interval, exc
                ),
            )
        except Exception as exc:
            logger.error("Failed to fetch page for %s after retries: %s", interval, exc, exc_info=True)
            raise

    async def fetch_historical_range(
        self,
        timeframe: str,
        start_ts: int | None = None,
        end_ts: int | None = None,
    ) -> list[dict[str, Any]]:
        """
        Fetch all historical candles for a timeframe with pagination.

        Handles the 1000-candle API limit by iterating through pages until
        all data is retrieved.

        Args:
            timeframe: Kline interval (e.g., '1m', '1h')
            start_ts: Start timestamp in ms (default: now - lookback_days)
            end_ts: End timestamp in ms (default: now)

        Returns:
            List of normalized OHLCV records
        """
        if start_ts is None:
            # Default: fetch from lookback_days ago
            start_ts = int(datetime.now(timezone.utc).timestamp() * 1000) - self.lookback_days * 24 * 60 * 60 * 1000

        raw_records: list[dict[str, Any]] = []

        async with AsyncClient.create(BINANCE_API_KEY, BINANCE_API_SECRET) as client:
            next_start = start_ts
            page_count = 0

            while True:
                page = await self._fetch_page(client, timeframe, start_ts=next_start, end_ts=end_ts)

                if not page:
                    logger.info("Reached end of data for %s at %d", timeframe, next_start)
                    break

                records = await self._normalize_klines(page, timeframe)
                raw_records.extend(records)
                page_count += 1

                logger.info(
                    "Fetched page %d for %s: %d candles (ts: %d)",
                    page_count,
                    timeframe,
                    len(page),
                    next_start,
                )

                # If we got fewer candles than limit, this is the last page
                if len(page) < MAX_HISTORICAL_LIMIT:
                    break

                # Move to next page (start from last candle's timestamp + 1)
                next_start = page[-1][0] + 1

                # Rate limit: small delay between pages
                await asyncio.sleep(0.5)

        self.total_fetched += len(raw_records)
        logger.info("Completed historical fetch for %s: %d total candles", timeframe, len(raw_records))
        return raw_records

    async def bootstrap(self) -> None:
        """
        Bootstrap all configured timeframes with historical data.

        Fetches data for all timeframes sequentially and persists to database.
        Designed for initial setup; runs independently of live streaming.
        """
        logger.info("Starting historical bootstrap for %s with %d timeframes", self.symbol, len(self.timeframes))

        for timeframe in self.timeframes:
            try:
                logger.info("Fetching historical data for %s...", timeframe)
                records = await self.fetch_historical_range(timeframe)

                if records:
                    inserted = insert_ohlcv(records)
                    logger.info("Historical bootstrap for %s: inserted/updated %d records", timeframe, inserted)
                else:
                    logger.warning("No historical data found for %s", timeframe)

            except Exception as exc:
                logger.error("Failed to bootstrap %s: %s", timeframe, exc, exc_info=True)
                # Continue with next timeframe on error
                continue

        logger.info("Historical bootstrap complete. Total fetched: %d candles", self.total_fetched)

