"""
Session Engine for SOLUSDT Binance Futures
PHASE 2.2 Market Context Intelligence Layer

- Detects Asia, London, New York sessions (UTC)
- Computes session strength, transitions, overlaps
- Detects liquidity expansion/contraction vs rolling volume averages
- Persists to sol_session (PostgreSQL) using async connection and retry wrapper
- Exposes rolling statistics and historical session profiles
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone, timedelta
from typing import Optional, List, Dict, Any

from sqlalchemy import select, desc, and_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from database.models import SolSession, SolOhlcv
from intelligence.validators import validate_session_record
from utils.retry import async_retry

logger = logging.getLogger(__name__)

# Session UTC hour boundaries (Binance Futures standard)
SESSION_DEFS = [
    {"name": "ASIA", "start": 0, "end": 8, "base_strength": 1.0},
    {"name": "LONDON", "start": 7, "end": 16, "base_strength": 2.0},
    {"name": "NEW_YORK", "start": 13, "end": 22, "base_strength": 2.5},
]


class SessionEngine:
    """
    Async engine for trading session detection, strength calculation,
    overlap tracking, liquidity regime detection, and PostgreSQL persistence.
    """

    def __init__(
        self,
        session_factory: sessionmaker[AsyncSession],
        max_retries: int = 5,
        backoff_initial: float = 2.0,
    ):
        """
        Initialize Session Engine.

        Args:
            session_factory: SQLAlchemy async session factory
            max_retries: Maximum database retry attempts
            backoff_initial: Initial retry delay in seconds
        """
        self.session_factory = session_factory
        self.max_retries = max_retries
        self.backoff_initial = backoff_initial
        self._last_session_name: Optional[str] = None

        logger.info("SessionEngine initialized")

    @staticmethod
    def get_active_sessions(ts: datetime) -> List[Dict[str, Any]]:
        """
        Get list of active session definitions at a given UTC time.

        Args:
            ts: Datetime object (in UTC)

        Returns:
            List of active session dictionaries
        """
        hour = ts.hour
        active = []
        for sess in SESSION_DEFS:
            # Handle sessions wrapping around midnight if needed, but Binance standard sessions don't
            if sess["start"] <= hour < sess["end"]:
                active.append(sess)
        return active

    @staticmethod
    def detect_overlap(active_sessions: List[Dict[str, Any]]) -> bool:
        """Return True if multiple sessions are active concurrently."""
        return len(active_sessions) > 1

    def detect_transition(self, current_session_name: str) -> bool:
        """
        Detect if session state transitioned compared to previous processing.

        Args:
            current_session_name: Concatenated active session names

        Returns:
            True if session changed
        """
        if self._last_session_name is None:
            self._last_session_name = current_session_name
            return False
        if current_session_name != self._last_session_name:
            self._last_session_name = current_session_name
            return True
        return False

    async def _get_rolling_volume(self, ts: datetime, lookback_minutes: int = 20) -> float:
        """
        Query rolling 1m volume from sol_ohlcv to establish baseline liquidity.

        Args:
            ts: Current UTC time
            lookback_minutes: Duration in minutes to calculate average volume

        Returns:
            Average volume per minute, or 0.0 if not enough data
        """
        try:
            start_ts = int((ts - timedelta(minutes=lookback_minutes)).timestamp() * 1000)
            end_ts = int(ts.timestamp() * 1000)
            async with self.session_factory() as session:
                stmt = (
                    select(SolOhlcv.volume)
                    .where(
                        and_(
                            SolOhlcv.timeframe == "1m",
                            SolOhlcv.timestamp >= start_ts,
                            SolOhlcv.timestamp <= end_ts,
                        )
                    )
                )
                res = await session.execute(stmt)
                volumes = res.scalars().all()
                if not volumes:
                    return 0.0
                return sum(volumes) / len(volumes)
        except Exception as e:
            logger.warning(f"Failed to query rolling volume: {e}")
            return 0.0

    async def compute_session_metrics(
        self, ts: datetime, current_volume: float
    ) -> Dict[str, Any]:
        """
        Determine session details, calculate strength, and flag overlaps/transitions.

        Args:
            ts: Current UTC datetime
            current_volume: Current 1m volume

        Returns:
            Dictionary with session intelligence fields
        """
        active_sess = self.get_active_sessions(ts)
        if not active_sess:
            # Off-market / low-activity bridge hour (e.g. 22:00-24:00 UTC)
            names = "BRIDGE"
            base_strength = 0.5
        else:
            names = ",".join(s["name"] for s in active_sess)
            # Base strength is the sum of active session base strengths
            base_strength = sum(s["base_strength"] for s in active_sess)

        # Scale strength dynamically using volume ratio
        avg_vol_20m = await self._get_rolling_volume(ts, 20)
        volume_ratio = 1.0
        if avg_vol_20m > 0:
            volume_ratio = current_volume / avg_vol_20m

        # Bound volume ratio to prevent wild spikes from single ticks
        volume_ratio = min(3.0, max(0.2, volume_ratio))
        session_strength = float(base_strength * volume_ratio)

        overlap_flag = self.detect_overlap(active_sess)
        transition_flag = self.detect_transition(names)

        # Detect liquidity expansion / contraction
        liquidity_regime = "NORMAL"
        if avg_vol_20m > 0:
            if current_volume > 1.5 * avg_vol_20m:
                liquidity_regime = "EXPANSION"
            elif current_volume < 0.5 * avg_vol_20m:
                liquidity_regime = "CONTRACTION"

        return {
            "timestamp": int(ts.timestamp() * 1000),
            "session_name": names,
            "session_strength": session_strength,
            "overlap_flag": overlap_flag,
            "transition_flag": transition_flag,
            "liquidity_regime": liquidity_regime,
        }

    @async_retry(retries=3, delay=2, backoff=2, logger=logger)
    async def persist_session_data(self, record: Dict[str, Any]) -> bool:
        """
        Persist session metrics to PostgreSQL with retry and validation.

        Args:
            record: Dict containing session record

        Returns:
            True if persisted successfully
        """
        # Validate record structure
        validate_session_record(record)

        # Map to database model fields (excluding custom run-time metrics like liquidity_regime if not in DB schema)
        db_record = {
            "timestamp": record["timestamp"],
            "session_name": record["session_name"],
            "session_strength": record["session_strength"],
            "overlap_flag": record["overlap_flag"],
            "transition_flag": record["transition_flag"],
            "created_at": datetime.now(timezone.utc),
        }

        from sqlalchemy import delete as sa_delete
        async with self.session_factory() as session:
            await session.execute(
                sa_delete(SolSession).where(SolSession.timestamp == db_record["timestamp"])
            )
            await session.execute(SolSession.__table__.insert().values(**db_record))
            await session.commit()
            logger.debug(f"Persisted session data: {record['session_name']} (strength={record['session_strength']:.2f})")
            return True

    async def process(self, ts: datetime, current_volume: float) -> Dict[str, Any]:
        """
        Process session detection at the given time.

        Args:
            ts: UTC datetime to process
            current_volume: Current 1m volume

        Returns:
            The session intelligence dict
        """
        metrics = await self.compute_session_metrics(ts, current_volume)
        try:
            await self.persist_session_data(metrics)
        except Exception as e:
            logger.error(f"Failed to persist session data: {e}", exc_info=True)
        return metrics

    async def get_session_profile(self, session_name: str, limit: int = 100) -> Dict[str, Any]:
        """
        Retrieve historical profiles for a given session name (average strength, frequency).

        Args:
            session_name: Name of the session to profile
            limit: Lookback records limit

        Returns:
            Dictionary with session statistics
        """
        try:
            async with self.session_factory() as session:
                stmt = (
                    select(SolSession)
                    .where(SolSession.session_name.like(f"%{session_name}%"))
                    .order_by(desc(SolSession.timestamp))
                    .limit(limit)
                )
                res = await session.execute(stmt)
                records = res.scalars().all()
                if not records:
                    return {"session_name": session_name, "count": 0, "avg_strength": 0.0}

                strengths = [r.session_strength for r in records]
                overlaps = sum(1 for r in records if r.overlap_flag)
                return {
                    "session_name": session_name,
                    "count": len(records),
                    "avg_strength": sum(strengths) / len(strengths),
                    "overlap_ratio": overlaps / len(records),
                }
        except Exception as e:
            logger.error(f"Failed to get session profile: {e}")
            return {"session_name": session_name, "error": str(e)}
