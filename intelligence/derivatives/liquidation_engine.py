"""
Liquidation Engine — Tier 7
==============================
Estimates liquidation cascade levels and risk from OI + funding + price.

Liquidation levels are POWERFUL directional catalysts:
  - When price approaches a heavy long liquidation cluster → cascade SHORT
  - When price approaches a heavy short liquidation cluster → cascade LONG

Leverage estimation:
  avg_leverage ≈ 8x (market average, refined by funding extremes)
  10x long liquidated at: entry * (1 - 1/10) = entry - 10%
   5x long liquidated at: entry * (1 - 1/5)  = entry - 20%
   3x long liquidated at: entry * (1 - 1/3)  = entry - 33%
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.ext.asyncio import AsyncSession

from database.models import SolFeatureStore, SolOhlcv, SolLiquidationEstimate
from utils.retry import async_retry

logger = logging.getLogger(__name__)

AVG_LEVERAGE_DEFAULT = 8.0   # Market average leverage assumption


@dataclass(frozen=True)
class LiquidationSnapshot:
    long_liq_level_1:      Optional[float] = None  # 10x liquidation
    long_liq_level_2:      Optional[float] = None  # 5x liquidation
    long_liq_level_3:      Optional[float] = None  # 3x liquidation
    short_liq_level_1:     Optional[float] = None
    short_liq_level_2:     Optional[float] = None
    short_liq_level_3:     Optional[float] = None
    long_liq_risk:         str             = "LOW"
    short_liq_risk:        str             = "LOW"
    nearest_liq_side:      str             = "NONE"
    nearest_liq_price:     Optional[float] = None
    nearest_liq_distance:  float           = 100.0
    long_cascade_potential:  float         = 0.0
    short_cascade_potential: float         = 0.0
    estimated_oi_at_risk:    float         = 0.0
    estimated_liq_volume:    float         = 0.0
    estimated_leverage_avg:  float         = AVG_LEVERAGE_DEFAULT
    leverage_stress_level:   str           = "NORMAL"

    def to_db_dict(self) -> dict:
        return {
            "long_liq_level_1":       self.long_liq_level_1,
            "long_liq_level_2":       self.long_liq_level_2,
            "long_liq_level_3":       self.long_liq_level_3,
            "short_liq_level_1":      self.short_liq_level_1,
            "short_liq_level_2":      self.short_liq_level_2,
            "short_liq_level_3":      self.short_liq_level_3,
            "long_liq_risk":          self.long_liq_risk,
            "short_liq_risk":         self.short_liq_risk,
            "nearest_liq_side":       self.nearest_liq_side,
            "nearest_liq_price":      self.nearest_liq_price,
            "nearest_liq_distance":   self.nearest_liq_distance,
            "long_cascade_potential":  self.long_cascade_potential,
            "short_cascade_potential": self.short_cascade_potential,
            "estimated_oi_at_risk":   self.estimated_oi_at_risk,
            "estimated_liq_volume":   self.estimated_liq_volume,
            "estimated_leverage_avg": self.estimated_leverage_avg,
            "leverage_stress_level":  self.leverage_stress_level,
        }


NULL_LIQUIDATION_SNAPSHOT = LiquidationSnapshot()


class LiquidationEngine:
    """Tier 7: Estimates liquidation cascade levels from OI + leverage + price."""

    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory

    async def process_latest(
        self,
        timestamp: datetime,
        timeframe: str = "15m",
        **kwargs,
    ) -> LiquidationSnapshot:
        ts_ms = int(timestamp.timestamp() * 1000)
        try:
            async with self.session_factory() as session:
                # Current OHLCV
                ohlcv = (await session.execute(
                    select(SolOhlcv)
                    .where(SolOhlcv.timeframe == timeframe, SolOhlcv.timestamp <= ts_ms)
                    .order_by(SolOhlcv.timestamp.desc())
                    .limit(1)
                )).scalars().first()

                # Feature store (OI + funding)
                fs = (await session.execute(
                    select(SolFeatureStore)
                    .where(SolFeatureStore.timestamp <= ts_ms)
                    .order_by(SolFeatureStore.timestamp.desc())
                    .limit(1)
                )).scalars().first()

            if not ohlcv:
                return NULL_LIQUIDATION_SNAPSHOT

            price = ohlcv.close
            oi    = getattr(fs, "oi", 0.0) or 0.0
            fr    = getattr(fs, "funding_rate", 0.0) or 0.0

            # ── Leverage estimation ────────────────────────────────────────
            # High positive funding = overleveraged longs
            # High negative funding = overleveraged shorts
            if abs(fr) > 0.002:
                avg_leverage = 15.0
            elif abs(fr) > 0.001:
                avg_leverage = 10.0
            elif abs(fr) > 0.0005:
                avg_leverage = 8.0
            else:
                avg_leverage = 5.0

            # ── Liquidation Levels ─────────────────────────────────────────
            # Long liquidation levels (below current price)
            ll1 = price * (1 - 1/10)   # 10x longs
            ll2 = price * (1 - 1/5)    # 5x longs
            ll3 = price * (1 - 1/3)    # 3x longs

            # Short liquidation levels (above current price)
            sl1 = price * (1 + 1/10)
            sl2 = price * (1 + 1/5)
            sl3 = price * (1 + 1/3)

            # ── Risk Classification ────────────────────────────────────────
            # Risk = how close is price to triggering liquidations?
            long_dist_pct  = abs(price - ll1) / price * 100
            short_dist_pct = abs(sl1 - price) / price * 100

            long_liq_risk  = "HIGH" if long_dist_pct < 3 else ("MEDIUM" if long_dist_pct < 7 else "LOW")
            short_liq_risk = "HIGH" if short_dist_pct < 3 else ("MEDIUM" if short_dist_pct < 7 else "LOW")

            # ── Nearest Liquidation Magnet ─────────────────────────────────
            dist_to_long_liq  = abs(price - ll1) / price * 100
            dist_to_short_liq = abs(sl1 - price) / price * 100

            if dist_to_long_liq < dist_to_short_liq:
                nearest_side  = "LONG"
                nearest_price = ll1
                nearest_dist  = dist_to_long_liq
            else:
                nearest_side  = "SHORT"
                nearest_price = sl1
                nearest_dist  = dist_to_short_liq

            # ── Cascade Potential ──────────────────────────────────────────
            # High OI + high leverage + price near liq level = high cascade
            oi_factor = min(oi / 1_000_000, 1.0) if oi > 0 else 0.1
            lev_factor = avg_leverage / 20.0

            long_cascade  = min(100.0, oi_factor * lev_factor * (10.0 / max(dist_to_long_liq, 0.1)) * 100)
            short_cascade = min(100.0, oi_factor * lev_factor * (10.0 / max(dist_to_short_liq, 0.1)) * 100)

            # ── OI at Risk Estimate ────────────────────────────────────────
            oi_at_risk = oi * 0.15 if oi > 0 else 0   # ~15% of OI at leveraged positions
            liq_vol    = oi_at_risk / price if price > 0 else 0

            # ── Leverage Stress ────────────────────────────────────────────
            if abs(fr) > 0.001:
                stress = "HIGH"
            elif abs(fr) > 0.0005:
                stress = "ELEVATED"
            else:
                stress = "NORMAL"

            snap = LiquidationSnapshot(
                long_liq_level_1       = round(ll1, 4),
                long_liq_level_2       = round(ll2, 4),
                long_liq_level_3       = round(ll3, 4),
                short_liq_level_1      = round(sl1, 4),
                short_liq_level_2      = round(sl2, 4),
                short_liq_level_3      = round(sl3, 4),
                long_liq_risk          = long_liq_risk,
                short_liq_risk         = short_liq_risk,
                nearest_liq_side       = nearest_side,
                nearest_liq_price      = round(nearest_price, 4),
                nearest_liq_distance   = round(nearest_dist, 2),
                long_cascade_potential  = round(long_cascade, 1),
                short_cascade_potential = round(short_cascade, 1),
                estimated_oi_at_risk   = round(oi_at_risk, 2),
                estimated_liq_volume   = round(liq_vol, 2),
                estimated_leverage_avg = avg_leverage,
                leverage_stress_level  = stress,
            )
            await self._persist(ts_ms, timeframe, snap)
            logger.info(
                f"[Liquidation] long_liq={ll1:.2f} ({long_liq_risk}) "
                f"short_liq={sl1:.2f} ({short_liq_risk}) nearest={nearest_side}"
            )
            return snap

        except Exception as exc:
            logger.error(f"[Liquidation] Failed: {exc}", exc_info=True)
            return NULL_LIQUIDATION_SNAPSHOT

    @async_retry(retries=3, delay=1.0)
    async def _persist(self, ts_ms: int, timeframe: str, snap: LiquidationSnapshot) -> None:
        async with self.session_factory() as session:
            rec = SolLiquidationEstimate(timestamp=ts_ms, timeframe=timeframe, **snap.to_db_dict())
            await session.merge(rec)
            await session.commit()
