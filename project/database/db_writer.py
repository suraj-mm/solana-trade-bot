import asyncio
import json
import logging
import redis.asyncio as redis
from project.config.config import REDIS_URL
from project.database.db import insert_ohlcv, insert_features

logger = logging.getLogger(__name__)

class DatabaseWriter:
    """Consumes Redis streams and bulk writes to PostgreSQL/TimescaleDB."""

    def __init__(self, batch_size=100, flush_interval=1.0):
        self.redis = None
        self.batch_size = batch_size
        self.flush_interval = flush_interval
        self.tick_buffer = []
        self.feature_buffer = []

    async def connect(self):
        try:
            self.redis = redis.from_url(REDIS_URL, decode_responses=True)
            await self.redis.ping()
            
            # Create consumer groups if they don't exist
            for stream in ["sol_ticks_stream", "sol_features_stream"]:
                try:
                    await self.redis.xgroup_create(stream, "db_writer_group", mkstream=True)
                except redis.exceptions.ResponseError as e:
                    if "BUSYGROUP" not in str(e):
                        raise
            logger.info("DatabaseWriter connected to Redis and groups created.")
        except Exception as exc:
            logger.error("Failed to connect to Redis for DB Writer: %s", exc)
            raise

    async def _flush_ticks(self):
        if not self.tick_buffer:
            return
        
        records = [json.loads(msg["data"]) for msg in self.tick_buffer]
        msg_ids = [msg["id"] for msg in self.tick_buffer]
        
        try:
            insert_ohlcv(records)
            logger.info("Flushed %d ticks to database", len(records))
            # Acknowledge messages
            if self.redis:
                await self.redis.xack("sol_ticks_stream", "db_writer_group", *msg_ids)
        except Exception as exc:
            logger.error("Failed to bulk insert ticks: %s", exc)
            if self.redis:
                # Route all failed records to DLQ
                for msg in self.tick_buffer:
                    from project.reliability.dead_letter_queue import dlq
                    await dlq.send_to_dlq("sol_ticks_stream", json.loads(msg["data"]), str(exc))
                # Ack them anyway so they don't block the consumer group
                await self.redis.xack("sol_ticks_stream", "db_writer_group", *msg_ids)
        finally:
            self.tick_buffer.clear()

    async def _flush_features(self):
        if not self.feature_buffer:
            return
            
        records = [json.loads(msg["data"]) for msg in self.feature_buffer]
        msg_ids = [msg["id"] for msg in self.feature_buffer]
        
        try:
            insert_features(records)
            logger.info("Flushed %d features to database", len(records))
            if self.redis:
                await self.redis.xack("sol_features_stream", "db_writer_group", *msg_ids)
        except Exception as exc:
            logger.error("Failed to bulk insert features: %s", exc)
            if self.redis:
                for msg in self.feature_buffer:
                    from project.reliability.dead_letter_queue import dlq
                    await dlq.send_to_dlq("sol_features_stream", json.loads(msg["data"]), str(exc))
                await self.redis.xack("sol_features_stream", "db_writer_group", *msg_ids)
        finally:
            self.feature_buffer.clear()

    async def consume_loop(self):
        """Main loop consuming from both streams."""
        if not self.redis:
            await self.connect()

        streams = {
            "sol_ticks_stream": ">",
            "sol_features_stream": ">"
        }

        while True:
            try:
                # Block for up to 1 second waiting for new messages
                response = await self.redis.xreadgroup(
                    "db_writer_group", "writer_1", streams, count=self.batch_size, block=1000
                )
                
                for stream, messages in response:
                    for msg_id, msg_data in messages:
                        if stream == "sol_ticks_stream":
                            self.tick_buffer.append({"id": msg_id, "data": msg_data["data"]})
                        elif stream == "sol_features_stream":
                            self.feature_buffer.append({"id": msg_id, "data": msg_data["data"]})
                
                # Flush buffers if they reached batch size or on timeout
                if len(self.tick_buffer) >= self.batch_size or not response:
                    await self._flush_ticks()
                    
                if len(self.feature_buffer) >= self.batch_size or not response:
                    await self._flush_features()

            except Exception as exc:
                logger.error("Error in DB writer consumer loop: %s", exc, exc_info=True)
                await asyncio.sleep(5) # Backoff

async def run_db_writer():
    writer = DatabaseWriter()
    await writer.consume_loop()

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(run_db_writer())
