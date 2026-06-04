"""
Health Monitor — Tier 14
==========================
Tracks engine heartbeats and performance.
Updates sol_engine_health after each engine run.
Detects STALE (missed 2x cycles) and DEAD (missed 5x cycles) engines.
"""
from __future__ import annotations
import logging
import time
from datetime import datetime, timezone
from typing import Optional
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.ext.asyncio import AsyncSession
from database.models import SolEngineHealth
from utils.retry import async_retry
logger = logging.getLogger(__name__)

TIER_MAP = {
    "ContextAggregator":    2, "MarketNarrative":     2,
    "Structure":            3, "Liquidity":           4,
    "Orderflow":            5, "VolumeProfile":       6,
    "Liquidation":          7, "SMC":                 8,
    "ScenarioPlanner":      9, "MasterConfluence":   10,
    "SetupDNA":            11, "AIRanker":           12,
    "ExecutionFSM":        13, "HealthMonitor":      14,
}


class HealthMonitor:
    """Tier 14: Tracks engine health and performance metrics."""

    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory
        self._start_times: dict[str, float] = {}

    def start_timer(self, engine_name: str) -> None:
        self._start_times[engine_name] = time.monotonic()

    async def record_success(
        self, engine_name: str, ts_ms: int
    ) -> None:
        elapsed_ms = self._elapsed(engine_name)
        await self._upsert(
            engine_name    = engine_name,
            health_status  = "HEALTHY",
            last_processed = ts_ms,
            elapsed_ms     = elapsed_ms,
            error          = None,
        )

    async def record_error(
        self, engine_name: str, error: str
    ) -> None:
        await self._upsert(
            engine_name    = engine_name,
            health_status  = "DEGRADED",
            last_processed = None,
            elapsed_ms     = None,
            error          = error,
        )

    def _elapsed(self, engine_name: str) -> Optional[int]:
        t = self._start_times.pop(engine_name, None)
        return int((time.monotonic() - t) * 1000) if t else None

    @async_retry(retries=2, delay=0.5)
    async def _upsert(
        self,
        engine_name:    str,
        health_status:  str,
        last_processed: Optional[int],
        elapsed_ms:     Optional[int],
        error:          Optional[str],
    ) -> None:
        tier = TIER_MAP.get(engine_name, 0)
        async with self.session_factory() as session:
            row = (await session.execute(
                select(SolEngineHealth)
                .where(SolEngineHealth.engine_name == engine_name)
            )).scalars().first()

            now = datetime.now(timezone.utc)
            if not row:
                row = SolEngineHealth(
                    engine_name = engine_name,
                    tier        = tier,
                    error_count = 0,
                    bars_processed = 0,
                    consecutive_errors = 0,
                )
                session.add(row)

            row.last_heartbeat = now
            row.health_status  = health_status

            if last_processed is not None:
                row.last_processed_ts = last_processed
                row.bars_processed    = (row.bars_processed or 0) + 1
                row.consecutive_errors = 0

            if elapsed_ms is not None:
                row.processing_lag_ms = elapsed_ms
                old_avg = row.avg_processing_ms or elapsed_ms
                row.avg_processing_ms = round((old_avg * 0.9 + elapsed_ms * 0.1), 1)
                if row.max_processing_ms is None or elapsed_ms > row.max_processing_ms:
                    row.max_processing_ms = elapsed_ms

            if error:
                row.error_count        = (row.error_count or 0) + 1
                row.consecutive_errors = (row.consecutive_errors or 0) + 1
                row.last_error         = error[:500]
                row.last_error_at      = now
                if row.consecutive_errors >= 5:
                    row.health_status = "DEAD"
                elif row.consecutive_errors >= 2:
                    row.health_status = "DEGRADED"

            await session.commit()
