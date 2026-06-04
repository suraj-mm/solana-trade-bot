"""
BEYORA Redis State Publisher.

Called by all real-time data collectors (OHLCV, CVD, OI, Orderbook)
to push their computed metrics into the Redis SSOT immediately on bar close.

CRITICAL ANTI-LOOKAHEAD RULE:
  Publishers MUST only be called AFTER a bar has fully closed.
  The key must reference the CLOSED bar's timestamp, not the forming bar.
  e.g. at 15:15 UTC, publish bar data for the 15:00 UTC bar.
"""
import logging
from typing import Dict, Any, Optional

try:
    import redis.asyncio as redis
except ImportError:
    import redis  # type: ignore

logger = logging.getLogger(__name__)


class StatePublisher:
    """
    Thin, high-speed publisher that writes computed metrics to Redis keys
    expected by SharedMarketSnapshot.
    
    Key Schema:
      beyora:state:ohlcv:{timeframe}       — Recent multi-bar OHLCV + derived (ATR, RVOL, etc.)
      beyora:state:cvd:{timeframe}         — CVD deltas for c0, c1, c2 + trend
      beyora:state:oi                      — OI delta, trend
      beyora:state:orderbook:depth         — Bid/Ask depth 1pct
    """

    def __init__(self, redis_url: str = "redis://localhost:6379/0"):
        self.redis_url = redis_url
        self._redis: Optional[redis.Redis] = None

    async def connect(self):
        if self._redis is None:
            import fakeredis.aioredis
            from state_manager.fakeredis_server import shared_fake_server
            self._redis = fakeredis.aioredis.FakeRedis(server=shared_fake_server, decode_responses=True)
            logger.info("StatePublisher connected to FakeRedis (In-Memory).")

    async def close(self):
        if self._redis is not None:
            await self._redis.close()

    async def publish_ohlcv(self, timeframe: str, data: Dict[str, Any]) -> None:
        """
        Publish closed-bar OHLCV metrics for a given timeframe.
        
        Expected keys in `data`:
          c0_open, c0_high, c0_low, c0_close, c0_volume  — most recent closed bar
          c1_open, c1_high, c1_low, c1_close, c1_volume  — previous bar
          c2_open, c2_high, c2_low, c2_close, c2_volume  — bar before previous
          atr_14          — 14-bar ATR of closed bars
          atr_50          — 50-bar ATR
          avg_volume_20   — 20-bar rolling volume average
          avg_volume_50   — 50-bar rolling volume average
          close_trend_20  — slope of close prices over 20 bars (sign = direction)
          volume_profile_poc — Point of Control (from session VP)
          volume_profile_vah — Value Area High
          volume_profile_val — Value Area Low
        """
        await self._assert_connected()
        key = f"beyora:state:ohlcv:{timeframe}"
        # All values must be serialised as strings for Redis hash
        serialised = {k: str(v) for k, v in data.items()}
        await self._redis.hset(key, mapping=serialised)
        logger.debug(f"Published OHLCV state to {key}")

    async def publish_cvd(self, timeframe: str, data: Dict[str, Any]) -> None:
        """
        Publish CVD metrics for a given timeframe.
        
        Expected keys in `data`:
          c0_delta   — CVD delta of the most recent closed bar
          c1_delta   — CVD delta of the previous bar
          c2_delta   — CVD delta of the bar before previous
          trend_20   — rolling 20-bar CVD trend (positive = net buying)
        """
        await self._assert_connected()
        key = f"beyora:state:cvd:{timeframe}"
        serialised = {k: str(v) for k, v in data.items()}
        await self._redis.hset(key, mapping=serialised)
        logger.debug(f"Published CVD state to {key}")

    async def publish_oi(self, data: Dict[str, Any]) -> None:
        """
        Publish Open Interest metrics.
        
        Expected keys in `data`:
          c1_delta   — OI change on the most recently closed bar
          trend_20   — rolling 20-bar OI trend
        """
        await self._assert_connected()
        key = "beyora:state:oi"
        serialised = {k: str(v) for k, v in data.items()}
        await self._redis.hset(key, mapping=serialised)
        logger.debug("Published OI state.")

    async def publish_orderbook(self, data: Dict[str, Any]) -> None:
        """
        Publish orderbook depth snapshot.
        
        Expected keys in `data`:
          bids_1pct_depth  — total bid size within 1% of mid price
          asks_1pct_depth  — total ask size within 1% of mid price
          bid_ask_ratio    — bids_1pct_depth / asks_1pct_depth
        """
        await self._assert_connected()
        key = "beyora:state:orderbook:depth"
        serialised = {k: str(v) for k, v in data.items()}
        await self._redis.hset(key, mapping=serialised)
        logger.debug("Published Orderbook depth state.")

    async def _assert_connected(self):
        if self._redis is None:
            raise RuntimeError("StatePublisher not connected. Call connect() first.")
