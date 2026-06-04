import asyncio
import logging
import redis.asyncio as redis
from project.config.config import REDIS_URL

logger = logging.getLogger(__name__)

class ConsumerLagMonitor:
    """Monitors the lag between producers and consumers in Redis Streams."""

    def __init__(self, check_interval=10.0, lag_threshold=1000):
        self.redis = None
        self.check_interval = check_interval
        self.lag_threshold = lag_threshold

    async def connect(self):
        self.redis = redis.from_url(REDIS_URL, decode_responses=True)
        await self.redis.ping()

    async def check_lag(self, stream_name: str, group_name: str):
        try:
            # Get stream info
            stream_info = await self.redis.xinfo_stream(stream_name)
            last_generated_id = stream_info.get("last-generated-id")

            # Get group info
            groups_info = await self.redis.xinfo_groups(stream_name)
            group_info = next((g for g in groups_info if g["name"] == group_name), None)

            if not group_info or not last_generated_id:
                return

            last_delivered_id = group_info.get("last-delivered-id")
            pending_messages = group_info.get("pending")

            logger.info("Stream %s | Group %s | Pending: %d | Last ID: %s", 
                        stream_name, group_name, pending_messages, last_delivered_id)

            if pending_messages > self.lag_threshold:
                logger.error("CRITICAL: Consumer lag exceeded threshold (%d) on %s. Pending: %d", 
                             self.lag_threshold, stream_name, pending_messages)
                # In production, this fires a PagerDuty or Slack alert

        except Exception as exc:
            logger.error("Failed to check consumer lag for %s: %s", stream_name, exc)

    async def monitor_loop(self):
        if not self.redis:
            await self.connect()
            
        logger.info("Starting Consumer Lag Monitor (interval: %ds)", self.check_interval)
        
        while True:
            await self.check_lag("sol_ticks_stream", "db_writer_group")
            await self.check_lag("sol_features_stream", "db_writer_group")
            await asyncio.sleep(self.check_interval)

async def run_monitor():
    monitor = ConsumerLagMonitor()
    await monitor.monitor_loop()

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(run_monitor())
