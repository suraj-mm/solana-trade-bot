"""
Orderflow Engine — Tier 5
===========================
Aggregates CVD, delta, absorption, and iceberg signals into a single
institutional orderflow verdict.

Key questions answered:
  - Who is aggressive?  (BUYERS | SELLERS | CONTESTED)
  - Who is trapped?     (TRAPPED_LONGS | TRAPPED_SHORTS | NONE)
  - Who is absorbing?   (INSTITUTIONAL_BUYERS | INSTITUTIONAL_SELLERS | NONE)
"""
from __future__ import annotations

import logging
import statistics
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.ext.asyncio import AsyncSession

from database.models import SolFeatureStore, SolOhlcv, SolOrderflowSnapshot
from utils.retry import async_retry

logger = logging.getLogger(__name__)
LOOKBACK_BARS = 20
ATR_BARS      = 14


@dataclass(frozen=True)
class OrderflowSnapshot:
    who_is_aggressive:   str   = "CONTESTED"
    who_is_trapped:      str   = "NONE"
    who_is_absorbing:    str   = "NONE"
    cvd_current:         float = 0.0
    cvd_slope:           float = 0.0
    cvd_divergence:      bool  = False
    cvd_divergence_type: str   = "NONE"
    delta_current:       float = 0.0
    delta_cumulative:    float = 0.0
    delta_exhaustion:    bool  = False
    absorption_detected: bool  = False
    absorption_side:     str   = "NONE"
    absorption_strength: float = 0.0
    iceberg_detected:    bool  = False
    iceberg_side:        str   = "NONE"
    buying_pressure:     float = 50.0
    selling_pressure:    float = 50.0
    pressure_balance:    float = 0.0
    orderflow_score:     float = 50.0
    orderflow_signal:    str   = "NEUTRAL"

    def orderflow_multiplier(self, direction: str) -> float:
        if direction == "LONG":
            if self.orderflow_signal in ("STRONG_BUY",):   return 1.4
            if self.orderflow_signal == "BUY":              return 1.2
            if self.orderflow_signal in ("STRONG_SELL",):  return 0.4
            if self.orderflow_signal == "SELL":             return 0.7
        elif direction == "SHORT":
            if self.orderflow_signal in ("STRONG_SELL",):  return 1.4
            if self.orderflow_signal == "SELL":             return 1.2
            if self.orderflow_signal in ("STRONG_BUY",):   return 0.4
            if self.orderflow_signal == "BUY":              return 0.7
        return 1.0

    def to_db_dict(self) -> dict:
        return {
            "who_is_aggressive":   self.who_is_aggressive,
            "who_is_trapped":      self.who_is_trapped,
            "who_is_absorbing":    self.who_is_absorbing,
            "cvd_current":         self.cvd_current,
            "cvd_slope":           self.cvd_slope,
            "cvd_divergence":      self.cvd_divergence,
            "cvd_divergence_type": self.cvd_divergence_type,
            "delta_current":       self.delta_current,
            "delta_cumulative":    self.delta_cumulative,
            "delta_exhaustion":    self.delta_exhaustion,
            "absorption_detected": self.absorption_detected,
            "absorption_side":     self.absorption_side,
            "absorption_strength": self.absorption_strength,
            "iceberg_detected":    self.iceberg_detected,
            "iceberg_side":        self.iceberg_side,
            "buying_pressure":     self.buying_pressure,
            "selling_pressure":    self.selling_pressure,
            "pressure_balance":    self.pressure_balance,
            "orderflow_score":     self.orderflow_score,
            "orderflow_signal":    self.orderflow_signal,
        }


NULL_ORDERFLOW_SNAPSHOT = OrderflowSnapshot()


def _atr(highs: list[float], lows: list[float], closes: list[float], period: int = ATR_BARS) -> float:
    if len(highs) < 2:
        return 1.0
    trs = []
    for i in range(1, min(len(highs), period + 1)):
        tr = max(highs[i] - lows[i], abs(highs[i] - closes[i-1]), abs(lows[i] - closes[i-1]))
        trs.append(tr)
    return statistics.mean(trs) if trs else 1.0


