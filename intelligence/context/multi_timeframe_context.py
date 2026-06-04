"""
Multi-Timeframe Context Engine — Tier 2
=========================================
Computes bias for Daily, 4H, 1H, 15M, 5M timeframes.
Higher timeframe always governs lower timeframe.

Bias determination algorithm:
  1. Price slope over last 5 bars (trending direction)
  2. Close vs 20-bar SMA (above = bullish, below = bearish)
  3. Higher highs / higher lows pattern (last 3 swings)
"""
from __future__ import annotations

import logging
import statistics
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from database.models import SolOhlcv

logger = logging.getLogger(__name__)

# Timeframe hierarchy — highest to lowest
TF_HIERARCHY = ["1d", "4h", "1h", "15m", "5m"]
TF_BARS      = 30   # bars to fetch per timeframe for bias calculation


def _slope(values: list[float]) -> float:
    """Linear slope of last N values (positive = uptrend)."""
    if len(values) < 2:
        return 0.0
    n = len(values)
    x_mean = (n - 1) / 2.0
    y_mean = statistics.mean(values)
    num = sum((i - x_mean) * (v - y_mean) for i, v in enumerate(values))
    den = sum((i - x_mean) ** 2 for i in range(n))
    return num / den if den != 0 else 0.0


def _sma(values: list[float], period: int) -> float:
    if len(values) < period:
        return statistics.mean(values) if values else 0.0
    return statistics.mean(values[-period:])


def _determine_bias(closes: list[float], highs: list[float], lows: list[float]) -> str:
    """
    Returns BULLISH, BEARISH, or NEUTRAL based on:
    - Price slope (last 5 bars)
    - Close vs 20-SMA
    - Higher highs / higher lows (last 6 bars)
    """
    if len(closes) < 6:
        return "NEUTRAL"

    slope  = _slope(closes[-5:])
    sma20  = _sma(closes, 20)
    above_sma = closes[-1] > sma20

    # Higher highs / higher lows detection
    swing_highs = highs[-6:]
    swing_lows  = lows[-6:]
    hh = swing_highs[-1] > max(swing_highs[:-1])
    hl = swing_lows[-1]  > min(swing_lows[:-1])
    ll = swing_lows[-1]  < min(swing_lows[:-1])
    lh = swing_highs[-1] < max(swing_highs[:-1])

    bullish_pts = (1 if slope > 0 else 0) + (1 if above_sma else 0) + (1 if (hh or hl) else 0)
    bearish_pts = (1 if slope < 0 else 0) + (1 if not above_sma else 0) + (1 if (ll or lh) else 0)

    if bullish_pts >= 2:
        return "BULLISH"
    elif bearish_pts >= 2:
        return "BEARISH"
    return "NEUTRAL"


class MultiTimeframeContextEngine:
    """
    Reads OHLCV across timeframes and determines HTF-to-LTF bias cascade.
    """

    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory

    async def compute(self, timestamp: int) -> dict[str, Any]:
        """
        Returns a dict of {tf_bias_key: bias_str, ...} for all 5 timeframes,
        plus htf_governing_bias, bias_alignment, bias_strength.
        """
        biases: dict[str, str] = {}

        async with self.session_factory() as session:
            for tf in TF_HIERARCHY:
                try:
                    stmt = (
                        select(SolOhlcv)
                        .where(SolOhlcv.timeframe == tf, SolOhlcv.timestamp <= timestamp)
                        .order_by(SolOhlcv.timestamp.desc())
                        .limit(TF_BARS)
                    )
                    rows = list((await session.execute(stmt)).scalars().all())
                    rows.reverse()  # chronological

                    if len(rows) < 6:
                        biases[tf] = "NEUTRAL"
                        continue

                    closes = [r.close for r in rows]
                    highs  = [r.high  for r in rows]
                    lows   = [r.low   for r in rows]
                    biases[tf] = _determine_bias(closes, highs, lows)

                except Exception as exc:
                    logger.warning(f"[MTFContext] {tf} bias error: {exc}")
                    biases[tf] = "NEUTRAL"

        # HTF governance: first non-neutral from highest TF wins
        htf_governing = "NEUTRAL"
        for tf in TF_HIERARCHY:
            b = biases.get(tf, "NEUTRAL")
            if b != "NEUTRAL":
                htf_governing = b
                break

        # Alignment assessment
        non_neutral = [b for b in biases.values() if b != "NEUTRAL"]
        if not non_neutral:
            alignment = "MIXED"
            strength  = "WEAK"
        elif len(set(non_neutral)) == 1:
            alignment = "ALIGNED"
            strength  = "STRONG" if len(non_neutral) >= 4 else "MODERATE"
        elif non_neutral.count(htf_governing) >= len(non_neutral) * 0.6:
            alignment = "MOSTLY_ALIGNED"
            strength  = "MODERATE"
        else:
            alignment = "OPPOSED"
            strength  = "WEAK"

        tf_key_map = {"1d": "daily", "4h": "h4", "1h": "h1", "15m": "m15", "5m": "m5"}
        result = {f"{tf_key_map[tf]}_bias": biases.get(tf, "NEUTRAL") for tf in TF_HIERARCHY}
        result.update({
            "htf_governing_bias": htf_governing,
            "bias_alignment":     alignment,
            "bias_strength":      strength,
        })
        return result
