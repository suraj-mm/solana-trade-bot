"""
Live market data streaming from Binance Futures WebSocket API.

Establishes persistent connection to Binance Futures kline streams,
handles reconnection on disconnect, monitors heartbeat, validates records,
computes real-time features, and persists live candles to database.
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
from typing import Any, Iterable

import websockets
from websockets.exceptions import ConnectionClosed

from project.config.config import (
    SYMBOL,
    TIMEFRAMES,
    WEBSOCKET_HEARTBEAT_INTERVAL,
    WEBSOCKET_PING_INTERVAL,
    WEBSOCKET_RECONNECT_DELAY,
)
from project.collector.redis_publisher import publisher
from project.features import build_feature_frame
from project.database.db import fetch_ohlcv_dataframe
from project.utils.validators import validate_ohlcv_record, ValidationError

logger = logging.getLogger(__name__)

STREAM_HOST = "wss://fstream.binance.com/stream"


class FuturesKlineStreamer:
    """Live futures kline streaming with auto-reconnect, heartbeat, and feature updating."""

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
        """
        streams = "/".join(f"{SYMBOL.lower()}@kline_{interval}" for interval in self.timeframes)
        url = f"{STREAM_HOST}?streams={streams}"
        logger.debug("Stream URL: %s", url)
        return url

    async def _process_raw_message(self, raw_message: str) -> None:
        """
        Process incoming WebSocket message and persist completed candle and features.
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
            validate_ohlcv_record(record)

            # Publish to Redis instead of direct DB insert
            await publisher.publish_tick(record)
            
            logger.info(
                "Published live kline to Redis for %s %s at %d (msg#%d)",
                SYMBOL,
                record["timeframe"],
                record["timestamp"],
                self.message_count,
            )

            # Trigger real-time feature calculation
            await self._update_features(record["timeframe"])

        except json.JSONDecodeError as exc:
            logger.error("Failed to parse WebSocket message: %s", exc)
        except ValidationError as exc:
            logger.warning("Live kline validation failed: %s. Data: %s", exc, raw_message)
        except (KeyError, TypeError, ValueError) as exc:
            logger.error("Failed to process kline data: %s", exc)
        except Exception as exc:
            logger.error("Unexpected error in message processing: %s", exc, exc_info=True)

    async def _update_features(self, timeframe: str) -> None:
        """
        Fetch recent candles from DB, calculate features, and save features for the latest candle.
        """
        try:
            # Fetch last 100 candles to compute indicators (wilder's smoothing/RVOL 20 averages)
            df = fetch_ohlcv_dataframe(timeframe, limit=100)
            if df.empty or len(df) < 2:
                return

            features_df = build_feature_frame(df)
            if features_df.empty:
                return

            # Grab the last row corresponding to the latest closed candle
            latest_feature = features_df.iloc[-1].to_dict()
            latest_feature["timeframe"] = timeframe
            # Cast timestamp to integer
            latest_feature["timestamp"] = int(latest_feature["timestamp"])

            # Publish to Redis features stream
            await publisher.publish_features(latest_feature)
            logger.debug(
                "Published live features to Redis for %s %s at %d",
                SYMBOL,
                timeframe,
                latest_feature["timestamp"],
            )

        except Exception as exc:
            logger.error("Failed to calculate live features for %s: %s", timeframe, exc, exc_info=True)

    async def _heartbeat_monitor(self) -> None:
        """
        Monitor WebSocket message freshness to detect stale connections.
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
