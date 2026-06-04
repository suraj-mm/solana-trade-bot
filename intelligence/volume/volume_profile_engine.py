"""
Volume Profile Engine — Tier 6
================================
Computes session and composite volume profiles:
  POC  — Point of Control (highest volume price)
  VAH  — Value Area High (top of 70% volume zone)
  VAL  — Value Area Low (bottom of 70% volume zone)
  HVN  — High Volume Nodes (price magnets)
  LVN  — Low Volume Nodes (gaps, fastest price paths)

Profile types:
  SESSION   = last 96 bars of 15m (one day)
  COMPOSITE = last 480 bars (5 days)
"""
from __future__ import annotations

import json
import logging
import statistics
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.ext.asyncio import AsyncSession

from database.models import SolOhlcv, SolVolumeProfile
from utils.retry import async_retry

logger = logging.getLogger(__name__)

PROFILE_BUCKETS   = 100     # Price buckets for histogram
VALUE_AREA_PCT    = 0.70    # 70% of total volume = value area
SESSION_BARS      = 96      # 15m bars per day
COMPOSITE_BARS    = 480     # 5 days


@dataclass(frozen=True)
class VolumeProfileSnapshot:
    poc:                float = 0.0
    vah:                float = 0.0
    val:                float = 0.0
    value_area_width:   float = 0.0
    hvn_levels:         tuple = ()
    lvn_levels:         tuple = ()
    current_price:      float = 0.0
    price_vs_poc:       str   = "UNKNOWN"
    price_vs_va:        str   = "UNKNOWN"
    total_volume:       float = 0.0
    acceptance_above_poc: bool = False
    rejection_above_poc:  bool = False
    acceptance_below_poc: bool = False
    rejection_below_poc:  bool = False

    def nearest_hvn(self, price: float) -> Optional[float]:
        if not self.hvn_levels:
            return None
        return min(self.hvn_levels, key=lambda lvl: abs(lvl["price"] - price))["price"]

    def nearest_lvn_above(self, price: float) -> Optional[float]:
        above = [l for l in self.lvn_levels if l["price"] > price]
        return min(above, key=lambda l: l["price"])["price"] if above else None

    def nearest_lvn_below(self, price: float) -> Optional[float]:
        below = [l for l in self.lvn_levels if l["price"] < price]
        return max(below, key=lambda l: l["price"])["price"] if below else None


def _build_profile(rows: list) -> Optional[VolumeProfileSnapshot]:
    """Build volume profile from OHLCV rows."""
    if len(rows) < 10:
        return None

    closes = [r.close for r in rows]
    highs  = [r.high  for r in rows]
    lows   = [r.low   for r in rows]
    vols   = [r.volume for r in rows]

    price_min = min(lows)
    price_max = max(highs)
    if price_max <= price_min:
        return None

    # Build histogram
    bucket_size = (price_max - price_min) / PROFILE_BUCKETS
    histogram   = [0.0] * PROFILE_BUCKETS

    for i, row in enumerate(rows):
        # Distribute this bar's volume across price range
        bar_low  = row.low
        bar_high = row.high
        bar_vol  = row.volume
        bar_range = max(bar_high - bar_low, bucket_size * 0.1)

        b_start = max(0, int((bar_low - price_min) / bucket_size))
        b_end   = min(PROFILE_BUCKETS - 1, int((bar_high - price_min) / bucket_size))
        n_bkts  = max(b_end - b_start + 1, 1)

        for b in range(b_start, b_end + 1):
            histogram[b] += bar_vol / n_bkts

    total_volume = sum(histogram)
    if total_volume == 0:
        return None

    # POC: bucket with max volume
    poc_bucket = histogram.index(max(histogram))
    poc = price_min + (poc_bucket + 0.5) * bucket_size

    # Value Area: expand from POC until 70% of volume captured
    va_volume = 0.0
    target_va = total_volume * VALUE_AREA_PCT
    va_low_bucket  = poc_bucket
    va_high_bucket = poc_bucket
    va_volume += histogram[poc_bucket]

    while va_volume < target_va:
        # Expand the side with more volume
        up_vol   = histogram[va_high_bucket + 1] if va_high_bucket < PROFILE_BUCKETS - 1 else 0
        down_vol = histogram[va_low_bucket - 1]  if va_low_bucket > 0 else 0

        if up_vol >= down_vol and va_high_bucket < PROFILE_BUCKETS - 1:
            va_high_bucket += 1
            va_volume += up_vol
        elif va_low_bucket > 0:
            va_low_bucket -= 1
            va_volume += down_vol
        else:
            break

    vah = price_min + (va_high_bucket + 1) * bucket_size
    val = price_min + va_low_bucket * bucket_size

    # HVN: buckets with volume > 1.5x mean
    mean_vol = statistics.mean(histogram)
    hvn_levels = []
    lvn_levels = []
    for b, vol in enumerate(histogram):
        price = price_min + (b + 0.5) * bucket_size
        if vol > mean_vol * 1.5:
            hvn_levels.append({"price": round(price, 4), "volume": round(vol, 2),
                                "strength": round(vol / total_volume, 4)})
        elif vol < mean_vol * 0.4:
            lvn_levels.append({"price": round(price, 4), "volume": round(vol, 2),
                                "gap_size": round((mean_vol - vol) / mean_vol, 4)})

    # Sort by strength
    hvn_levels.sort(key=lambda x: -x["strength"])
    lvn_levels.sort(key=lambda x: -x["gap_size"])

    # Current price context
    current_price = closes[-1]
    price_vs_poc  = "ABOVE_POC" if current_price > poc else ("AT_POC" if abs(current_price - poc) < bucket_size else "BELOW_POC")
    price_vs_va   = "IN_VALUE"  if val <= current_price <= vah else ("ABOVE_VALUE" if current_price > vah else "BELOW_VALUE")

    # Last 5 bars acceptance/rejection
    last5_closes = closes[-5:]
    acc_above = all(c > poc for c in last5_closes)
    rej_above = (max(highs[-5:]) > poc) and (last5_closes[-1] < poc)
    acc_below = all(c < poc for c in last5_closes)
    rej_below = (min(lows[-5:]) < poc) and (last5_closes[-1] > poc)

    return VolumeProfileSnapshot(
        poc                = round(poc, 4),
        vah                = round(vah, 4),
        val                = round(val, 4),
        value_area_width   = round(vah - val, 4),
        hvn_levels         = tuple(hvn_levels[:5]),
        lvn_levels         = tuple(lvn_levels[:5]),
        current_price      = current_price,
        price_vs_poc       = price_vs_poc,
        price_vs_va        = price_vs_va,
        total_volume       = round(total_volume, 2),
        acceptance_above_poc = acc_above,
        rejection_above_poc  = rej_above,
        acceptance_below_poc = acc_below,
        rejection_below_poc  = rej_below,
    )


