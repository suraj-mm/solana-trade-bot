"""
Orderbook Intelligence Engine for SOLUSDT Binance Futures.

Analyzes orderbook depth snapshots to detect:
- Bid/ask imbalance and pressure
- Wall persistence (large orders)
- Liquidity pulls (sudden order removals)
- Spoofed orders (large orders removed without execution)

Key patterns:
- High bid pressure + large bid wall = potential bounce
- High ask pressure + large ask wall = potential reversal
- Sudden liquidity pull = manipulation signal
- Order appears and disappears = spoof detection

This module:
1. Connects to Binance depth websocket stream (@depth20)
2. Captures 20-50 level orderbook snapshots
3. Analyzes bid/ask pressure, imbalance ratio
4. Detects wall persistence and liquidity pulls
5. Identifies potential spoof activity
6. Persists snapshots and intelligence metrics
7. Implements reconnection and error handling
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
from dataclasses import dataclass
from typing import Optional

from sqlalchemy import desc, and_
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
from database.models import SolOrderbook, SolOrderbookSnapshot
from utils.logging import configure_logging
from utils.retry import async_retry
from state_manager.state_publisher import StatePublisher

logger = logging.getLogger(__name__)

# Binance websocket configuration
BINANCE_FUTURES_WS = "wss://fstream.binance.com/ws"
DEPTH_STREAM = f"{SYMBOL.lower()}@depth20@500ms"

# Orderbook analysis thresholds
LARGE_ORDER_THRESHOLD_PERCENTILE = 75  # Orders above 75th percentile are "walls"
SPOOF_CONFIDENCE_THRESHOLD = 70  # Confidence level needed to flag as spoof
WALL_PERSISTENCE_SECONDS = 5  # Minimum time for wall detection


@dataclass
class OrderbookLevel:
    """Single level in orderbook (bid or ask)."""

    price: float
    quantity: float

    @classmethod
    def from_list(cls, data: list) -> OrderbookLevel:
        """Create from [price, quantity] list from Binance."""
        return cls(price=float(data[0]), quantity=float(data[1]))


@dataclass
class OrderbookSnapshot:
    """Complete orderbook snapshot."""

    timestamp: int  # milliseconds
    bid_levels: list[OrderbookLevel]
    ask_levels: list[OrderbookLevel]

    def __post_init__(self) -> None:
        """Validate snapshot."""
        if self.timestamp <= 0:
            raise ValueError(f"Invalid timestamp: {self.timestamp}")
        if not self.bid_levels or not self.ask_levels:
            raise ValueError("Snapshot must contain bid and ask levels")


@dataclass
class OrderbookMetrics:
    """Calculated orderbook metrics."""

    timestamp: int
    bid_pressure: float
    ask_pressure: float
    imbalance_ratio: float
    bid_wall_count: int
    ask_wall_count: int
    wall_persistence: float
    liquidity_pull_count: int
    liquidity_pull_volume: float
    spoof_flag: bool
    spoof_confidence: float


class OrderbookEngine:
    """
    Orderbook intelligence engine for SOLUSDT futures.

    Streams 20-level orderbook snapshots, analyzes imbalance and walls,
    detects spoofing activity, and monitors liquidity patterns.

    Architecture:
    - 500ms orderbook snapshots for high-frequency analysis
    - Real-time bid/ask pressure calculation
    - Wall detection and persistence monitoring
    - Liquidity pull detection (sudden large order removals)
    - Spoof detection (orders that appear and disappear)
    - Websocket auto-reconnect with backoff
    """

    def __init__(
        self,
        session_factory: sessionmaker[AsyncSession],
        max_retries: int = MAX_RETRY_ATTEMPTS,
        backoff_initial: float = RETRY_BACKOFF_SECONDS,
        publisher: StatePublisher | None = None,
    ) -> None:
        """
        Initialize Orderbook Engine.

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

        self._websocket = None
        self._connection_active = False
        self._last_heartbeat: float = 0
        self._previous_snapshot: Optional[OrderbookSnapshot] = None
        self._bid_wall_timestamp: Optional[float] = None
        self._ask_wall_timestamp: Optional[float] = None

        logger.info("OrderbookEngine initialized")

    async def _build_stream_url(self) -> str:
        """Build websocket connection URL for depth stream."""
        return f"{BINANCE_FUTURES_WS}/{DEPTH_STREAM}"

    async def _process_depth_message(self, message: dict) -> Optional[OrderbookSnapshot]:
        """
        Process raw depth message from websocket.

        Args:
            message: Raw message dict from websocket

        Returns:
            OrderbookSnapshot if valid, None if invalid
        """
        try:
            if "b" not in message or "a" not in message:
                logger.warning("Missing bids/asks in depth message")
                return None

            timestamp = int(message.get("E", int(time.time() * 1000)))

            bid_levels = [OrderbookLevel.from_list(b) for b in message["b"]]
            ask_levels = [OrderbookLevel.from_list(a) for a in message["a"]]

            snapshot = OrderbookSnapshot(
                timestamp=timestamp,
                bid_levels=bid_levels,
                ask_levels=ask_levels,
            )

            return snapshot

        except Exception as e:
            logger.error(f"Failed to process depth message: {e}")
            return None

    async def _calculate_metrics(self, snapshot: OrderbookSnapshot) -> OrderbookMetrics:
        """
        Calculate orderbook metrics from snapshot.

        Args:
            snapshot: OrderbookSnapshot to analyze

        Returns:
            OrderbookMetrics with calculated values
        """
        # Calculate total bid/ask quantity
        total_bid_qty = sum(level.quantity for level in snapshot.bid_levels)
        total_ask_qty = sum(level.quantity for level in snapshot.ask_levels)
        total_qty = total_bid_qty + total_ask_qty

        # Bid/ask pressure
        bid_pressure = (total_bid_qty / total_qty * 100) if total_qty > 0 else 50.0
        ask_pressure = (total_ask_qty / total_qty * 100) if total_qty > 0 else 50.0

        # Imbalance ratio (bid / (bid + ask))
        imbalance_ratio = (
            total_bid_qty / total_qty if total_qty > 0 else 0.5
        )

        # Detect walls (large orders)
        bid_wall_count, bid_quantities = self._detect_walls(snapshot.bid_levels)
        ask_wall_count, ask_quantities = self._detect_walls(snapshot.ask_levels)

        # Monitor wall persistence
        current_time = time.time()
        wall_persistence = 0.0

        if bid_wall_count > 0:
            if self._bid_wall_timestamp is None:
                self._bid_wall_timestamp = current_time
            wall_persistence = max(
                wall_persistence, current_time - self._bid_wall_timestamp
            )
        else:
            self._bid_wall_timestamp = None

        if ask_wall_count > 0:
            if self._ask_wall_timestamp is None:
                self._ask_wall_timestamp = current_time
            wall_persistence = max(
                wall_persistence, current_time - self._ask_wall_timestamp
            )
        else:
            self._ask_wall_timestamp = None

        # Detect liquidity pulls
        liquidity_pull_count, liquidity_pull_volume = await self._detect_liquidity_pulls(
            snapshot
        )

        # Detect spoofing
        spoof_flag, spoof_confidence = self._detect_spoof(
            snapshot, bid_wall_count, ask_wall_count
        )
        
        # Phase X: Push to Redis State Architecture
        if self.publisher:
            try:
                redis_data = {
                    "bids_1pct_depth": total_bid_qty,
                    "asks_1pct_depth": total_ask_qty,
                    "bid_ask_ratio": imbalance_ratio,
                }
                # Using create_task so we don't block inside sync/async mismatch
                import asyncio
                asyncio.create_task(self.publisher.publish_orderbook(redis_data))
            except Exception as redis_e:
                logger.warning(f"Failed to publish Orderbook to Redis: {redis_e}")

        return OrderbookMetrics(
            timestamp=snapshot.timestamp,
            bid_pressure=bid_pressure,
            ask_pressure=ask_pressure,
            imbalance_ratio=imbalance_ratio,
            bid_wall_count=bid_wall_count,
            ask_wall_count=ask_wall_count,
            wall_persistence=wall_persistence,
            liquidity_pull_count=liquidity_pull_count,
            liquidity_pull_volume=liquidity_pull_volume,
            spoof_flag=spoof_flag,
            spoof_confidence=spoof_confidence,
        )

    def _detect_walls(self, levels: list[OrderbookLevel]) -> tuple[int, list[float]]:
        """
        Detect large orders (walls) in orderbook level.

        Args:
            levels: List of orderbook levels

        Returns:
            Tuple of (wall_count, wall_quantities)
        """
        if not levels:
            return 0, []

        # Calculate 75th percentile quantity as threshold
        quantities = sorted([level.quantity for level in levels])
        percentile_idx = int(len(quantities) * 0.75)
        threshold = quantities[min(percentile_idx, len(quantities) - 1)]

        # Detect walls (above threshold)
        walls = [level.quantity for level in levels if level.quantity > threshold]

        return len(walls), walls

    async def _detect_liquidity_pulls(
        self, current_snapshot: OrderbookSnapshot
    ) -> tuple[int, float]:
        """
        Detect liquidity pulls (sudden large order removals).

        Args:
            current_snapshot: Current orderbook snapshot

        Returns:
            Tuple of (pull_count, pull_volume)
        """
        if self._previous_snapshot is None:
            return 0, 0.0

        pull_count = 0
        pull_volume = 0.0

        try:
            # Compare bid side
            prev_bid_qty = {level.price: level.quantity for level in self._previous_snapshot.bid_levels}
            curr_bid_qty = {level.price: level.quantity for level in current_snapshot.bid_levels}

            # Find disappeared or greatly reduced bids
            for price, prev_qty in prev_bid_qty.items():
                curr_qty = curr_bid_qty.get(price, 0)
                if curr_qty < prev_qty * 0.5:  # More than 50% reduction
                    reduction = prev_qty - curr_qty
                    if reduction > 0:
                        pull_count += 1
                        pull_volume += reduction

            # Compare ask side
            prev_ask_qty = {level.price: level.quantity for level in self._previous_snapshot.ask_levels}
            curr_ask_qty = {level.price: level.quantity for level in current_snapshot.ask_levels}

            for price, prev_qty in prev_ask_qty.items():
                curr_qty = curr_ask_qty.get(price, 0)
                if curr_qty < prev_qty * 0.5:  # More than 50% reduction
                    reduction = prev_qty - curr_qty
                    if reduction > 0:
                        pull_count += 1
                        pull_volume += reduction

        except Exception as e:
            logger.error(f"Liquidity pull detection error: {e}")

        return pull_count, pull_volume

    def _detect_spoof(
        self, snapshot: OrderbookSnapshot, bid_wall_count: int, ask_wall_count: int
    ) -> tuple[bool, float]:
        """
        Detect potential spoofing activity.

        Spoof = large order appears and disappears without execution.

        Indicators:
        - Very large wall suddenly appears
        - Wall immediately disappears
        - Price doesn't execute against wall
        - Pattern repeats

        Args:
            snapshot: Current orderbook snapshot
            bid_wall_count: Number of bid walls
            ask_wall_count: Number of ask walls

        Returns:
            Tuple of (spoof_flag, confidence)
        """
        spoof_confidence = 0.0

        # Check for unusually large walls
        max_bid_qty = (
            max([level.quantity for level in snapshot.bid_levels])
            if snapshot.bid_levels
            else 0
        )
        max_ask_qty = (
            max([level.quantity for level in snapshot.ask_levels])
            if snapshot.ask_levels
            else 0
        )

        # If largest order is extreme, could be spoof
        if max_bid_qty > 1000 or max_ask_qty > 1000:
            spoof_confidence += 20

        # Multiple walls could indicate spoofing
        if bid_wall_count > 3 or ask_wall_count > 3:
            spoof_confidence += 30

        # Check imbalance persistence (suspicious if too skewed)
        total_bid = sum(level.quantity for level in snapshot.bid_levels)
        total_ask = sum(level.quantity for level in snapshot.ask_levels)
        if total_bid + total_ask > 0:
            imbalance = abs(total_bid - total_ask) / (total_bid + total_ask)
            if imbalance > 0.7:  # Very skewed
                spoof_confidence += 25

        spoof_flag = spoof_confidence >= SPOOF_CONFIDENCE_THRESHOLD

        return spoof_flag, spoof_confidence

    async def persist_snapshot(self, snapshot: OrderbookSnapshot) -> bool:
        """
        Persist orderbook snapshot to database.

        Args:
            snapshot: OrderbookSnapshot to persist

        Returns:
            True if successful, False otherwise
        """

        @async_retry(
            retries=self.max_retries,
            delay=self.backoff_initial,
            on_retry=lambda exc, attempt: logger.warning(
                f"Snapshot persistence failed (attempt {attempt}): {exc}. Retrying..."
            ),
        )
        async def _persist() -> bool:
            try:
                async with self.session_factory() as session:
                    import json as _json
                    from datetime import datetime, timezone as _tz
                    bid_data = [
                        {"price": level.price, "quantity": level.quantity}
                        for level in snapshot.bid_levels
                    ]
                    ask_data = [
                        {"price": level.price, "quantity": level.quantity}
                        for level in snapshot.ask_levels
                    ]

                    stmt = SolOrderbookSnapshot.__table__.insert().values(
                        timestamp=snapshot.timestamp,
                        bid_levels=_json.dumps(bid_data),
                        ask_levels=_json.dumps(ask_data),
                        snapshot_size=len(snapshot.bid_levels) + len(snapshot.ask_levels),
                        created_at=datetime.now(_tz.utc),
                    )

                    await session.execute(stmt)
                    await session.commit()

                    return True

            except Exception as e:
                logger.error(f"Failed to persist snapshot: {e}")
                raise

        return await _persist()

    async def persist_metrics(self, metrics: OrderbookMetrics) -> bool:
        """
        Persist orderbook metrics to database.

        Args:
            metrics: OrderbookMetrics to persist

        Returns:
            True if successful, False otherwise
        """

        @async_retry(
            retries=self.max_retries,
            delay=self.backoff_initial,
            on_retry=lambda exc, attempt: logger.warning(
                f"Metrics persistence failed (attempt {attempt}): {exc}. Retrying..."
            ),
        )
        async def _persist() -> bool:
            try:
                from sqlalchemy import delete as sa_delete
                async with self.session_factory() as session:
                    values = dict(
                        timestamp=metrics.timestamp,
                        bid_pressure=metrics.bid_pressure,
                        ask_pressure=metrics.ask_pressure,
                        imbalance_ratio=metrics.imbalance_ratio,
                        bid_wall_count=metrics.bid_wall_count,
                        ask_wall_count=metrics.ask_wall_count,
                        wall_persistence=metrics.wall_persistence,
                        liquidity_pull_count=metrics.liquidity_pull_count,
                        liquidity_pull_volume=metrics.liquidity_pull_volume,
                        spoof_flag=metrics.spoof_flag,
                        spoof_confidence=metrics.spoof_confidence,
                    )
                    # Portable upsert: delete existing row then insert fresh
                    await session.execute(
                        sa_delete(SolOrderbook).where(
                            SolOrderbook.timestamp == metrics.timestamp
                        )
                    )
                    await session.execute(SolOrderbook.__table__.insert().values(**values))
                    await session.commit()
                    return True

            except Exception as e:
                logger.error(f"Failed to persist metrics: {e}")
                raise

        return await _persist()

    async def _heartbeat_monitor(self) -> None:
        """Monitor websocket connection health."""
        while self._connection_active:
            try:
                current_time = time.time() * 1000
                time_since_message = current_time - self._last_heartbeat

                if time_since_message > WEBSOCKET_HEARTBEAT_INTERVAL * 1000:
                    logger.warning("Orderbook heartbeat timeout. Reconnecting...")
                    self._connection_active = False
                    break

                await asyncio.sleep(WEBSOCKET_PING_INTERVAL)

            except Exception as e:
                logger.error(f"Heartbeat monitor error: {e}")
                break

    async def connect_and_stream(self) -> None:
        """Connect to Binance websocket and stream orderbook depth."""
        reconnect_delay = self.backoff_initial
        max_backoff = WEBSOCKET_RECONNECT_DELAY * 8

        while True:
            try:
                stream_url = await self._build_stream_url()
                logger.info(f"Connecting to orderbook stream: {stream_url}")

                async with websockets.connect(stream_url) as websocket:
                    self._websocket = websocket
                    self._connection_active = True
                    self._last_heartbeat = time.time() * 1000  # Reset on connect to avoid false timeout
                    reconnect_delay = self.backoff_initial
                    logger.info("Orderbook stream connected")

                    heartbeat_task = asyncio.create_task(self._heartbeat_monitor())

                    try:
                        while self._connection_active:
                            try:
                                message_str = await asyncio.wait_for(
                                    websocket.recv(),
                                    timeout=WEBSOCKET_HEARTBEAT_INTERVAL + 5,
                                )
                                message = json.loads(message_str)

                                self._last_heartbeat = time.time() * 1000

                                # Process snapshot
                                snapshot = await self._process_depth_message(message)
                                if snapshot:
                                    # Persist snapshot
                                    await self.persist_snapshot(snapshot)

                                    # Calculate and persist metrics
                                    metrics = await self._calculate_metrics(snapshot)
                                    await self.persist_metrics(metrics)

                                    self._previous_snapshot = snapshot

                            except asyncio.TimeoutError:
                                logger.warning("Orderbook read timeout, reconnecting...")
                                self._connection_active = False
                                break

                    finally:
                        self._connection_active = False
                        heartbeat_task.cancel()
                        logger.info("Orderbook stream disconnected")

            except Exception as e:
                logger.error(f"Orderbook stream error: {e}")
                self._connection_active = False

                logger.info(f"Reconnecting in {reconnect_delay:.1f}s...")
                await asyncio.sleep(reconnect_delay)
                reconnect_delay = min(reconnect_delay * 2, max_backoff)

    async def start(self) -> None:
        """Start the orderbook engine."""
        logger.info("Starting OrderbookEngine")

        try:
            await self.connect_and_stream()
        except Exception as e:
            logger.error(f"Fatal error in OrderbookEngine: {e}")
            raise

    async def stop(self) -> None:
        """Stop the orderbook engine."""
        logger.info("Stopping OrderbookEngine")
        self._connection_active = False

        if self._websocket:
            await self._websocket.close()
