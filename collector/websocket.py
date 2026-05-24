"""
Live market data streaming from Binance Futures WebSocket API.

Establishes persistent connection to Binance Futures kline streams,
handles reconnection on disconnect, monitors heartbeat, and persists
live candles to database.

Runs continuously alongside historical collector to maintain real-time
data flow.

Example:
    streamer = FuturesKlineStreamer()
    await streamer.start()  # Blocks indefinitely, reconnects on failure
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
from typing import Any, Iterable

import websockets
from websockets.exceptions import ConnectionClosed

from config import (
    SYMBOL,
    TIMEFRAMES,
    WEBSOCKET_HEARTBEAT_INTERVAL,
    WEBSOCKET_PING_INTERVAL,
    WEBSOCKET_RECONNECT_DELAY,
)
from database.repository import insert_ohlcv

logger = logging.getLogger(__name__)

STREAM_HOST = "wss://fstream.binance.com/stream"
"""Binance Futures WebSocket endpoint"""


class FuturesKlineStreamer:
    """
    Live futures kline streaming with auto-reconnect and heartbeat monitoring.

    Subscribes to multiple kline streams and processes incoming data
    with connection monitoring to detect stale connections.
    """

    def __init__(self, timeframes: Iterable[str] | None = None) -> None:
        """
        Initialize the WebSocket streamer.

        Args:
            timeframes: List of intervals to stream (default: from config)
        """
        self.timeframes = list(timeframes or TIMEFRAMES)
        self._stop_event = asyncio.Event()
        self._last_message_time = time.time()
        self.message_count = 0
        self.connection_count = 0

    def _build_stream_url(self) -> str:
        """
        Build WebSocket subscription URL for all configured timeframes.

        Format: wss://fstream.binance.com/stream?streams=solusdt@kline_1m/solusdt@kline_5m/...

        Returns:
            Complete WebSocket URL with subscriptions
        """
        streams = "/".join(f"{SYMBOL.lower()}@kline_{interval}" for interval in self.timeframes)
        url = f"{STREAM_HOST}?streams={streams}"
        logger.debug("Stream URL: %s", url)
        return url

    async def _process_raw_message(self, raw_message: str) -> None:
        """
        Process incoming WebSocket message and persist completed candle.

        Binance WebSocket kline message format:
        {
            "stream": "solusdt@kline_1m",
            "data": {
                "e": "kline",
                "k": {
                    "t": close_time_ms,
                    "T": open_time_ms,
                    "s": "SOLUSDT",
                    "i": "1m",
                    "f": 1234567,
                    "L": 1234600,
                    "o": "50.0",
                    "c": "51.0",
                    "h": "52.0",
                    "l": "49.5",
                    "v": "10000",
                    "q": "500000",
                    "V": "5000",
                    "Q": "250000",
                    "B": "0",
                    "n": 100,
                    "x": true,  # Is this kline closed?
                }
            }
        }

        Args:
            raw_message: Raw JSON message from WebSocket

        Raises:
            Silently logs errors to prevent crashing the stream
        """
        self._last_message_time = time.time()
        self.message_count += 1

        try:
            payload = json.loads(raw_message)
            data = payload.get("data") or payload

            # Verify it's a kline event
            if not data or data.get("e") != "kline":
                return

            kline = data.get("k", {})

            # Only process closed candles (x=true)
            if not kline.get("x"):
                return

            # Convert to standard OHLCV format
            record = {
                "timestamp": int(kline.get("t", 0)),
                "timeframe": kline.get("i", ""),
                "open": float(kline.get("o", 0)),
                "high": float(kline.get("h", 0)),
                "low": float(kline.get("l", 0)),
                "close": float(kline.get("c", 0)),
                "volume": float(kline.get("v", 0)),
                "trade_count": int(kline.get("n", 0)),
                "quote_asset_volume": float(kline.get("q", 0)),
                "taker_buy_base": float(kline.get("V", 0)),
                "taker_buy_quote": float(kline.get("Q", 0)),
            }

            # Validate record
            if not all(record.values()):
                logger.warning("Incomplete kline record: %s", record)
                return

            # Persist to database
            insert_ohlcv([record])
            logger.info(
                "Saved live kline for %s %s at %d (msg#%d)",
                SYMBOL,
                record["timeframe"],
                record["timestamp"],
                self.message_count,
            )

        except json.JSONDecodeError as exc:
            logger.error("Failed to parse WebSocket message: %s", exc)
        except (KeyError, TypeError, ValueError) as exc:
            logger.error("Failed to process kline data: %s", exc)
        except Exception as exc:
            logger.error("Unexpected error in message processing: %s", exc, exc_info=True)

    async def _heartbeat_monitor(self) -> None:
        """
        Monitor WebSocket message freshness.

        Detects stale connections by checking if messages arrive within
        expected intervals. Triggers reconnect if no messages for too long.

        Runs as background task alongside the message processor.
        """
        while not self._stop_event.is_set():
            await asyncio.sleep(WEBSOCKET_HEARTBEAT_INTERVAL)
            elapsed = time.time() - self._last_message_time

            if elapsed > WEBSOCKET_HEARTBEAT_INTERVAL * 2:
                logger.warning(
                    "WebSocket heartbeat missed by %.1fs (expected every %ds). Triggering reconnect.",
                    elapsed,
                    WEBSOCKET_HEARTBEAT_INTERVAL,
                )
                self._stop_event.set()
            else:
                logger.debug("Heartbeat OK: %.1fs since last message", elapsed)

    async def start(self) -> None:
        """
        Start WebSocket streaming with automatic reconnection.

        Main event loop that:
        1. Connects to Binance Futures WebSocket
        2. Processes incoming kline messages
        3. Monitors connection health
        4. Reconnects on disconnect
        5. Runs continuously (designed for 24/7 operation)

        Designed to run in asyncio.run() or as part of larger async app.
        """
        while True:
            self._stop_event.clear()
            self._last_message_time = time.time()
            self.connection_count += 1

            url = self._build_stream_url()
            logger.info("WebSocket connection #%d to %s", self.connection_count, STREAM_HOST)

            try:
                async with websockets.connect(
                    url,
                    ping_interval=WEBSOCKET_PING_INTERVAL,
                    ping_timeout=10,
                ) as websocket:
                    logger.info("WebSocket connected. Starting message pump...")

                    # Start heartbeat monitor as background task
                    monitor = asyncio.create_task(self._heartbeat_monitor())

                    try:
                        # Main message processing loop
                        async for message in websocket:
                            await self._process_raw_message(message)

                            # Check if heartbeat monitor signaled stop
                            if self._stop_event.is_set():
                                logger.info("Stopping stream due to heartbeat failure")
                                break

                    finally:
                        # Cleanup: cancel monitor task
                        if not monitor.done():
                            monitor.cancel()
                            try:
                                await monitor
                            except asyncio.CancelledError:
                                pass

            except ConnectionClosed as exc:
                logger.warning("WebSocket connection closed: %s", exc)

            except asyncio.CancelledError:
                logger.info("WebSocket stream cancelled")
                raise

            except Exception as exc:
                logger.error("WebSocket connection error: %s", exc, exc_info=True)

            # Reconnect delay
            logger.info(
                "Reconnecting in %d seconds... (Total messages received: %d)",
                WEBSOCKET_RECONNECT_DELAY,
                self.message_count,
            )
            await asyncio.sleep(WEBSOCKET_RECONNECT_DELAY)

