import json
import logging
from typing import Dict, Any, Optional

# Mocking aioredis for the sake of the architectural scaffold if not installed.
try:
    import redis.asyncio as redis
except ImportError:
    import redis # type: ignore
    
logger = logging.getLogger(__name__)

class SharedMarketSnapshot:
    """
    BEYORA PHASE X: REDIS STATE ARCHITECTURE
    
    This replaces the synchronous PostgreSQL querying loop.
    Redis becomes the Single Source Of Truth (SSOT) for the active market state.
    
    Collectors push directly to Redis (e.g., tick data, orderbook depth).
    Engines pull instantly from `get_snapshot()` in O(1) time.
    PostgreSQL is relegated strictly to historical archiving.
    """
    
    def __init__(self, redis_url: str = "redis://localhost:6379/0"):
        self.redis_url = redis_url
        self._redis: Optional[redis.Redis] = None

    async def connect(self):
        if self._redis is None:
            import fakeredis.aioredis
            from state_manager.fakeredis_server import shared_fake_server
            self._redis = fakeredis.aioredis.FakeRedis(server=shared_fake_server, decode_responses=True)
            logger.info("SharedMarketSnapshot connected to FakeRedis (In-Memory).")

    async def close(self):
        if self._redis is not None:
            await self._redis.close()

    async def get_snapshot(self, timeframe: str = "15m") -> Dict[str, Any]:
        """
        Fetches the complete active market state in a single atomic pipeline.
        Returns O(1) in-memory data for:
        - Current OHLCV
        - Current Orderbook Depth
        - Current Cumulative Volume Delta (CVD)
        - Current Open Interest & Funding Rates
        """
        if self._redis is None:
            raise RuntimeError("SharedMarketSnapshot not connected. Call connect() first.")
            
        # Pipelined fetch to minimize RTT
        pipe = self._redis.pipeline()
        pipe.hgetall(f"beyora:state:ohlcv:{timeframe}")
        pipe.hgetall(f"beyora:state:orderbook:depth")
        pipe.hgetall(f"beyora:state:cvd:{timeframe}")
        pipe.hgetall(f"beyora:state:oi")
        
        results = await pipe.execute()
        
        return {
            "ohlcv": results[0] if results[0] else {},
            "orderbook": results[1] if results[1] else {},
            "cvd": results[2] if results[2] else {},
            "oi": results[3] if results[3] else {}
        }

    async def update_state(self, key: str, data: Dict[str, Any]):
        """
        Called by collectors (e.g. Websocket streamers) to push live state to Redis.
        """
        if self._redis is None:
            raise RuntimeError("SharedMarketSnapshot not connected.")
            
        await self._redis.hset(key, mapping=data)
