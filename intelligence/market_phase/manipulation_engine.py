"""
Manipulation Engine — Engineered Move Detector
===============================================
BEYORA Phase 1.1 — Tier 1 Sub-Engine

Detects engineered, pre-directional price moves:
  - Stop hunts (sweep of liquidity pools with quick reversal)
  - False breakouts / false breakdowns
  - Inducement (retail entry traps set by smart money)
  - Equal highs / Equal lows hunts

Classification:
  BULLISH manipulation: hunt lows → price reverses UP
    Interpretation: institutions needed liquidity (stop orders below lows)
    to fill their long positions. After sweep is complete, price rockets up.
    This is THE signal to go LONG.

  BEARISH manipulation: hunt highs → price reverses DOWN
    Interpretation: institutions needed sell-side liquidity (buy stops above
    highs) to fill their short positions. After sweep, price drops hard.
    This is THE signal to go SHORT.

Key insight: Manipulation is NOT random. It is PREDICTABLE.
The direction AFTER manipulation is almost always opposite to the sweep.
"""
from __future__ import annotations

import logging
import statistics
from datetime import datetime
from typing import Any, List, Optional, Tuple

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from database.models import SolOhlcv, SolFeatureStore, SolManipulation, SolLiquidityPool
from utils.retry import async_retry

logger = logging.getLogger(__name__)

LOOKBACK_BARS       = 50
MIN_BARS            = 10
EQUAL_TOLERANCE_PCT = 0.0015  # 0.15% — equal highs/lows tolerance
SWEEP_REVERSAL_BARS = 3       # Reversal must occur within 3 bars of sweep
MIN_SWEEP_SIZE_ATR  = 0.5     # Sweep must be at least 0.5 ATR to count
VOLUME_SPIKE_MULT   = 1.5     # Volume on sweep candle must be elevated
REENTRY_MAX_BARS    = 5       # False break must re-enter range within 5 bars


