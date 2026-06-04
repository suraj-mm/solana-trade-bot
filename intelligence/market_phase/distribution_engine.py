"""
Distribution Engine — Wyckoff Distribution Schematic Detector
==============================================================
BEYORA Phase 1.1 — Tier 1 Sub-Engine

Detects institutional distribution using the Wyckoff Distribution Schematic:
  Phase A: Stopping the prior uptrend (PSY, BC, AR)
  Phase B: Building a cause (secondary tests, UT)
  Phase C: Test (UTAD — last shakeout of weak hands into shorts)
  Phase D: Markdown begins (SoW, LPSY)
  Phase E: Trending downward

Key principle: Distribution is DECEPTIVE. High-volume selling at highs
while price appears to be holding = smart money exiting into retail buyers.

Buyer traps (Upthrusts) are the signature of distribution.
"""
from __future__ import annotations

import logging
import statistics
from datetime import datetime
from typing import Any, List, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from database.models import SolOhlcv, SolFeatureStore, SolDistribution
from utils.retry import async_retry

logger = logging.getLogger(__name__)

LOOKBACK_BARS    = 80
MIN_BARS         = 15
VOLUME_SPIKE_MULT = 2.0
RANGE_LOOKBACK   = 30
UT_TOLERANCE     = 0.003   # Upthrust can extend < 0.3% above range high


