"""
Accumulation Engine — Wyckoff Schematic Detector
=================================================
BEYORA Phase 1.1 — Tier 1 Sub-Engine

Detects institutional accumulation using the Wyckoff Accumulation Schematic:
  Phase A: Stopping the prior downtrend (PS, SC, AR)
  Phase B: Building a cause (ST, secondary tests)
  Phase C: Testing (Spring, Shakeout)
  Phase D: Mark up begins (SoS, LPS)
  Phase E: Trending phase

Key principle: Accumulation is SILENT. High-volume absorption on the
downside with price refusing to break lower = institutions buying.
"""
from __future__ import annotations

import logging
import statistics
from datetime import datetime
from typing import Any, List, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from database.models import SolOhlcv, SolFeatureStore, SolAccumulation
from utils.retry import async_retry

logger = logging.getLogger(__name__)

# ── Configuration ─────────────────────────────────────────────────────────────

LOOKBACK_BARS   = 80     # Bars for Wyckoff pattern recognition
MIN_BARS        = 15     # Minimum bars to attempt detection
VOLUME_SPIKE_MULT = 2.0  # Volume must be >2× average to qualify as SC/BC
RANGE_LOOKBACK  = 30     # Bars to define the current range
SPRING_TOLERANCE = 0.003 # Spring must violate range low by < 0.3% to count


