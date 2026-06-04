"""
Sweep Acceptance Engine — BEYORA Frontier Expansion v2.0
=========================================================
Determines whether price ACCEPTED or REJECTED the swept level
by examining the next 3 bars after the sweep candle.

TRADER MINDSET:
  A sweep means nothing without acceptance/rejection.
  If price swept BSL (equal highs) and CLOSES above → acceptance (BULLISH).
  If price swept BSL and REJECTS (wicked above, closed below) → stop hunt.
  If price is still developing → PARTIAL.

RULE: Minimum 3 bars (45 minutes on 15m timeframe) before verdict.
If <3 bars available → PARTIAL (still developing).

CONSUMES (existing):
  SolOhlcv → post-sweep candles
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database.models import SolOhlcv

logger = logging.getLogger(__name__)

# Minimum post-sweep bars before acceptance verdict
MIN_BARS_FOR_VERDICT = 3


class SweepAcceptanceEngine:
    """
    Examines bars AFTER the sweep to determine acceptance/rejection.
    """

    async def analyze(
        self,
        session: AsyncSession,
        sweep_timestamp_ms: int,
        sweep_type: str,        # BULLISH_SWEEP | BEARISH_SWEEP
        swept_level: float,
        timeframe: str = "15m",
    ) -> tuple[str, float, int]:
        """
        Returns (acceptance_state, acceptance_score 0-100, bars_counted).
        """
        # Fetch up to 5 bars AFTER the sweep candle
        stmt = (
            select(SolOhlcv)
            .where(
                SolOhlcv.timeframe == timeframe,
                SolOhlcv.timestamp > sweep_timestamp_ms,
            )
            .order_by(SolOhlcv.timestamp.asc())
            .limit(5)
        )
        res = await session.execute(stmt)
        post_bars = list(res.scalars().all())

        if not post_bars:
            return "UNKNOWN", 0.0, 0

        n = len(post_bars)
        closes = [b.close for b in post_bars]
        highs  = [b.high  for b in post_bars]
        lows   = [b.low   for b in post_bars]

        # Determine side expectation
        if sweep_type == "BULLISH_SWEEP":
            # SSL swept (price went below support and closed above)
            # ACCEPTED = consecutive closes ABOVE swept level
            closes_above = [c > swept_level for c in closes]
            closes_below = [c < swept_level for c in closes]

            if n >= MIN_BARS_FOR_VERDICT:
                acceptance_bars = sum(closes_above)
                rejection_bars  = sum(closes_below)

                if acceptance_bars >= n * 0.7:
                    state = "ACCEPTED"
                    score = 60.0 + (acceptance_bars / n) * 40.0
                elif rejection_bars >= n * 0.7:
                    state = "REJECTED"
                    score = max(0.0, 40.0 - (rejection_bars / n) * 40.0)
                else:
                    state = "PARTIAL"
                    score = 40.0 + (acceptance_bars / n) * 20.0
            else:
                # Not enough bars yet
                state = "PARTIAL"
                acceptance_bars = sum(closes_above)
                score = 30.0 + (acceptance_bars / max(n, 1)) * 20.0

        else:  # BEARISH_SWEEP
            # BSL swept (price went above resistance and closed below)
            # ACCEPTED = consecutive closes BELOW swept level
            closes_below = [c < swept_level for c in closes]
            closes_above = [c > swept_level for c in closes]

            if n >= MIN_BARS_FOR_VERDICT:
                acceptance_bars = sum(closes_below)
                rejection_bars  = sum(closes_above)

                if acceptance_bars >= n * 0.7:
                    state = "ACCEPTED"
                    score = 60.0 + (acceptance_bars / n) * 40.0
                elif rejection_bars >= n * 0.7:
                    state = "REJECTED"
                    score = max(0.0, 40.0 - (rejection_bars / n) * 40.0)
                else:
                    state = "PARTIAL"
                    score = 40.0 + (acceptance_bars / max(n, 1)) * 20.0
            else:
                state = "PARTIAL"
                acceptance_bars = sum(closes_below)
                score = 30.0 + (acceptance_bars / max(n, 1)) * 20.0

        # Bonus: if last close is furthest from swept level → stronger acceptance
        if state == "ACCEPTED" and len(closes) >= 2:
            progression = (
                abs(closes[-1] - swept_level) > abs(closes[0] - swept_level)
            )
            if progression:
                score = min(100.0, score + 5.0)

        score = round(min(100.0, max(0.0, score)), 2)
        logger.debug(
            f"[SweepAcceptance] type={sweep_type} bars={n} "
            f"state={state} score={score:.1f}"
        )
        return state, score, n
