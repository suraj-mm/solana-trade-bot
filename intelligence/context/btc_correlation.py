"""
BTC Correlation Engine — Tier 2
=================================
Measures SOL's relationship to BTC for context intelligence.

Divergence signals:
  SOL_STRONGER: SOL rallying while BTC falls = SOL strength / altseason
  SOL_WEAKER:   SOL falling while BTC rallies = SOL weakness / risk-off

Note: BTC data requires a separate OHLCV feed with symbol='BTCUSDT'.
If BTC data unavailable, returns neutral values.
"""
from __future__ import annotations

import logging
import statistics
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from database.models import SolOhlcv

logger = logging.getLogger(__name__)
CORRELATION_BARS = 30


def _pct_returns(prices: list[float]) -> list[float]:
    if len(prices) < 2:
        return []
    return [(prices[i] - prices[i-1]) / prices[i-1] for i in range(1, len(prices))]


def _pearson(x: list[float], y: list[float]) -> float:
    """Pearson correlation coefficient."""
    n = min(len(x), len(y))
    if n < 3:
        return 0.0
    x, y = x[:n], y[:n]
    mx, my = statistics.mean(x), statistics.mean(y)
    num = sum((a - mx) * (b - my) for a, b in zip(x, y))
    dx  = sum((a - mx) ** 2 for a in x)
    dy  = sum((b - my) ** 2 for b in y)
    denom = (dx * dy) ** 0.5
    return num / denom if denom > 0 else 0.0


class BTCCorrelationEngine:
    """
    Computes rolling Pearson correlation between SOL and BTC returns.
    """

    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory

    async def compute(self, timestamp: int, timeframe: str = "15m") -> dict[str, Any]:
        """Returns BTC correlation fields for ContextSnapshot."""
        async with self.session_factory() as session:
            # SOL closes
            sol_rows = list((await session.execute(
                select(SolOhlcv)
                .where(SolOhlcv.timeframe == timeframe, SolOhlcv.timestamp <= timestamp)
                .order_by(SolOhlcv.timestamp.desc())
                .limit(CORRELATION_BARS)
            )).scalars().all())
            sol_rows.reverse()
            sol_closes = [r.close for r in sol_rows]

            # BTC closes — try 'BTCUSDT' timeframe marker (if stored with same table+different symbol)
            # Current system stores SOL only; BTC data may not exist.
            # Graceful fallback: return neutral if no BTC data.
            btc_closes: list[float] = []
            try:
                btc_rows = list((await session.execute(
                    select(SolOhlcv)
                    .where(SolOhlcv.timeframe == f"BTC_{timeframe}",
                           SolOhlcv.timestamp <= timestamp)
                    .order_by(SolOhlcv.timestamp.desc())
                    .limit(CORRELATION_BARS)
                )).scalars().all())
                btc_rows.reverse()
                btc_closes = [r.close for r in btc_rows]
            except Exception:
                pass  # BTC table/column not available

        if not btc_closes or len(btc_closes) < 5:
            logger.debug("[BTCCorrelation] No BTC data — returning neutral")
            return {
                "btc_correlation":     0.0,
                "btc_divergence":      False,
                "btc_divergence_type": "NONE",
                "btc_lead_lag":        0,
            }

        sol_ret = _pct_returns(sol_closes)
        btc_ret = _pct_returns(btc_closes)
        corr = _pearson(sol_ret, btc_ret)

        # Divergence: last 5 bars moving in opposite directions
        n = min(5, len(sol_ret), len(btc_ret))
        sol_5 = sol_ret[-n:]
        btc_5 = btc_ret[-n:]
        opposite_count = sum(1 for s, b in zip(sol_5, btc_5) if (s > 0) != (b > 0))
        btc_divergence = opposite_count >= 3

        btc_divergence_type = "NONE"
        if btc_divergence:
            sol_dir = sum(sol_5)
            btc_dir = sum(btc_5)
            if sol_dir > 0 and btc_dir < 0:
                btc_divergence_type = "SOL_STRONGER"
            elif sol_dir < 0 and btc_dir > 0:
                btc_divergence_type = "SOL_WEAKER"

        return {
            "btc_correlation":     round(corr, 4),
            "btc_divergence":      btc_divergence,
            "btc_divergence_type": btc_divergence_type,
            "btc_lead_lag":        0,  # lead/lag detection requires cross-correlation — TODO
        }
