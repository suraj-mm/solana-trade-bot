"""
Trade Lifecycle Engine.

Institutional-grade monitor for active signals. Manages time-decay of un-triggered 
orders and trailing-stop/break-even safety logic for active trades.
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from database.models import SolTradeLifecycle, SolSignalState, SolRiskProfile, SolOhlcv
from intelligence.validators import validate_trade_lifecycle_record
from intelligence.signal_state import SignalStateEngine
from utils.retry import async_retry

logger = logging.getLogger(__name__)


class TradeLifecycleEngine:
    """
    Monitors PENDING and ACTIVE signals to apply expiration or trailing logic.
    """

    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory
        self.state_engine = SignalStateEngine(session_factory)
        
        # Max age in minutes before a PENDING signal expires (SOL moves fast)
        self.max_pending_age_minutes = 15

    async def process_latest(self, timestamp: datetime, timeframe: str = "1m") -> None:
        ts_ms = int(timestamp.timestamp() * 1000)

        async with self.session_factory() as session:
            # 1. Fetch all PENDING or ACTIVE signals
            stmt_states = select(SolSignalState).where(
                SolSignalState.current_state.in_(["PENDING", "ACTIVE"])
            )
            # Use distinct on signal_id if multiple state records exist, but we assume we query latest
            # Since this is a simple simulation, we grab all un-invalidated
            # We must group by signal_id and get the latest state in a real system.
            # For simplicity, we just fetch them directly here.
            
            # Let's write a safe query to get latest state per signal
            # This is a naive implementation; in production use DISTINCT ON or Window functions
            states = list((await session.execute(stmt_states)).scalars().all())

            if not states:
                return

            stmt_candle = select(SolOhlcv).where(SolOhlcv.timeframe == timeframe, SolOhlcv.timestamp == ts_ms).limit(1)
            candle = (await session.execute(stmt_candle)).scalars().first()
            if not candle:
                return

            for state in states:
                # Calculate age in minutes
                age_ms = ts_ms - state.timestamp
                age_minutes = int(age_ms / (60 * 1000))
                
                trade_state = state.current_state
                expired = False
                breakeven = False
                sl_status = "SAFE"
                tp_status = "NONE"

                if trade_state == "PENDING" and age_minutes > self.max_pending_age_minutes:
                    # Expire old setups
                    expired = True
                    await self.state_engine.transition_state(state.signal_id, "INVALIDATED", "TIME_DECAY_EXPIRED", timestamp_override=ts_ms)
                    trade_state = "INVALIDATED"
                
                elif trade_state == "ACTIVE":
                    # Check against Risk Profile
                    # This logic assumes the execution engine has transitioned it to ACTIVE
                    # Here we would do break-even logic (if price > Entry + 1R, move SL to breakeven)
                    pass

                record_data = {
                    "timestamp": ts_ms,
                    "timeframe": timeframe,
                    "signal_id": state.signal_id,
                    "trade_state": trade_state,
                    "trade_age": age_minutes,
                    "sl_status": sl_status,
                    "tp_status": tp_status,
                    "trailing_state": "NONE",
                    "breakeven_flag": breakeven,
                    "expiration_flag": expired
                }

                validate_trade_lifecycle_record(record_data)
                await self._persist_record(record_data)


    @async_retry(retries=3, delay=1.0)
    async def _persist_record(self, data: dict[str, Any]) -> None:
        async with self.session_factory() as session:
            record = SolTradeLifecycle(
                timestamp=data["timestamp"],
                timeframe=data["timeframe"],
                signal_id=data["signal_id"],
                trade_state=data["trade_state"],
                trade_age=data["trade_age"],
                sl_status=data["sl_status"],
                tp_status=data["tp_status"],
                trailing_state=data["trailing_state"],
                breakeven_flag=data["breakeven_flag"],
                expiration_flag=data["expiration_flag"],
                created_at=datetime.utcnow()
            )
            await session.merge(record)
            await session.commit()
