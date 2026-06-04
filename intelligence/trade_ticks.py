"""
Trade Ticks Engine for SOLUSDT Binance Futures.

Captures individual trade ticks from Binance Futures websocket stream.
Each trade tick represents an atomic transaction with price, quantity,
and aggressor information.

Trade data enables:
- Cumulative Volume Delta (CVD) calculation
- Footprint analysis
- Aggressive order flow detection
- Market microstructure analysis
- Volume profile reconstruction

This module:
1. Connects to Binance trade websocket stream (@aggTrade)
2. Captures price, quantity, timestamp, aggressor information
3. Deduplicates using Binance trade ID
4. Validates trade data
5. Batch inserts to PostgreSQL for efficiency
6. Implements reconnection and retry logic
7. Logs all errors and recoveries
"""
from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import dataclass
from typing import Optional

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker
import websockets

from config import (
    SYMBOL,
    WEBSOCKET_RECONNECT_DELAY,
    WEBSOCKET_PING_INTERVAL,
    WEBSOCKET_HEARTBEAT_INTERVAL,
    RETRY_BACKOFF_SECONDS,
    MAX_RETRY_ATTEMPTS,
)
from database.models import SolTradeTick
from utils.logging import configure_logging
from utils.retry import async_retry

logger = logging.getLogger(__name__)

# Binance websocket URLs
BINANCE_FUTURES_WS = "wss://fstream.binance.com/ws"
TRADE_STREAM = f"{SYMBOL.lower()}@aggTrade"


@dataclass
class TradeTick:
    """Container for individual trade tick data."""

    timestamp: int  # milliseconds
    trade_id: int
    price: float
    quantity: float
    quote_value: float
    is_buyer_aggressor: bool
    is_seller_aggressor: bool

    def __post_init__(self) -> None:
        """Validate trade data integrity."""
        if self.timestamp <= 0:
            raise ValueError(f"Invalid timestamp: {self.timestamp}")
        if self.price <= 0:
            raise ValueError(f"Invalid price: {self.price}")
        if self.quantity <= 0:
            raise ValueError(f"Invalid quantity: {self.quantity}")
        if self.quote_value <= 0:
            raise ValueError(f"Invalid quote value: {self.quote_value}")
        if not isinstance(self.is_buyer_aggressor, bool):
            raise ValueError("is_buyer_aggressor must be boolean")
        if not isinstance(self.is_seller_aggressor, bool):
            raise ValueError("is_seller_aggressor must be boolean")