class DistributionEngine:
    """
    Wyckoff Distribution Schematic detector.

    Upthrust (UT) and UTAD are the most reliable distribution signals.
    A completed UTAD + declining CVD = high-probability short setup context.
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

        atr     = fs.atr if fs and fs.atr else self._estimate_atr(candles)
        avg_vol = statistics.mean(c.volume for c in candles)
        cvd     = fs.cvd if fs and fs.cvd is not None else 0.0

        # ── Detect Range ──────────────────────────────────────────────────
        range_candles  = candles[-RANGE_LOOKBACK:]
        range_high     = max(c.high for c in range_candles)
        range_low      = min(c.low  for c in range_candles)
        range_width    = range_high - range_low
        range_width_atr = range_width / max(atr, 1e-6)

        # ── Detect Wyckoff Distribution Events ────────────────────────────
        psy_detected      = False
        bc_detected       = False
        ar_dist_detected  = False
        st_dist_detected  = False
        ut_detected       = False
        ut_level          = None
        utad_detected     = False
        sow_dist_detected = False
        lpsy_detected     = False

        # Preliminary Supply (PSY): first signs of supply entering
        if len(candles) >= 30:
            early = candles[:20]
            for i in range(1, len(early) - 1):
                c = early[i]
                if (c.volume > avg_vol * 1.3
                        and c.close > c.open    # up bar
                        and early[i+1].close < c.close):  # next bar closes lower
                    psy_detected = True
                    break

        # Buying Climax (BC): extreme volume on an up bar, reversal follows
        for c in candles[-40:-5]:
            if (c.volume > avg_vol * VOLUME_SPIKE_MULT
                    and c.close > c.open
                    and (c.close - c.low) > (c.high - c.open) * 0.3):
                bc_detected = True
                break

        # Automatic Reaction (AR): sharp drop after BC
        if bc_detected:
            recent_10 = candles[-10:]
            if any(c.close < c.open and c.volume > avg_vol * 1.2 for c in recent_10):
                ar_dist_detected = True

        # Secondary Test (ST in Distribution): weak rally back to BC area
        if bc_detected and len(candles) >= 15:
            bc_high = max(c.high for c in candles[-40:-5] if c.volume > avg_vol * VOLUME_SPIKE_MULT) if bc_detected else range_high
            recent  = candles[-15:]
            for c in recent:
                if (abs(c.high - bc_high) / max(atr, 1e-6) < 1.5
                        and c.volume < avg_vol * 0.8):
                    st_dist_detected = True
                    break

        # Upthrust (UT): fake breakout above range_high, closes back inside
        for c in candles[-25:]:
            if (c.high > range_high * (1 + UT_TOLERANCE)    # breaks above range
                    and c.close < range_high                 # closes back inside
                    and c.volume >= avg_vol * 0.8):
                ut_detected = True
                ut_level    = round(c.high, 3)
                break

        # UTAD (Upthrust After Distribution): final fake breakout, high volume
        if ut_detected and len(candles) >= 5:
            last_5 = candles[-5:]
            for c in last_5:
                if (c.high > range_high * (1 + UT_TOLERANCE)
                        and c.close < range_high
                        and c.volume > avg_vol * 1.5):
                    utad_detected = True
                    break

        # Sign of Weakness (SoW): strong down move through range on high volume
        if len(candles) >= 5:
            last_5 = candles[-5:]
            sow_check = (
                all(c.close < c.open for c in last_5[-3:])
                and last_5[-1].close < range_low
                and statistics.mean(c.volume for c in last_5) > avg_vol * 1.3
            )
            if sow_check:
                sow_dist_detected = True

        # Last Point of Supply (LPSY): weak rally after SoW on low volume
        if sow_dist_detected and len(candles) >= 3:
            last_3 = candles[-3:]
            lpsy_check = (
                last_3[-1].high < range_high
                and last_3[-1].volume < avg_vol * 0.8
            )
            if lpsy_check:
                lpsy_detected = True

        # ── Buyer Trap Detection ──────────────────────────────────────────
        # UT + CVD divergence = buyer trap (price makes new high but selling pressure rises)
        buyer_trap = ut_detected and cvd < 0

        # ── Supply Absorption ─────────────────────────────────────────────
        high_vol_bars  = [c for c in candles[-20:] if c.volume > avg_vol * 1.5]
        supply_absorb  = len([c for c in high_vol_bars
                               if abs(c.close - c.open) < atr * 0.3
                               and c.high > range_high * 0.98]) >= 2

        # ── CVD Divergence ────────────────────────────────────────────────
        # Price at highs but CVD declining = hidden distribution
        recent_closes = [c.close for c in candles[-10:]]
        cvd_divergence_score = 0.0
        if recent_closes[-1] > statistics.mean(recent_closes) and cvd < 0:
            cvd_divergence_score = abs(cvd) / max(abs(cvd) + 1, 1e-6)

        # ── Wyckoff Phase ─────────────────────────────────────────────────
        events_detected = sum([
            psy_detected, bc_detected, ar_dist_detected, st_dist_detected,
            ut_detected, utad_detected, sow_dist_detected, lpsy_detected
        ])

        if lpsy_detected or sow_dist_detected:
            wyckoff_phase = "D"
        elif utad_detected:
            wyckoff_phase = "C"
        elif ut_detected or st_dist_detected:
            wyckoff_phase = "B"
        elif bc_detected and ar_dist_detected:
            wyckoff_phase = "A"
        elif psy_detected:
            wyckoff_phase = "A"
        else:
            wyckoff_phase = None

        # ── Composite Score ───────────────────────────────────────────────
        score = 0.0
        if range_width_atr < 5.0:
            score += max(0, (5.0 - range_width_atr) / 5.0 * 15)  # up to 15 pts
        score += min(events_detected * 12, 48)          # up to 48 pts
        score += 15 if ut_detected else 0               # UT is critical
        score += 10 if utad_detected else 0             # UTAD = distribution confirmed
        score += 10 if buyer_trap else 0
        score += 8  if supply_absorb else 0
        score += 7  if cvd_divergence_score > 0.3 else 0

        distribution_score = min(score, 100.0)
        dist_prob = distribution_score / 100.0

        await self._persist({
            "timestamp":               ts_ms,
            "timeframe":               timeframe,
            "distribution_score":      distribution_score,
            "distribution_probability": dist_prob,
            "wyckoff_phase":           wyckoff_phase,
            "range_high":              round(range_high, 3),
            "range_low":               round(range_low, 3),
            "range_width_atr":         round(range_width_atr, 3),
            "psy_detected":            psy_detected,
            "bc_detected":             bc_detected,
            "ar_dist_detected":        ar_dist_detected,
            "st_dist_detected":        st_dist_detected,
            "ut_detected":             ut_detected,
            "ut_level":                ut_level,
            "utad_detected":           utad_detected,
            "sow_dist_detected":       sow_dist_detected,
            "lpsy_detected":           lpsy_detected,
            "buyer_trap_detected":     buyer_trap,
            "supply_absorption":       supply_absorb,
            "cvd_divergence":          round(cvd_divergence_score, 4),
        })

        logger.info(
            f"[Distribution] {timeframe} ts={ts_ms} "
            f"Score={distribution_score:.1f} Phase={wyckoff_phase} "
            f"UT={ut_detected} UTAD={utad_detected} BuyerTrap={buyer_trap}"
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
            record = SolDistribution(**{k: v for k, v in data.items()})
            record.created_at = datetime.utcnow()
            await session.merge(record)
            await session.commit()
