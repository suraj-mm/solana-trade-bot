"""
Signal State Machine.

Tracks full lifecycle state transitions for signals to prevent double-execution,
manage concurrent states, and synchronize downstream execution tools.
"""
from __future__ import annotations

import logging
import hashlib
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from database.models import SolSignalState, SolSignalValidation
from intelligence.validators import validate_signal_state_record
from utils.retry import async_retry

logger = logging.getLogger(__name__)


class SignalStateEngine:
    """
    Manages state transitions for active signals.
    States: PENDING -> CONFIRMED -> TRIGGERED -> ACTIVE -> PARTIAL_TP/CLOSED/INVALIDATED
    """

    VALID_TRANSITIONS = {
        "PENDING": ["CONFIRMED", "INVALIDATED"],
        "CONFIRMED": ["TRIGGERED", "INVALIDATED"],
        "TRIGGERED": ["ACTIVE", "INVALIDATED"],
        "ACTIVE": ["PARTIAL_TP", "CLOSED"],
        "PARTIAL_TP": ["CLOSED"],
        "CLOSED": [],
        "INVALIDATED": []
    }

    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory

    async def process_latest(self, timestamp: datetime, timeframe: str = "1m") -> None:
        ts_ms = int(timestamp.timestamp() * 1000)

        async with self.session_factory() as session:
            # Look for newly VALID signals from Phase 4.1 to initialize as PENDING
            stmt_val = select(SolSignalValidation).where(
                SolSignalValidation.timeframe == timeframe, 
                SolSignalValidation.timestamp == ts_ms,
                SolSignalValidation.validation_status == "VALID"
            )
            validations = list((await session.execute(stmt_val)).scalars().all())

            for val in validations:
                # Generate unique signal_id based on timestamp and type
                raw_id = f"{ts_ms}_{timeframe}_{val.candidate_type}"
                sig_id = hashlib.md5(raw_id.encode()).hexdigest()[:16]

                # Check if it already exists
                stmt_exist = select(SolSignalState).where(
                    SolSignalState.signal_id == sig_id
                ).limit(1)
                existing = (await session.execute(stmt_exist)).scalars().first()

                if not existing:
                    # Initialize new state
                    record_data = {
                        "timestamp": ts_ms,
                        "timeframe": timeframe,
                        "signal_id": sig_id,
                        "current_state": "PENDING",
                        "previous_state": "NONE",
                        "transition_reason": "INITIALIZED",
                        "transition_confidence": val.validation_score
                    }
                    validate_signal_state_record(record_data)
                    await self._persist_record(record_data)

    async def transition_state(self, signal_id: str, new_state: str, reason: str = "", timestamp_override: int = None) -> bool:
        """
        Public method to transition a signal to a new state.
        Returns True if successful, False if invalid transition.
        """
        async with self.session_factory() as session:
            stmt = select(SolSignalState).where(SolSignalState.signal_id == signal_id).order_by(SolSignalState.timestamp.desc()).limit(1)
            current_record = (await session.execute(stmt)).scalars().first()

            if not current_record:
                logger.error(f"Cannot transition state for unknown signal_id {signal_id}")
                return False
            
            curr_state = current_record.current_state
            
            if new_state not in self.VALID_TRANSITIONS.get(curr_state, []):
                logger.warning(f"Invalid state transition: {curr_state} -> {new_state} for {signal_id}")
                return False

            ts = timestamp_override or int(datetime.utcnow().timestamp() * 1000)

            record_data = {
                "timestamp": ts,
                "timeframe": current_record.timeframe,
                "signal_id": signal_id,
                "current_state": new_state,
                "previous_state": curr_state,
                "transition_reason": reason,
                "transition_confidence": current_record.transition_confidence
            }
            
            validate_signal_state_record(record_data)
            await self._persist_record(record_data)
            return True


    @async_retry(retries=3, delay=1.0)
    async def _persist_record(self, data: dict[str, Any]) -> None:
        async with self.session_factory() as session:
            record = SolSignalState(
                timestamp=data["timestamp"],
                timeframe=data["timeframe"],
                signal_id=data["signal_id"],
                current_state=data["current_state"],
                previous_state=data["previous_state"],
                transition_reason=data["transition_reason"],
                transition_confidence=data["transition_confidence"],
                created_at=datetime.utcnow()
            )
            await session.merge(record)
            await session.commit()