class OrderflowEngine:
    """Tier 5: Aggregated institutional orderflow verdict."""

    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory

    async def process_latest(
        self,
        timestamp: datetime,
        timeframe: str = "15m",
        phase_ctx=None,
        context_snapshot=None,
        **kwargs,
    ) -> OrderflowSnapshot:
        ts_ms = int(timestamp.timestamp() * 1000)
        try:
            async with self.session_factory() as session:
                # Fetch last N OHLCV bars
                ohlcv_rows = list((await session.execute(
                    select(SolOhlcv)
                    .where(SolOhlcv.timeframe == timeframe, SolOhlcv.timestamp <= ts_ms)
                    .order_by(SolOhlcv.timestamp.desc())
                    .limit(LOOKBACK_BARS)
                )).scalars().all())
                ohlcv_rows.reverse()

                # Fetch feature store (CVD + OI)
                fs_rows = list((await session.execute(
                    select(SolFeatureStore)
                    .where(SolFeatureStore.timestamp <= ts_ms)
                    .order_by(SolFeatureStore.timestamp.desc())
                    .limit(LOOKBACK_BARS)
                )).scalars().all())
                fs_rows.reverse()

            if len(ohlcv_rows) < 5:
                return NULL_ORDERFLOW_SNAPSHOT

            closes = [r.close  for r in ohlcv_rows]
            highs  = [r.high   for r in ohlcv_rows]
            lows   = [r.low    for r in ohlcv_rows]
            vols   = [r.volume for r in ohlcv_rows]
            tb     = [r.taker_buy_base for r in ohlcv_rows]

            atr = _atr(highs, lows, closes)

            # ── Delta (buy vol - sell vol per bar) ─────────────────────────
            deltas = [tb[i] - (vols[i] - tb[i]) for i in range(len(tb))]
            delta_current    = deltas[-1] if deltas else 0.0
            delta_cumulative = sum(deltas[-10:]) if len(deltas) >= 10 else sum(deltas)

            # ── CVD from feature store ─────────────────────────────────────
            cvd_vals = [r.cvd for r in fs_rows if r.cvd is not None]
            cvd_current = cvd_vals[-1] if cvd_vals else 0.0
            cvd_slope = (cvd_vals[-1] - cvd_vals[-5]) / 5 if len(cvd_vals) >= 5 else 0.0

            # CVD divergence: price up, CVD down (or vice versa)
            price_slope = (closes[-1] - closes[-5]) if len(closes) >= 5 else 0
            cvd_divergence = False
            cvd_divergence_type = "NONE"
            if len(cvd_vals) >= 5:
                cvd_delta_5 = cvd_vals[-1] - cvd_vals[-5]
                if price_slope > 0 and cvd_delta_5 < 0:
                    cvd_divergence = True
                    cvd_divergence_type = "BEARISH_DIVERGENCE"
                elif price_slope < 0 and cvd_delta_5 > 0:
                    cvd_divergence = True
                    cvd_divergence_type = "BULLISH_DIVERGENCE"

            # ── Absorption detection ───────────────────────────────────────
            # High volume bar but tiny price range = absorption
            last = ohlcv_rows[-1]
            bar_range = last.high - last.low
            avg_vol = statistics.mean(vols[:-1]) if len(vols) > 1 else vols[0]
            absorption_detected = (
                last.volume > avg_vol * 1.5
                and bar_range < atr * 0.35
            )
            absorption_side = "NONE"
            if absorption_detected:
                if last.close < last.open:   # down candle absorbed
                    absorption_side = "BUY_SIDE"
                else:
                    absorption_side = "SELL_SIDE"
            absorption_strength = min(100.0, (last.volume / avg_vol) * 30) if absorption_detected else 0.0

            # ── Iceberg detection (proxy) ──────────────────────────────────
            # Consistent volume with low price range over 3 consecutive bars
            iceberg_detected = False
            iceberg_side = "NONE"
            if len(ohlcv_rows) >= 3:
                last3 = ohlcv_rows[-3:]
                ranges3 = [r.high - r.low for r in last3]
                vols3   = [r.volume for r in last3]
                if all(r < atr * 0.4 for r in ranges3) and statistics.stdev(vols3) < statistics.mean(vols3) * 0.3:
                    iceberg_detected = True
                    iceberg_side = "BUY_ICEBERG" if all(r.close >= r.open for r in last3) else "SELL_ICEBERG"

            # ── Delta exhaustion ───────────────────────────────────────────
            # Large delta but price barely moved = exhaustion
            delta_exhaustion = (
                abs(delta_current) > avg_vol * 0.3
                and bar_range < atr * 0.25
            )

            # ── Trapped positions ──────────────────────────────────────────
            oi_delta = 0.0
            if fs_rows:
                oi_delta = fs_rows[-1].oi_delta or 0.0

            # Trapped longs: price dropped below recent range + OI still high
            recent_range_low = min(lows[-10:]) if len(lows) >= 10 else lows[0]
            recent_range_high = max(highs[-10:]) if len(highs) >= 10 else highs[-1]
            who_is_trapped = "NONE"
            if closes[-1] < recent_range_low and oi_delta > 0:
                who_is_trapped = "TRAPPED_LONGS"
            elif closes[-1] > recent_range_high and oi_delta < 0:
                who_is_trapped = "TRAPPED_SHORTS"

            # ── Aggression determination ───────────────────────────────────
            who_is_aggressive = "CONTESTED"
            if cvd_slope > 0 and delta_current > 0:
                who_is_aggressive = "BUYERS"
            elif cvd_slope < 0 and delta_current < 0:
                who_is_aggressive = "SELLERS"

            # ── Absorption verdict ─────────────────────────────────────────
            who_is_absorbing = "NONE"
            if absorption_detected:
                if absorption_side == "BUY_SIDE":
                    who_is_absorbing = "INSTITUTIONAL_BUYERS"
                elif absorption_side == "SELL_SIDE":
                    who_is_absorbing = "INSTITUTIONAL_SELLERS"

            # ── Pressure metrics ───────────────────────────────────────────
            buy_vol  = statistics.mean([tb[i] for i in range(len(tb))])
            sell_vol = statistics.mean([(vols[i] - tb[i]) for i in range(len(vols))])
            total    = buy_vol + sell_vol if (buy_vol + sell_vol) > 0 else 1
            buying_pressure  = (buy_vol / total) * 100
            selling_pressure = (sell_vol / total) * 100
            pressure_balance = buying_pressure - selling_pressure

            # ── Composite orderflow score ──────────────────────────────────
            score = 50.0
            score += (cvd_slope / (max(abs(cvd_slope), 1e-6))) * 15
            score += (delta_cumulative / (abs(delta_cumulative) + 1)) * 10
            score += (pressure_balance / 100) * 15
            if cvd_divergence and cvd_divergence_type == "BEARISH_DIVERGENCE": score -= 10
            if cvd_divergence and cvd_divergence_type == "BULLISH_DIVERGENCE": score += 10
            if who_is_absorbing == "INSTITUTIONAL_BUYERS":  score += 10
            if who_is_absorbing == "INSTITUTIONAL_SELLERS": score -= 10
            score = max(0.0, min(100.0, score))

            signal = "NEUTRAL"
            if score >= 75: signal = "STRONG_BUY"
            elif score >= 60: signal = "BUY"
            elif score <= 25: signal = "STRONG_SELL"
            elif score <= 40: signal = "SELL"

            snap = OrderflowSnapshot(
                who_is_aggressive   = who_is_aggressive,
                who_is_trapped      = who_is_trapped,
                who_is_absorbing    = who_is_absorbing,
                cvd_current         = round(cvd_current, 2),
                cvd_slope           = round(cvd_slope, 4),
                cvd_divergence      = cvd_divergence,
                cvd_divergence_type = cvd_divergence_type,
                delta_current       = round(delta_current, 2),
                delta_cumulative    = round(delta_cumulative, 2),
                delta_exhaustion    = delta_exhaustion,
                absorption_detected = absorption_detected,
                absorption_side     = absorption_side,
                absorption_strength = round(absorption_strength, 1),
                iceberg_detected    = iceberg_detected,
                iceberg_side        = iceberg_side,
                buying_pressure     = round(buying_pressure, 1),
                selling_pressure    = round(selling_pressure, 1),
                pressure_balance    = round(pressure_balance, 1),
                orderflow_score     = round(score, 2),
                orderflow_signal    = signal,
            )
            await self._persist(ts_ms, timeframe, snap)
            logger.info(f"[Orderflow] {signal} aggressive={who_is_aggressive} trapped={who_is_trapped}")
            return snap

        except Exception as exc:
            logger.error(f"[Orderflow] Failed: {exc}", exc_info=True)
            return NULL_ORDERFLOW_SNAPSHOT

    @async_retry(retries=3, delay=1.0)
    async def _persist(self, ts_ms: int, timeframe: str, snap: OrderflowSnapshot) -> None:
        async with self.session_factory() as session:
            rec = SolOrderflowSnapshot(timestamp=ts_ms, timeframe=timeframe, **snap.to_db_dict())
            await session.merge(rec)
            await session.commit()