class ManipulationEngine:
    """
    Engineered move detector.

    Produces manipulation_score (0-100) and hunt_complete flag.
    When hunt_complete=True + reversal_confirmed=True, this is the
    highest-probability entry signal in the system.

    The manipulation reversal IS the trade entry — not a warning.
    """

    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory

    async def process_latest(
        self, timestamp: datetime, timeframe: str = "15m"
    ) -> None:
        ts_ms = int(timestamp.timestamp() * 1000)

        async with self.session_factory() as session:
            candles = await self._fetch_candles(session, ts_ms, timeframe, LOOKBACK_BARS)
            if len(candles) < MIN_BARS:
                return
            fs = await self._fetch_features(session, ts_ms)
            liq_pools = await self._fetch_liquidity_pools(session, ts_ms, timeframe)

        atr     = fs.atr if fs and fs.atr else self._estimate_atr(candles)
        avg_vol = statistics.mean(c.volume for c in candles)
        cvd     = fs.cvd if fs and fs.cvd is not None else 0.0

        # ── Find Equal Highs / Equal Lows (Inducement Levels) ────────────
        equal_highs, equal_lows = self._find_equal_levels(candles, atr)

        # ── Detect Stop Hunt (Sweep + Reversal) ───────────────────────────
        sweep_result = self._detect_stop_hunt(candles, atr, avg_vol)
        sweep_type   = sweep_result.get("type")       # BULLISH | BEARISH | None
        swept_level  = sweep_result.get("level")
        hunt_candle  = sweep_result.get("hunt_ts")
        vol_spike    = sweep_result.get("vol_spike", False)

        # ── Detect False Breakout / Breakdown ────────────────────────────
        fb_result  = self._detect_false_break(candles, atr, avg_vol)
        false_up   = fb_result.get("false_breakout", False)
        false_down = fb_result.get("false_breakdown", False)
        false_level = fb_result.get("level")
        reentry_bars = fb_result.get("reentry_bars")

        # ── CVD Reversal (key confirmation) ──────────────────────────────
        # CVD must reverse after the manipulation sweep
        cvd_reversal = False
        if sweep_type == "BULLISH" and cvd > 0:
            cvd_reversal = True   # After downside hunt, CVD turned positive
        elif sweep_type == "BEARISH" and cvd < 0:
            cvd_reversal = True   # After upside hunt, CVD turned negative

        # ── Hunt Complete? ────────────────────────────────────────────────
        hunt_complete = bool(
            sweep_type is not None
            and (vol_spike or false_up or false_down)
            and cvd_reversal
        )

        # ── Reversal Confirmed? ───────────────────────────────────────────
        reversal_confirmed = False
        reversal_direction = None
        if hunt_complete and len(candles) >= 3:
            last_3 = candles[-3:]
            if sweep_type == "BULLISH":
                reversal_confirmed = all(c.close >= c.open for c in last_3[-2:])
                reversal_direction = "BULLISH"
            elif sweep_type == "BEARISH":
                reversal_confirmed = all(c.close <= c.open for c in last_3[-2:])
                reversal_direction = "BEARISH"

        # ── Inducement Level ─────────────────────────────────────────────
        inducement_detected = bool(equal_highs or equal_lows)
        inducement_high = equal_highs[0] if equal_highs else None
        inducement_low  = equal_lows[0]  if equal_lows  else None
        inducement_level = swept_level

        # ── Manipulation Classification ───────────────────────────────────
        if sweep_type:
            manip_type = sweep_type
        elif false_up:
            manip_type = "BEARISH"
        elif false_down:
            manip_type = "BULLISH"
        else:
            manip_type = "NONE"

        # ── Score ─────────────────────────────────────────────────────────
        score = 0.0
        if sweep_type:         score += 35
        if vol_spike:          score += 15
        if cvd_reversal:       score += 20
        if hunt_complete:      score += 15
        if reversal_confirmed: score += 15
        if inducement_detected: score += 10
        if false_up or false_down: score += 10

        manipulation_score = min(score, 100.0)
        manip_prob = manipulation_score / 100.0

        await self._persist({
            "timestamp":               ts_ms,
            "timeframe":               timeframe,
            "manipulation_score":      manipulation_score,
            "manipulation_probability": manip_prob,
            "manipulation_type":       manip_type,
            "inducement_detected":     inducement_detected,
            "inducement_high":         inducement_high,
            "inducement_low":          inducement_low,
            "inducement_level":        round(inducement_level, 3) if inducement_level else None,
            "hunt_complete":           hunt_complete,
            "hunt_candle_timestamp":   hunt_candle,
            "sweep_volume_spike":      vol_spike,
            "cvd_reversal":            cvd_reversal,
            "false_breakout":          false_up,
            "false_breakdown":         false_down,
            "breakout_level":          round(false_level, 3) if false_level else None,
            "reentry_bars":            reentry_bars,
            "reversal_confirmed":      reversal_confirmed,
            "reversal_direction":      reversal_direction,
        })

        logger.info(
            f"[Manipulation] {timeframe} ts={ts_ms} "
            f"Score={manipulation_score:.1f} Type={manip_type} "
            f"Hunt={'COMPLETE' if hunt_complete else 'PENDING'} "
            f"Reversal={'YES' if reversal_confirmed else 'NO'}"
        )

    # ── Detection Logic ───────────────────────────────────────────────────

    def _find_equal_levels(
        self, candles: List[SolOhlcv], atr: float
    ) -> Tuple[List[float], List[float]]:
        """
        Find clusters of equal highs and equal lows.
        These are inducement levels — smart money targets to sweep.
        """
        tolerance = atr * 0.3
        highs = [c.high for c in candles[-30:]]
        lows  = [c.low  for c in candles[-30:]]

        equal_highs: List[float] = []
        equal_lows:  List[float] = []

        # Equal highs: two or more highs within tolerance
        for i, h in enumerate(highs):
            matches = [h2 for h2 in highs[i+1:] if abs(h2 - h) <= tolerance]
            if len(matches) >= 1:
                equal_highs.append(round((h + statistics.mean(matches)) / 2, 3))

        # Equal lows
        for i, lo in enumerate(lows):
            matches = [l2 for l2 in lows[i+1:] if abs(l2 - lo) <= tolerance]
            if len(matches) >= 1:
                equal_lows.append(round((lo + statistics.mean(matches)) / 2, 3))

        return list(set(equal_highs)), list(set(equal_lows))

    def _detect_stop_hunt(
        self, candles: List[SolOhlcv], atr: float, avg_vol: float
    ) -> dict:
        """
        Detect stop hunt: price sweeps a level, then reverses.

        A stop hunt is complete when:
        1. Price breaks a prior high/low (triggering stops)
        2. Price closes back below/above that level within 1-3 bars
        3. Volume on the sweep candle is elevated
        """
        if len(candles) < 10:
            return {}

        # Define prior range from candles[-15:-3]
        anchor = candles[-15:-3]
        prior_high = max(c.high for c in anchor)
        prior_low  = min(c.low  for c in anchor)

        # Check last 5 bars for sweep behavior
        recent = candles[-5:]
        for i, c in enumerate(recent):
            # Bearish hunt: spike above prior high, closes back below
            if (c.high > prior_high + atr * MIN_SWEEP_SIZE_ATR
                    and c.close < prior_high):
                return {
                    "type":      "BEARISH",
                    "level":     prior_high,
                    "hunt_ts":   c.timestamp,
                    "vol_spike": c.volume > avg_vol * VOLUME_SPIKE_MULT,
                }
            # Bullish hunt: spike below prior low, closes back above
            if (c.low < prior_low - atr * MIN_SWEEP_SIZE_ATR
                    and c.close > prior_low):
                return {
                    "type":      "BULLISH",
                    "level":     prior_low,
                    "hunt_ts":   c.timestamp,
                    "vol_spike": c.volume > avg_vol * VOLUME_SPIKE_MULT,
                }

        return {}

    def _detect_false_break(
        self, candles: List[SolOhlcv], atr: float, avg_vol: float
    ) -> dict:
        """
        Detect false breakout / false breakdown.

        A false break occurs when:
        1. Price closes beyond a structural level
        2. Price then closes back inside within REENTRY_MAX_BARS
        """
        if len(candles) < REENTRY_MAX_BARS + 5:
            return {}

        anchor = candles[-20:-REENTRY_MAX_BARS-1]
        if not anchor:
            return {}

        level_high = max(c.high for c in anchor)
        level_low  = min(c.low  for c in anchor)

        check = candles[-REENTRY_MAX_BARS-1:]

        # False breakout: closed above level_high, then returned below
        for i, c in enumerate(check[:-1]):
            if c.close > level_high:
                # Check if any subsequent bar closes back below
                for j, c2 in enumerate(check[i+1:], 1):
                    if c2.close < level_high and j <= REENTRY_MAX_BARS:
                        return {
                            "false_breakout": True,
                            "level":          level_high,
                            "reentry_bars":   j,
                        }

        # False breakdown: closed below level_low, then returned above
        for i, c in enumerate(check[:-1]):
            if c.close < level_low:
                for j, c2 in enumerate(check[i+1:], 1):
                    if c2.close > level_low and j <= REENTRY_MAX_BARS:
                        return {
                            "false_breakdown": True,
                            "level":           level_low,
                            "reentry_bars":    j,
                        }

        return {}

    # ── Helpers ───────────────────────────────────────────────────────────

    async def _fetch_candles(
        self, session: AsyncSession, ts_ms: int, tf: str, limit: int
    ) -> List[SolOhlcv]:
        stmt = (
            select(SolOhlcv)
            .where(SolOhlcv.timeframe == tf, SolOhlcv.timestamp <= ts_ms)
            .order_by(SolOhlcv.timestamp.desc())
            .limit(limit)
        )
        result = await session.execute(stmt)
        return list(reversed(result.scalars().all()))

    async def _fetch_features(
        self, session: AsyncSession, ts_ms: int
    ) -> Optional[SolFeatureStore]:
        stmt = (
            select(SolFeatureStore)
            .where(SolFeatureStore.timestamp <= ts_ms)
            .order_by(SolFeatureStore.timestamp.desc())
            .limit(1)
        )
        result = await session.execute(stmt)
        return result.scalars().first()

    async def _fetch_liquidity_pools(
        self, session: AsyncSession, ts_ms: int, tf: str
    ) -> list:
        """Fetch recent liquidity pools for inducement level identification."""
        try:
            lookback = ts_ms - (4 * 60 * 60 * 1000)  # 4 hours back
            stmt = (
                select(SolLiquidityPool)
                .where(
                    SolLiquidityPool.timeframe == tf,
                    SolLiquidityPool.timestamp >= lookback,
                    SolLiquidityPool.swept == False,
                )
                .order_by(SolLiquidityPool.strength.desc())
                .limit(5)
            )
            result = await session.execute(stmt)
            return result.scalars().all()
        except Exception:
            return []

    def _estimate_atr(self, candles: List[SolOhlcv]) -> float:
        if len(candles) < 2:
            return 1.0
        return statistics.mean(abs(c.high - c.low) for c in candles[-14:])

    @async_retry(retries=3, delay=1.0)
    async def _persist(self, data: dict[str, Any]) -> None:
        async with self.session_factory() as session:
            record = SolManipulation(**{k: v for k, v in data.items()})
            record.created_at = datetime.utcnow()
            await session.merge(record)
            await session.commit()
