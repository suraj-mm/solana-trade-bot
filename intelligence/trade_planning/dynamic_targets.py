"""
Dynamic Targets Engine — Tier 9
==================================
Computes TP1, TP2, TP3 for trade plans.

Target hierarchy:
  TP1 = nearest unswept liquidity pool (1R minimum required)
  TP2 = next major structural level (2R minimum)
  TP3 = HTF target (liquidity pool on 1H/4H, 3R+)

All targets computed at plan creation. NEVER adjusted after lock.
"""
from __future__ import annotations
import logging
from typing import Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker
from database.models import SolOhlcv, SolLiquidityPool, SolSwingPoint

logger = logging.getLogger(__name__)


async def _liquidity_pools_in_direction(
    session: AsyncSession,
    ts_ms: int,
    timeframe: str,
    direction: str,
    current_price: float,
) -> list[float]:
    """Returns up to 5 unswept liquidity pool levels in the trade direction."""
    if direction == "LONG":
        stmt = (
            select(SolLiquidityPool)
            .where(
                SolLiquidityPool.timeframe == timeframe,
                SolLiquidityPool.is_swept == False,
                SolLiquidityPool.level > current_price,
            )
            .order_by(SolLiquidityPool.level.asc())
            .limit(5)
        )
    else:
        stmt = (
            select(SolLiquidityPool)
            .where(
                SolLiquidityPool.timeframe == timeframe,
                SolLiquidityPool.is_swept == False,
                SolLiquidityPool.level < current_price,
            )
            .order_by(SolLiquidityPool.level.desc())
            .limit(5)
        )
    rows = list((await session.execute(stmt)).scalars().all())
    return [r.level for r in rows]


async def _swing_targets_in_direction(
    session: AsyncSession,
    ts_ms: int,
    timeframe: str,
    direction: str,
    current_price: float,
) -> list[float]:
    """Returns swing high/low levels as structural targets."""
    pt = "HIGH" if direction == "LONG" else "LOW"
    op = SolSwingPoint.price > current_price if direction == "LONG" else SolSwingPoint.price < current_price
    stmt = (
        select(SolSwingPoint)
        .where(
            SolSwingPoint.timeframe == timeframe,
            SolSwingPoint.point_type == pt,
            op,
        )
        .order_by(SolSwingPoint.price.asc() if direction == "LONG" else SolSwingPoint.price.desc())
        .limit(5)
    )
    rows = list((await session.execute(stmt)).scalars().all())
    return [r.price for r in rows]


class DynamicTargetsEngine:
    """
    Computes TP1/TP2/TP3 based on liquidity pools and structural levels.
    Enforces minimum R:R requirements:
      TP1 >= 1.0R, TP2 >= 2.0R, TP3 >= 3.0R
    """

    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory

    async def compute_targets(
        self,
        ts_ms: int,
        timeframe: str,
        direction: str,
        entry_price: float,
        stop_loss: float,
    ) -> dict[str, dict]:
        """
        Returns: {
          "tp1": {"price": float, "basis": str, "rr": float} | None,
          "tp2": {"price": float, "basis": str, "rr": float} | None,
          "tp3": {"price": float, "basis": str, "rr": float} | None,
        }
        """
        risk = abs(entry_price - stop_loss)
        if risk <= 0:
            return {"tp1": None, "tp2": None, "tp3": None}

        async with self.session_factory() as session:
            liq_levels  = await _liquidity_pools_in_direction(session, ts_ms, timeframe, direction, entry_price)
            swing_levels = await _swing_targets_in_direction(session, ts_ms, timeframe, direction, entry_price)

        # Combine and filter by minimum R:R
        all_targets = []

        for lvl in liq_levels:
            rr = abs(lvl - entry_price) / risk
            if rr >= 0.8:
                all_targets.append({"price": lvl, "basis": "LIQUIDITY_POOL", "rr": rr})

        for lvl in swing_levels:
            rr = abs(lvl - entry_price) / risk
            if rr >= 0.8:
                all_targets.append({"price": lvl, "basis": "STRUCTURAL_LEVEL", "rr": rr})

        # Sort by distance (nearest first)
        if direction == "LONG":
            all_targets.sort(key=lambda t: t["price"])
        else:
            all_targets.sort(key=lambda t: -t["price"])

        # Round all prices
        for t in all_targets:
            t["price"] = round(t["price"], 4)
            t["rr"]    = round(t["rr"], 2)

        # Assign TP1, TP2, TP3 — enforce minimum R:R thresholds
        tp1 = next((t for t in all_targets if t["rr"] >= 1.0), None)
        tp2 = next((t for t in all_targets if t["rr"] >= 2.0 and t != tp1), None)
        tp3 = next((t for t in all_targets if t["rr"] >= 3.0 and t not in (tp1, tp2)), None)

        # Fallback: if no liquidity targets, use ATR multiples
        if not tp1:
            mult = 1.5 if direction == "LONG" else -1.5
            tp1 = {"price": round(entry_price + risk * 1.5 * (1 if direction == "LONG" else -1), 4),
                   "basis": "ATR_FALLBACK_1.5R", "rr": 1.5}
        if not tp2:
            tp2 = {"price": round(entry_price + risk * 2.5 * (1 if direction == "LONG" else -1), 4),
                   "basis": "ATR_FALLBACK_2.5R", "rr": 2.5}
        if not tp3:
            tp3 = {"price": round(entry_price + risk * 4.0 * (1 if direction == "LONG" else -1), 4),
                   "basis": "ATR_FALLBACK_4R", "rr": 4.0}

        return {"tp1": tp1, "tp2": tp2, "tp3": tp3}
