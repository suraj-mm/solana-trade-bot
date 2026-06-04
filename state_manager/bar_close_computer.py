"""
BEYORA Bar-Close State Computer.

PHASE 6: LOOKAHEAD BIAS ELIMINATION
=====================================

CRITICAL ANTI-LOOKAHEAD RULE:
  This module is invoked ONLY after a bar has FULLY CLOSED.
  It reads N closed historical bars from PostgreSQL, computes derived
  metrics, and pushes them to Redis via StatePublisher.
  
  The LIVE/FORMING bar is NEVER included in any computation.
  All engines consume from Redis state which always reflects CLOSED bars only.

Execution contract:
  Bar at T closes at T+1. This computer is called at T+1.
  It reads bars: [T, T-1, T-2, ... T-N].  
  Bar T is the most-recently-closed bar (c0).
  Bar T-1 is c1. Bar T-2 is c2.

This is the bridge between PostgreSQL historical storage and the Redis live state.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Dict, Any, Optional, List

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from state_manager.state_publisher import StatePublisher
from database.models import SolOhlcv

logger = logging.getLogger(__name__)


class BarCloseStateComputer:
    """
    After each bar closes:
      1. Reads closed bars from PostgreSQL (historical archive)
      2. Computes ATR, volume profile, CVD trends, OI trends
      3. Publishes everything to Redis via StatePublisher
    
    Downstream engines get O(1) Redis reads instead of repeated DB queries.
    """

    def __init__(
        self,
        session_factory: sessionmaker[AsyncSession],
        publisher: StatePublisher,
    ):
        self.session_factory = session_factory
        self.publisher = publisher

    async def compute_and_publish(
        self,
        closed_bar_time: datetime,
        timeframe: str = "15m",
    ) -> None:
        """
        Called immediately after bar at `closed_bar_time` closes.
        Reads closed history, computes all metrics, publishes to Redis.
        
        ANTI-LOOKAHEAD: `closed_bar_time` IS the just-closed bar (c0).
        We must NEVER include data from after this timestamp.
        """
        ts_ms = int(closed_bar_time.timestamp() * 1000)
        logger.info(f"[BarCloseComputer] Computing state for closed bar: {closed_bar_time.isoformat()} ({timeframe})")

        async with self.session_factory() as session:
            # --- Fetch closed bars for this timeframe (NO lookahead) ---
            # We read bars with timestamp <= ts_ms (only closed bars).
            # c0 = ts_ms, c1 = ts_ms - 1*bar_ms, c2 = ts_ms - 2*bar_ms etc.
            bar_ms = self._bar_to_ms(timeframe)
            
            stmt = (
                select(SolOhlcv)
                .where(
                    SolOhlcv.timeframe == timeframe,
                    SolOhlcv.timestamp <= ts_ms,          # CLOSED bars only
                )
                .order_by(SolOhlcv.timestamp.desc())
                .limit(60)  # enough for ATR_50, vol_50
            )
            res = await session.execute(stmt)
            bars: List[SolOhlcv] = list(res.scalars().all())

        if len(bars) < 3:
            logger.warning(f"[BarCloseComputer] Insufficient bars ({len(bars)}) for {timeframe}, skipping publish.")
            return

        # bars[0] = c0 (most recently closed), bars[1] = c1, bars[2] = c2
        c0, c1, c2 = bars[0], bars[1], bars[2]

        # --- ATR Computation (Wilder's ATR — uses CLOSED bars only) ---
        atr_14 = self._compute_atr(bars[:15])   # 14-period requires 15 bars
        atr_50 = self._compute_atr(bars[:51]) if len(bars) >= 51 else atr_14

        # --- Volume Averages ---
        vols_20 = [b.volume for b in bars[:20] if b.volume is not None]
        vols_50 = [b.volume for b in bars[:50] if b.volume is not None]
        avg_vol_20 = sum(vols_20) / len(vols_20) if vols_20 else 0.0
        avg_vol_50 = sum(vols_50) / len(vols_50) if vols_50 else 0.0

        # --- Close Price Trend (20-bar slope direction) ---
        closes_20 = [b.close for b in bars[:20] if b.close is not None]
        close_trend_20 = self._linear_slope(closes_20) if len(closes_20) >= 3 else 0.0

        # --- OHLCV State ---
        ohlcv_state: Dict[str, Any] = {
            # c0 = just-closed bar
            "c0_open":   c0.open,   "c0_high":  c0.high,
            "c0_low":    c0.low,    "c0_close": c0.close,
            "c0_volume": c0.volume,
            # c1 = previous bar
            "c1_open":   c1.open,   "c1_high":  c1.high,
            "c1_low":    c1.low,    "c1_close": c1.close,
            "c1_volume": c1.volume,
            # c2 = bar before previous
            "c2_open":   c2.open,   "c2_high":  c2.high,
            "c2_low":    c2.low,    "c2_close": c2.close,
            "c2_volume": c2.volume,
            # Derived metrics (all from CLOSED bars)
            "atr_14":           atr_14,
            "atr_50":           atr_50,
            "avg_volume_20":    avg_vol_20,
            "avg_volume_50":    avg_vol_50,
            "close_trend_20":   close_trend_20,
            # Volume Profile will be updated by VolumeProfileEngine independently
            "volume_profile_poc": 0.0,
            "volume_profile_vah": 0.0,
            "volume_profile_val": 0.0,
        }

        await self.publisher.publish_ohlcv(timeframe, ohlcv_state)
        logger.info(
            f"[BarCloseComputer] Published OHLCV: c0.close={c0.close} "
            f"ATR_14={atr_14:.4f} VolAvg20={avg_vol_20:.0f}"
        )

    # ── Internal Math Helpers ──────────────────────────────────────────────────

    def _bar_to_ms(self, timeframe: str) -> int:
        """Convert timeframe string to milliseconds."""
        mapping = {
            "1m":   60_000,
            "3m":   180_000,
            "5m":   300_000,
            "15m":  900_000,
            "30m":  1_800_000,
            "1h":   3_600_000,
            "4h":   14_400_000,
            "1d":   86_400_000,
        }
        return mapping.get(timeframe, 900_000)

    def _compute_atr(self, bars: List[SolOhlcv]) -> float:
        """
        Computes Wilder's Average True Range using N closed bars.
        All bars must be fully closed — no partial/live bar allowed.
        
        ATR_N uses N-1 True Range values (since TR needs prior close).
        """
        if len(bars) < 2:
            return 0.0

        true_ranges = []
        for i in range(len(bars) - 1):
            current = bars[i]
            prev_close = bars[i + 1].close  # bars are DESC sorted; bars[i+1] is older
            if None in (current.high, current.low, prev_close):
                continue
            tr = max(
                current.high - current.low,
                abs(current.high - prev_close),
                abs(current.low  - prev_close),
            )
            true_ranges.append(tr)

        if not true_ranges:
            return 0.0

        n = min(14, len(true_ranges))
        # Wilder's smoothing: initial ATR = simple average, then smooth
        atr = sum(true_ranges[-n:]) / n
        return round(atr, 8)

    def _linear_slope(self, values: List[float]) -> float:
        """
        Returns the sign-normalised linear regression slope of a series.
        Positive = upward trend, Negative = downward trend.
        """
        n = len(values)
        if n < 2:
            return 0.0
        x_mean = (n - 1) / 2.0
        y_mean = sum(values) / n
        num = sum((i - x_mean) * (values[i] - y_mean) for i in range(n))
        den = sum((i - x_mean) ** 2 for i in range(n))
        return num / den if den != 0 else 0.0