class AccumulationEngine:
    """
    Wyckoff Accumulation Schematic detector.

    Scores each bar for accumulation evidence. Tracks Wyckoff sub-events
    (PS, SC, AR, ST, Spring, SoS, LPS) and produces an accumulation_score.

    High score (>70) + spring_detected → high-probability long setup context.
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

        atr      = fs.atr  if fs and fs.atr  else self._estimate_atr(candles)
        avg_vol  = statistics.mean(c.volume for c in candles)
        cvd      = fs.cvd  if fs and fs.cvd  is not None else 0.0

        # ── Detect Range ──────────────────────────────────────────────────
        range_candles = candles[-RANGE_LOOKBACK:]
        range_high = max(c.high  for c in range_candles)
        range_low  = min(c.low   for c in range_candles)
        range_width = range_high - range_low
        range_width_atr = range_width / max(atr, 1e-6)

        # Only score accumulation if we have a meaningful range
        if range_width_atr > 6.0:
            # Range too wide — this is likely not a tight accumulation
            range_width_atr_score = 0
        else:
            range_width_atr_score = max(0, (6.0 - range_width_atr) / 6.0 * 20)  # up to 20 pts

        # ── Detect Wyckoff Events ─────────────────────────────────────────
        ps_detected     = False
        sc_detected     = False
        ar_detected     = False
        st_detected     = False
        spring_detected = False
        spring_level    = None
        sos_detected    = False
        lps_detected    = False

        # Preliminary Support (PS): first noticeable demand bar in downtrend
        # Criteria: high volume down bar followed by partial reversal
        if len(candles) >= 30:
            early = candles[:20]
            for i in range(1, len(early) - 1):
                c = early[i]
                if (c.volume > avg_vol * 1.3
                        and c.close < c.open   # down bar
                        and early[i+1].close > c.close):  # next bar closes higher
                    ps_detected = True
                    break

        # Selling Climax (SC): extreme volume on a down bar, sharp reversal
        if len(candles) >= 10:
            for c in candles[-40:-5]:
                if (c.volume > avg_vol * VOLUME_SPIKE_MULT
                        and c.close < c.open
                        and (c.high - c.close) > (c.open - c.low) * 0.3):  # wicked up
                    sc_detected = True
                    break

        # Automatic Rally (AR): sharp bounce after SC
        if sc_detected and len(candles) >= 5:
            recent_5 = candles[-10:]
            if any(c.close > c.open and c.volume > avg_vol * 1.2 for c in recent_5):
                ar_detected = True

        # Secondary Test (ST): retest of SC area on LOWER volume
        if sc_detected and len(candles) >= 15:
            sc_low  = min(c.low for c in candles[-40:-5] if c.volume > avg_vol * VOLUME_SPIKE_MULT) if sc_detected else range_low
            recent  = candles[-15:]
            for c in recent:
                if (abs(c.low - sc_low) / max(atr, 1e-6) < 1.5    # near SC level
                        and c.volume < avg_vol * 0.8):              # lower volume
                    st_detected = True
                    break

        # Spring (Phase C): fake breakdown below range_low, quick recovery
        for i, c in enumerate(candles[-20:]):
            if (c.low < range_low * (1 - SPRING_TOLERANCE)   # briefly breaks low
                    and c.close > range_low                    # closes back above
                    and c.volume >= avg_vol * 0.8):            # some volume on test
                spring_detected = True
                spring_level    = round(c.low, 3)
                break

        # Sign of Strength (SoS): strong move up out of range on high volume
        if len(candles) >= 5:
            last_5 = candles[-5:]
            sos_check = (
                all(c.close > c.open for c in last_5[-3:])    # 3 up bars
                and last_5[-1].close > range_high              # broke range high
                and statistics.mean(c.volume for c in last_5) > avg_vol * 1.3
            )
            if sos_check:
                sos_detected = True

        # Last Point of Support (LPS): small pullback on low volume after SoS
        if sos_detected and len(candles) >= 3:
            last_3 = candles[-3:]
            lps_check = (
                last_3[-1].low > range_low                     # doesn't return to range
                and last_3[-1].volume < avg_vol * 0.8          # low volume pullback
            )
            if lps_check:
                lps_detected = True

        # ── Volume Compression ────────────────────────────────────────────
        recent_vols = [c.volume for c in candles[-10:]]
        older_vols  = [c.volume for c in candles[-30:-10]]
        vol_compression = (
            statistics.mean(recent_vols) < statistics.mean(older_vols) * 0.8
            if older_vols and recent_vols else False
        )

        # ── Absorption Detection ──────────────────────────────────────────
        # High volume but price barely moving lower = absorption
        high_vol_bars = [c for c in candles[-20:] if c.volume > avg_vol * 1.5]
        absorption = len([c for c in high_vol_bars if abs(c.close - c.open) < atr * 0.3]) >= 2

        # ── CVD Stability ─────────────────────────────────────────────────
        # During accumulation, CVD should be flat or slightly positive
        cvd_stability = max(0.0, 1.0 - abs(cvd) / max(abs(cvd) + 1, 1e-6)) if cvd != 0 else 1.0

        # ── Determine Wyckoff Phase ───────────────────────────────────────
        events_detected = sum([
            ps_detected, sc_detected, ar_detected, st_detected,
            spring_detected, sos_detected, lps_detected
        ])

        if lps_detected or sos_detected:
            wyckoff_phase = "D"
        elif spring_detected:
            wyckoff_phase = "C"
        elif st_detected:
            wyckoff_phase = "B"
        elif sc_detected and ar_detected:
            wyckoff_phase = "A"
        elif ps_detected:
            wyckoff_phase = "A"
        else:
            wyckoff_phase = None

        # ── Composite Score ───────────────────────────────────────────────
        score = 0.0
        score += range_width_atr_score              # up to 20 pts
        score += min(events_detected * 12, 48)      # up to 48 pts (4 events = full)
        score += 10 if absorption else 0
        score += 8  if vol_compression else 0
        score += 7  if cvd_stability > 0.7 else 0
        score += 7  if spring_detected else 0       # extra weight for Spring

        accumulation_score = min(score, 100.0)
        inst_prob = accumulation_score / 100.0

        await self._persist({
            "timestamp":                ts_ms,
            "timeframe":                timeframe,
            "accumulation_score":       accumulation_score,
            "institutional_probability": inst_prob,
            "wyckoff_phase":            wyckoff_phase,
            "range_high":               round(range_high, 3),
            "range_low":                round(range_low, 3),
            "range_width_atr":          round(range_width_atr, 3),
            "ps_detected":              ps_detected,
            "sc_detected":              sc_detected,
            "ar_detected":              ar_detected,
            "st_detected":              st_detected,
            "spring_detected":          spring_detected,
            "spring_level":             spring_level,
            "sos_detected":             sos_detected,
            "lps_detected":             lps_detected,
            "absorption_detected":      absorption,
            "volume_compression":       vol_compression,
            "cvd_stability":            round(cvd_stability, 3),
        })

        logger.info(
            f"[Accumulation] {timeframe} ts={ts_ms} "
            f"Score={accumulation_score:.1f} Phase={wyckoff_phase} "
            f"Spring={spring_detected} SoS={sos_detected}"
        )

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

    def _estimate_atr(self, candles: List[SolOhlcv]) -> float:
        if len(candles) < 2:
            return 1.0
        return statistics.mean(abs(c.high - c.low) for c in candles[-14:])

    @async_retry(retries=3, delay=1.0)
    async def _persist(self, data: dict[str, Any]) -> None:
        async with self.session_factory() as session:
            record = SolAccumulation(**{k: v for k, v in data.items()})
            record.created_at = datetime.utcnow()
            await session.merge(record)
            await session.commit()
