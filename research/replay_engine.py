import logging
import uuid
import asyncio
from datetime import datetime
from typing import Any, Optional, Callable, Awaitable

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from database.models import SolReplaySession, SolOhlcv
from intelligence.validators import validate_replay_session_record
from utils.retry import async_retry

logger = logging.getLogger(__name__)

class ReplayEngine:
    """
    Historical Replay Engine.
    Iterates chronologically over historical datasets and feeds them to the intelligence 
    and backtesting engines without look-ahead bias.
    """

    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory
        self.session_id: Optional[str] = None
        self.current_ts: int = 0
        self.end_ts: int = 0
        self.timeframe = "1m"
        self._is_running = False

    async def initialize_session(self, start_time: datetime, end_time: datetime, config: dict[str, Any] = None) -> str:
        self.session_id = str(uuid.uuid4())
        self.current_ts = int(start_time.timestamp() * 1000)
        self.end_ts = int(end_time.timestamp() * 1000)
        self._is_running = True

        record_data = {
            "session_id": self.session_id,
            "start_timestamp": self.current_ts,
            "end_timestamp": self.end_ts,
            "current_timestamp": self.current_ts,
            "status": "INITIALIZED",
            "config": config or {}
        }

        validate_replay_session_record(record_data)
        await self._persist_record(record_data)
        
        logger.info("Initialized Replay Session %s from %s to %s", self.session_id, start_time, end_time)
        return self.session_id

    async def run(self, tick_callback: Callable[[dict, datetime], Awaitable[None]]):
        """
        Executes the main replay loop.
        Fetches historical candles in chunks and passes them to the tick_callback.
        """
        if not self._is_running:
            raise RuntimeError("Replay session not initialized.")

        await self._update_status("RUNNING")
        
        chunk_size = 1000
        current_chunk_ts = self.current_ts
        
        logger.info("Starting replay execution loop for session %s", self.session_id)
        
        while current_chunk_ts <= self.end_ts:
            async with self.session_factory() as session:
                # Fetch chunk of candles
                stmt = select(SolOhlcv).where(
                    SolOhlcv.timeframe == self.timeframe,
                    SolOhlcv.timestamp >= current_chunk_ts,
                    SolOhlcv.timestamp <= self.end_ts
                ).order_by(SolOhlcv.timestamp.asc()).limit(chunk_size)
                
                result = await session.execute(stmt)
                candles = result.scalars().all()
                
            if not candles:
                break # No more data
                
            for candle in candles:
                # Construct dict payload
                payload = {
                    "timestamp": candle.timestamp,
                    "timeframe": candle.timeframe,
                    "open": candle.open,
                    "high": candle.high,
                    "low": candle.low,
                    "close": candle.close,
                    "volume": candle.volume
                }
                dt = datetime.fromtimestamp(candle.timestamp / 1000.0)
                
                # Yield to the orchestrator callback (Backtester / AI pipeline)
                await tick_callback(payload, dt)
                self.current_ts = candle.timestamp
                
            # Periodically checkpoint the clock to DB
            await self._update_status("RUNNING")
            
            # Next chunk starts after the last processed candle
            current_chunk_ts = candles[-1].timestamp + 1
            
        await self._update_status("COMPLETED")
        self._is_running = False
        logger.info("Replay session %s completed at %s", self.session_id, datetime.fromtimestamp(self.current_ts / 1000.0))

    async def _update_status(self, status: str) -> None:
        if not self.session_id:
            return
        async with self.session_factory() as session:
            stmt = update(SolReplaySession).where(
                SolReplaySession.session_id == self.session_id
            ).values(status=status, current_timestamp=self.current_ts)
            await session.execute(stmt)
            await session.commit()

    @async_retry(retries=3, delay=1.0)
    async def _persist_record(self, data: dict[str, Any]) -> None:
        async with self.session_factory() as session:
            record = SolReplaySession(
                session_id=data["session_id"],
                start_timestamp=data["start_timestamp"],
                end_timestamp=data["end_timestamp"],
                current_timestamp=data["current_timestamp"],
                status=data["status"],
                config=data.get("config"),
                created_at=datetime.utcnow()
            )
            await session.merge(record)
            await session.commit()