class TradeTicksEngine:
    """
    Trade ticks engine for SOLUSDT perpetual futures.

    Streams individual trades from Binance websocket, validates,
    deduplicates, and persists in batches to PostgreSQL.

    Architecture:
    - Websocket streaming for real-time trades
    - Heartbeat monitoring for connection health
    - Automatic reconnection with backoff
    - Batch inserts (configurable size) for efficiency
    - Trade ID deduplication prevents duplicates
    - Exponential backoff for transient failures
    """

    def __init__(
        self,
        session_factory: sessionmaker[AsyncSession],
        batch_size: int = 100,
        max_retries: int = MAX_RETRY_ATTEMPTS,
        backoff_initial: float = RETRY_BACKOFF_SECONDS,
    ) -> None:
        """
        Initialize Trade Ticks Engine.

        Args:
            session_factory: SQLAlchemy async session factory
            batch_size: Number of trades to batch before inserting
            max_retries: Maximum retry attempts for failed operations
            backoff_initial: Initial backoff delay in seconds
        """
        self.session_factory = session_factory
        self.batch_size = batch_size
        self.max_retries = max_retries
        self.backoff_initial = backoff_initial

        self._trade_buffer: list[TradeTick] = []
        self._websocket = None
        self._last_heartbeat: float = 0.0
        self._connection_active = False

        logger.info(f"TradeTicksEngine initialized (batch_size={batch_size})")

    async def _build_stream_url(self) -> str:
        """Build websocket connection URL for trade stream."""
        return f"{BINANCE_FUTURES_WS}/{TRADE_STREAM}"

    async def _process_trade_message(self, message: dict) -> Optional[TradeTick]:
        """
        Process raw trade message from websocket.

        Args:
            message: Raw message dict from websocket

        Returns:
            TradeTick if valid, None if message is invalid

        Raises:
            ValueError: If required fields are missing
        """
        try:
            # Validate required fields
            required_fields = {"E", "a", "p", "q", "m"}
            if not all(field in message for field in required_fields):
                missing = required_fields - set(message.keys())
                logger.warning(f"Missing fields in trade message: {missing}")
                return None

            # Extract data
            timestamp = int(message["E"])  # Event time in ms
            trade_id = int(message["a"])  # Aggregate trade ID
            price = float(message["p"])  # Price
            quantity = float(message["q"])  # Quantity
            is_buyer_aggressor = message["m"] is False  # m=True means seller is aggressor

            # Calculate quote value
            quote_value = price * quantity

            # Create trade tick
            trade = TradeTick(
                timestamp=timestamp,
                trade_id=trade_id,
                price=price,
                quantity=quantity,
                quote_value=quote_value,
                is_buyer_aggressor=is_buyer_aggressor,
                is_seller_aggressor=not is_buyer_aggressor,
            )

            return trade

        except (KeyError, ValueError, TypeError) as e:
            logger.error(f"Failed to process trade message: {e}")
            return None

    async def _persist_trade_batch(self, trades: list[TradeTick]) -> bool:
        """
        Persist batch of trades to PostgreSQL.

        Uses INSERT ... ON CONFLICT DO NOTHING to deduplicate by trade_id.

        Args:
            trades: List of TradeTick objects to persist

        Returns:
            True if successful, False otherwise
        """
        if not trades:
            return True

        @async_retry(
            retries=self.max_retries,
            delay=self.backoff_initial,
            on_retry=lambda exc, attempt: logger.warning(
                f"Trade batch persistence failed (attempt {attempt}): {exc}. Retrying..."
            ),
        )
        async def _persist() -> bool:
            try:
                async with self.session_factory() as session:
                    # Build batch insert with deduplication
                    stmt = (
                        SolTradeTick.__table__.insert()
                        .values(
                            [
                                {
                                    "timestamp": trade.timestamp,
                                    "trade_id": trade.trade_id,
                                    "price": trade.price,
                                    "quantity": trade.quantity,
                                    "quote_value": trade.quote_value,
                                    "is_buyer_aggressor": trade.is_buyer_aggressor,
                                    "is_seller_aggressor": trade.is_seller_aggressor,
                                }
                                for trade in trades
                            ]
                        )
                        .on_conflict_do_nothing(index_elements=["trade_id"])
                    )

                    result = await session.execute(stmt)
                    await session.commit()

                    inserted = result.rowcount if hasattr(result, "rowcount") else len(trades)
                    logger.debug(
                        f"Persisted {inserted} trades (batch size: {len(trades)})"
                    )
                    return True

            except Exception as e:
                logger.error(f"Failed to persist trade batch: {e}")
                raise

        return await _persist()

    async def _heartbeat_monitor(self) -> None:
        """
        Monitor websocket connection health.

        Checks for message freshness (heartbeat). If no messages received
        within WEBSOCKET_HEARTBEAT_INTERVAL, triggers reconnection.

        Runs concurrently with websocket read loop.
        """
        import time

        while self._connection_active:
            try:
                current_time = time.time() * 1000
                time_since_message = current_time - self._last_heartbeat

                if time_since_message > WEBSOCKET_HEARTBEAT_INTERVAL * 1000:
                    logger.warning(
                        f"Heartbeat timeout: {time_since_message:.0f}ms without message. "
                        "Reconnecting..."
                    )
                    self._connection_active = False
                    break

                await asyncio.sleep(WEBSOCKET_PING_INTERVAL)

            except Exception as e:
                logger.error(f"Heartbeat monitor error: {e}")
                break

    async def _flush_buffer(self, force: bool = False) -> None:
        """
        Flush trade buffer to database.

        Args:
            force: If True, flush regardless of buffer size
        """
        if len(self._trade_buffer) >= self.batch_size or force:
            if self._trade_buffer:
                await self._persist_trade_batch(self._trade_buffer)
                self._trade_buffer.clear()

    async def connect_and_stream(self) -> None:
        """
        Connect to Binance websocket and stream trades.

        Implements:
        - Automatic reconnection with exponential backoff
        - Heartbeat monitoring for connection health
        - Buffer flushing on disconnect
        - Graceful error handling and logging
        """
        reconnect_delay = self.backoff_initial
        max_backoff = WEBSOCKET_RECONNECT_DELAY * 8  # Max 8x backoff

        while True:
            try:
                stream_url = await self._build_stream_url()
                logger.info(f"Connecting to trade stream: {stream_url}")

                async with websockets.connect(stream_url) as websocket:
                    self._websocket = websocket
                    self._connection_active = True
                    self._last_heartbeat = __import__('time').time() * 1000  # Reset on connect
                    reconnect_delay = self.backoff_initial
                    logger.info("Trade stream connected")

                    # Start heartbeat monitor
                    heartbeat_task = asyncio.create_task(self._heartbeat_monitor())

                    try:
                        while self._connection_active:
                            try:
                                # Receive and process message
                                message_str = await asyncio.wait_for(
                                    websocket.recv(), timeout=WEBSOCKET_HEARTBEAT_INTERVAL + 5
                                )
                                message = json.loads(message_str)

                                import time
                                self._last_heartbeat = time.time() * 1000

                                # Process trade
                                trade = await self._process_trade_message(message)
                                if trade:
                                    self._trade_buffer.append(trade)
                                    await self._flush_buffer()

                            except asyncio.TimeoutError:
                                logger.warning("Websocket read timeout, reconnecting...")
                                self._connection_active = False
                                break

                    finally:
                        # Cleanup
                        self._connection_active = False
                        heartbeat_task.cancel()
                        await self._flush_buffer(force=True)
                        logger.info("Trade stream disconnected")

            except Exception as e:
                logger.error(f"Trade stream error: {e}")
                self._connection_active = False

                # Flush any pending trades
                await self._flush_buffer(force=True)

                # Exponential backoff before reconnect
                logger.info(
                    f"Reconnecting in {reconnect_delay:.1f}s (attempt "
                    f"{int(reconnect_delay / self.backoff_initial)} of {self.max_retries})..."
                )
                await asyncio.sleep(reconnect_delay)
                reconnect_delay = min(reconnect_delay * 2, max_backoff)

    async def start(self) -> None:
        """
        Start the trade ticks engine.

        Connects to websocket stream and continuously processes trades.
        """
        logger.info("Starting TradeTicksEngine")

        try:
            await self.connect_and_stream()
        except Exception as e:
            logger.error(f"Fatal error in TradeTicksEngine: {e}")
            raise

    async def stop(self) -> None:
        """Stop the trade ticks engine and cleanup."""
        logger.info("Stopping TradeTicksEngine")
        self._connection_active = False

        # Flush remaining trades
        await self._flush_buffer(force=True)

        if self._websocket:
            await self._websocket.close()
