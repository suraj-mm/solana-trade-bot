"""
Dynamic Stop Engine — Tier 9
==============================
Computes initial stop loss placement for each plan type.
Stop is set ONCE at plan creation. NEVER moved after entry.

Stop placement hierarchy:
  AGGRESSIVE:   1.0×ATR below/above entry wick
  BALANCED:     Below/above structural swing low/high
  CONSERVATIVE: Below/above key swing (2×ATR buffer)

Stop must ALWAYS be placed below the manipulation low (bullish)
or above the manipulation high (bearish) to avoid being hunted.
"""
from __future__ import annotations
import logging
import statistics
from typing import Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker
from database.models import SolOhlcv, SolSwingPoint

logger = logging.getLogger(__name__)
ATR_BARS = 14


async def _compute_atr(session: AsyncSession, ts_ms: int, timeframe: str) -> float:
    rows = list((await session.execute(
        select(SolOhlcv)
        .where(SolOhlcv.timeframe == timeframe, SolOhlcv.timestamp <= ts_ms)
        .order_by(SolOhlcv.timestamp.desc())
        .limit(ATR_BARS + 1)
    )).scalars().all())
    rows.reverse()
    if len(rows) < 2:
        return 1.0
    trs = [max(rows[i].high - rows[i].low,
               abs(rows[i].high - rows[i-1].close),
               abs(rows[i].low  - rows[i-1].close))
           for i in range(1, len(rows))]
    return statistics.mean(trs)


async def _recent_swing_low(session: AsyncSession, ts_ms: int, timeframe: str) -> Optional[float]:
    row = (await session.execute(
        select(SolSwingPoint)
        .where(SolSwingPoint.timeframe == timeframe,
               SolSwingPoint.timestamp <= ts_ms,
               SolSwingPoint.point_type == "LOW")
        .order_by(SolSwingPoint.timestamp.desc())
        .limit(1)
    )).scalars().first()
    return row.price if row else None


async def _recent_swing_high(session: AsyncSession, ts_ms: int, timeframe: str) -> Optional[float]:
    row = (await session.execute(
        select(SolSwingPoint)
        .where(SolSwingPoint.timeframe == timeframe,
               SolSwingPoint.timestamp <= ts_ms,
               SolSwingPoint.point_type == "HIGH")
        .order_by(SolSwingPoint.timestamp.desc())
        .limit(1)
    )).scalars().first()
    return row.price if row else None


class DynamicStopEngine:
    """
    Computes initial stop placement for LONG and SHORT trades.
    Three tightness levels: aggressive (tight), balanced, conservative (wide).
    """

    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory

    async def compute_stops(
        self,
        ts_ms: int,
        timeframe: str,
        direction: str,
        entry_price: float,
        manipulation_level: Optional[float] = None,
    ) -> dict[str, dict]:
        """
        Returns dict: {
          "AGGRESSIVE":   {"stop": float, "basis": str},
          "BALANCED":     {"stop": float, "basis": str},
          "CONSERVATIVE": {"stop": float, "basis": str},
        }
        """
        async with self.session_factory() as session:
            atr         = await _compute_atr(session, ts_ms, timeframe)
            swing_low   = await _recent_swing_low(session, ts_ms, timeframe)
            swing_high  = await _recent_swing_high(session, ts_ms, timeframe)

        results = {}

        if direction == "LONG":
            # Aggressive: entry_price - 1.0×ATR (tight, risks being swept)
            agg_stop = entry_price - atr * 1.0
            # If manipulation low exists, use it as floor (never above it)
            if manipulation_level:
                agg_stop = min(agg_stop, manipulation_level - atr * 0.3)

            # Balanced: below swing low (structural)
            bal_stop = (swing_low - atr * 0.2) if swing_low else (entry_price - atr * 1.5)

            # Conservative: below swing low - 2×ATR
            con_stop = (swing_low - atr * 0.5) if swing_low else (entry_price - atr * 2.5)

            results = {
                "AGGRESSIVE":   {"stop": round(agg_stop, 4), "basis": "ATR_1x_BELOW_ENTRY"},
                "BALANCED":     {"stop": round(bal_stop, 4), "basis": "BELOW_SWING_LOW"},
                "CONSERVATIVE": {"stop": round(con_stop, 4), "basis": "BELOW_SWING_LOW_BUFFER"},
            }

        elif direction == "SHORT":
            agg_stop = entry_price + atr * 1.0
            if manipulation_level:
                agg_stop = max(agg_stop, manipulation_level + atr * 0.3)

            bal_stop = (swing_high + atr * 0.2) if swing_high else (entry_price + atr * 1.5)
            con_stop = (swing_high + atr * 0.5) if swing_high else (entry_price + atr * 2.5)

            results = {
                "AGGRESSIVE":   {"stop": round(agg_stop, 4), "basis": "ATR_1x_ABOVE_ENTRY"},
                "BALANCED":     {"stop": round(bal_stop, 4), "basis": "ABOVE_SWING_HIGH"},
                "CONSERVATIVE": {"stop": round(con_stop, 4), "basis": "ABOVE_SWING_HIGH_BUFFER"},
            }

        return results
