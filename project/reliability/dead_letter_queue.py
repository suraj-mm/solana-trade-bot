import json
import time
import logging
import redis.asyncio as redis
from project.config.config import REDIS_URL

logger = logging.getLogger(__name__)

class DeadLetterQueue:
    """Handles failed events from streams by routing them to a DLQ stream in Redis."""

    def __init__(self):
        self.redis = None

    async def connect(self):
        if not self.redis:
            self.redis = redis.from_url(REDIS_URL, decode_responses=True)
            await self.redis.ping()

    async def send_to_dlq(self, original_stream: str, record: dict, error_msg: str) -> None:
        """Route a failed event to the sol_ticks_dlq stream."""
        if not self.redis:
            await self.connect()
        try:
            dlq_record = {
                "original_stream": original_stream,
                "timestamp": str(int(time.time() * 1000)),
                "error": error_msg,
                "payload": json.dumps(record),
                "retry_count": "0" # Initial DLQ drop
            }
            await self.redis.xadd("sol_ticks_dlq", dlq_record, maxlen=100000)
            logger.warning("Routed failed event from %s to DLQ: %s", original_stream, error_msg)
        except Exception as exc:
            logger.error("FATAL: Failed to route to DLQ: %s", exc)

dlq = DeadLetterQueue()
