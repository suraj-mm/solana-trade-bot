"""
Retest Engine — Tier 9
========================
Detects and scores retest quality for trade planning.

A retest is when price returns to a key level after a structural event:
  - OB Retest: Price returns to an Order Block after a BOS
  - FVG Retest: Price enters a Fair Value Gap after move away
  - Structure Retest: Price retests a broken level (BOS level)
  - POC Retest: Price returns to Volume Profile Point of Control

Retest quality scoring:
  HIGH:   > 70 pts — Strong institutional retest
  MEDIUM: > 40 pts — Acceptable
  LOW:    ≤ 40 pts — Avoid or wait for better confirmation
"""
from __future__ import annotations
import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker
from database.models import SolOhlcv, SolOrderblock, SolFVG, SolBOS, SolSwingPoint

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RetestContext:
    retest_detected:   bool  = False
    retest_type:       str   = "NONE"  # OB | FVG | STRUCTURE | POC | NONE
    retest_level:      float = 0.0
    retest_quality:    str   = "LOW"
    retest_score:      float = 0.0
    distance_to_level: float = 999.0  # % from current price to retest level
    is_inside_zone:    bool  = False   # Price currently inside OB/FVG zone


class RetestEngine:
    """
    Scans for high-quality retest opportunities in the current timeframe.
    """

    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory

    async def compute(
        self,
        ts_ms: int,
        timeframe: str,
        direction: str,
    ) -> RetestContext:
        """Find best retest opportunity for given direction."""
        try:
            async with self.session_factory() as session:
                # Current price
                ohlcv = (await session.execute(
                    select(SolOhlcv)
                    .where(SolOhlcv.timeframe == timeframe, SolOhlcv.timestamp <= ts_ms)
                    .order_by(SolOhlcv.timestamp.desc())
                    .limit(1)
                )).scalars().first()

                if not ohlcv:
                    return RetestContext()

                price = ohlcv.close

                # ── Check OB retest ────────────────────────────────────────
                ob_type = "BULLISH_OB" if direction == "LONG" else "BEARISH_OB"
                ob = (await session.execute(
                    select(SolOrderblock)
                    .where(
                        SolOrderblock.timeframe == timeframe,
                        SolOrderblock.ob_type == ob_type,
                        SolOrderblock.mitigation_state.in_(["FRESH", "PARTIAL"]),
                        SolOrderblock.timestamp <= ts_ms,
                    )
                    .order_by(SolOrderblock.timestamp.desc())
                    .limit(1)
                )).scalars().first()

                if ob:
                    ob_mid = (ob.ob_high + ob.ob_low) / 2
                    dist_to_ob = abs(price - ob_mid) / price * 100
                    in_ob_zone = ob.ob_low <= price <= ob.ob_high

                    if in_ob_zone or dist_to_ob < 0.5:
                        score = 60.0
                        score += 20 if in_ob_zone else 0
                        score += 15 if ob.mitigation_state == "FRESH" else 0
                        score += 10 if ob.quality_score == "HIGH" else 0
                        quality = "HIGH" if score >= 70 else ("MEDIUM" if score >= 40 else "LOW")
                        return RetestContext(
                            retest_detected   = True,
                            retest_type       = "OB",
                            retest_level      = round(ob_mid, 4),
                            retest_quality    = quality,
                            retest_score      = min(100.0, score),
                            distance_to_level = round(dist_to_ob, 3),
                            is_inside_zone    = in_ob_zone,
                        )

                # ── Check FVG retest ───────────────────────────────────────
                fvg_type = "BULLISH_FVG" if direction == "LONG" else "BEARISH_FVG"
                fvg = (await session.execute(
                    select(SolFVG)
                    .where(
                        SolFVG.timeframe == timeframe,
                        SolFVG.fvg_type == fvg_type,
                        SolFVG.mitigation_state.in_(["UNMITIGATED", "PARTIAL"]),
                        SolFVG.timestamp <= ts_ms,
                    )
                    .order_by(SolFVG.timestamp.desc())
                    .limit(1)
                )).scalars().first()

                if fvg:
                    fvg_mid  = (fvg.fvg_high + fvg.fvg_low) / 2
                    dist_fvg = abs(price - fvg_mid) / price * 100
                    in_fvg   = fvg.fvg_low <= price <= fvg.fvg_high

                    if in_fvg or dist_fvg < 0.3:
                        score = 55.0
                        score += 20 if in_fvg else 0
                        score += 15 if fvg.mitigation_state == "UNMITIGATED" else 0
                        score += 10 if getattr(fvg, "quality_score", "") == "HIGH" else 0
                        quality = "HIGH" if score >= 70 else ("MEDIUM" if score >= 40 else "LOW")
                        return RetestContext(
                            retest_detected   = True,
                            retest_type       = "FVG",
                            retest_level      = round(fvg_mid, 4),
                            retest_quality    = quality,
                            retest_score      = min(100.0, score),
                            distance_to_level = round(dist_fvg, 3),
                            is_inside_zone    = in_fvg,
                        )

            return RetestContext()

        except Exception as exc:
            logger.warning(f"[Retest] Failed: {exc}")
            return RetestContext()
