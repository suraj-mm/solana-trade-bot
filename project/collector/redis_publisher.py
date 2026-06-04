import json
import logging
import asyncio
import redis.asyncio as redis
from project.config.config import REDIS_URL

logger = logging.getLogger(__name__)

class RedisPublisher:
    """Async Redis publisher for event-driven market data streaming."""

    def __init__(self):
        self.redis = None

    async def connect(self):
        """Establish async connection to Redis."""
        try:
            self.redis = redis.from_url(REDIS_URL, decode_responses=True)
            await self.redis.ping()
            logger.info("Redis Publisher connected successfully to %s", REDIS_URL)
        except Exception as exc:
            logger.error("Failed to connect to Redis: %s", exc)
            raise

    async def publish_tick(self, record: dict) -> None:
        """Publish a validated OHLCV tick to the sol_ticks_stream."""
        if not self.redis:
            await self.connect()
        try:
            # We must serialize the record to JSON string as Redis Streams expect dict of string pairs
            payload = {"data": json.dumps(record)}
            await self.redis.xadd("sol_ticks_stream", payload, maxlen=100000)
            logger.debug("Published tick to sol_ticks_stream: %s", record.get("timestamp"))
        except Exception as exc:
            logger.error("Failed to publish tick to Redis: %s", exc)
            # In a robust system, we would dump this to a local file or DLQ if Redis is down
            raise

    async def publish_features(self, feature_record: dict) -> None:
        """Publish real-time calculated features to sol_features_stream."""
        if not self.redis:
            await self.connect()
        try:
            payload = {"data": json.dumps(feature_record)}
            await self.redis.xadd("sol_features_stream", payload, maxlen=10000)
            logger.debug("Published features to sol_features_stream: %s", feature_record.get("timestamp"))
        except Exception as exc:
            logger.error("Failed to publish features to Redis: %s", exc)
            raise

    async def close(self):
        if self.redis:
            await self.redis.close()

# Global singleton publisher
publisher = RedisPublisher()
