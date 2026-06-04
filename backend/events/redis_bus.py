import json
import logging
import os
import redis.asyncio as redis
from typing import Any, Dict

logger = logging.getLogger(__name__)
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379")

class RedisBus:
    """
    High-reliability Redis pub/sub wrapper for cross-service communication.
    """
    def __init__(self):
        self.client = redis.from_url(REDIS_URL, decode_responses=True)

    async def publish(self, channel: str, message: Dict[str, Any]):
        """
        Publish structured JSON message to Redis.
        """
        try:
            payload = json.dumps(message, default=str)
            await self.client.publish(channel, payload)
        except Exception as e:
            logger.error(f"Redis publish error on {channel}: {e}")

    async def subscribe(self, channel: str, callback):
        """
        Listen to Redis channel and execute callback on message.
        """
        try:
            pubsub = self.client.pubsub()
            await pubsub.subscribe(channel)
            logger.info(f"Subscribed to Redis channel: {channel}")
            
            async for message in pubsub.listen():
                if message["type"] == "message":
                    try:
                        data = json.loads(message["data"])
                        await callback(data)
                    except json.JSONDecodeError:
                        logger.error(f"Failed to parse Redis message: {message['data']}")
        except Exception as e:
            logger.error(f"Redis subscribe error on {channel}: {e}")