class VolumeProfileEngine:
    """Tier 6: Session and composite volume profiles."""

    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory

    async def process_latest(
        self,
        timestamp: datetime,
        timeframe: str = "15m",
        **kwargs,
    ) -> dict[str, Optional[VolumeProfileSnapshot]]:
        ts_ms = int(timestamp.timestamp() * 1000)
        results: dict[str, Optional[VolumeProfileSnapshot]] = {
            "session": None, "composite": None
        }

        async with self.session_factory() as session:
            for profile_type, n_bars in [("SESSION", SESSION_BARS), ("COMPOSITE", COMPOSITE_BARS)]:
                rows = list((await session.execute(
                    select(SolOhlcv)
                    .where(SolOhlcv.timeframe == timeframe, SolOhlcv.timestamp <= ts_ms)
                    .order_by(SolOhlcv.timestamp.desc())
                    .limit(n_bars)
                )).scalars().all())
                rows.reverse()

                snap = _build_profile(rows)
                if snap:
                    results[profile_type.lower()] = snap
                    await self._persist(ts_ms, timeframe, profile_type, snap, n_bars)

        if results["session"]:
            s = results["session"]
            logger.info(
                f"[VolumeProfile] SESSION poc={s.poc:.4f} vah={s.vah:.4f} "
                f"val={s.val:.4f} price_vs={s.price_vs_poc}"
            )
        return results

    @async_retry(retries=3, delay=1.0)
    async def _persist(
        self,
        ts_ms: int,
        timeframe: str,
        profile_type: str,
        snap: VolumeProfileSnapshot,
        n_bars: int,
    ) -> None:
        async with self.session_factory() as session:
            rec = SolVolumeProfile(
                timestamp         = ts_ms,
                timeframe         = timeframe,
                profile_type      = profile_type,
                poc               = snap.poc,
                vah               = snap.vah,
                val               = snap.val,
                value_area_width  = snap.value_area_width,
                hvn_levels        = json.dumps(list(snap.hvn_levels)),
                lvn_levels        = json.dumps(list(snap.lvn_levels)),
                current_price     = snap.current_price,
                price_vs_poc      = snap.price_vs_poc,
                price_vs_va       = snap.price_vs_va,
                total_volume      = snap.total_volume,
                profile_bars      = n_bars,
                profile_start_ts  = ts_ms - n_bars * 15 * 60 * 1000,
                acceptance_above_poc = snap.acceptance_above_poc,
                rejection_above_poc  = snap.rejection_above_poc,
                acceptance_below_poc = snap.acceptance_below_poc,
                rejection_below_poc  = snap.rejection_below_poc,
            )
            await session.merge(rec)
            await session.commit()
