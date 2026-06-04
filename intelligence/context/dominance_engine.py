"""
Dominance Engine — Tier 2
===========================
Tracks BTC.D (Bitcoin dominance) and USDT.D (Tether dominance)
to determine macro risk-on/risk-off environment.

Interpretation:
  Rising USDT.D  → capital flowing to stable coins = risk-off
  Falling USDT.D → capital deploying into crypto = risk-on
  Rising BTC.D   → Bitcoin eating altcoin market share = altcoin weakness
  Falling BTC.D  → Altcoins outperforming BTC = altseason
  Both falling   → Full risk-on / altseason (best for SOL longs)

Data source: sol_dominance table (if collected).
Graceful fallback to NEUTRAL if not available.
"""
from __future__ import annotations

import logging
import statistics
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

logger = logging.getLogger(__name__)
SLOPE_BARS = 5


def _slope(values: list[float]) -> float:
    if len(values) < 2:
        return 0.0
    deltas = [values[i] - values[i-1] for i in range(1, len(values))]
    return statistics.mean(deltas)


def _trend(slope: float, threshold: float = 0.01) -> str:
    if slope > threshold:
        return "RISING"
    elif slope < -threshold:
        return "FALLING"
    return "FLAT"


class DominanceEngine:
    """
    Reads BTC.D and USDT.D from sol_dominance table.
    Returns neutral values if table/data unavailable.
    """

    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory
        self._table_exists: bool | None = None

    async def _check_table(self, session: AsyncSession) -> bool:
        if self._table_exists is not None:
            return self._table_exists
        try:
            await session.execute(text("SELECT 1 FROM sol_dominance LIMIT 1"))
            self._table_exists = True
        except Exception:
            self._table_exists = False
        return self._table_exists

    async def compute(self, timestamp: int) -> dict[str, Any]:
        """Returns dominance fields for ContextSnapshot."""
        neutral = {
            "btc_dominance":   0.0,
            "btc_d_trend":     "FLAT",
            "usdt_dominance":  0.0,
            "usdt_d_trend":    "FLAT",
            "dominance_signal": "NEUTRAL",
        }

        async with self.session_factory() as session:
            if not await self._check_table(session):
                logger.debug("[Dominance] sol_dominance table not available — neutral")
                return neutral

            try:
                rows = list((await session.execute(
                    text(
                        "SELECT btc_dominance, usdt_dominance, timestamp "
                        "FROM sol_dominance "
                        "WHERE timestamp <= :ts "
                        "ORDER BY timestamp DESC LIMIT :n"
                    ),
                    {"ts": timestamp, "n": SLOPE_BARS + 2}
                )).fetchall())
            except Exception as exc:
                logger.warning(f"[Dominance] Query error: {exc}")
                return neutral

        if not rows:
            return neutral

        rows = list(reversed(rows))
        btc_d_vals  = [r[0] for r in rows if r[0] is not None]
        usdt_d_vals = [r[1] for r in rows if r[1] is not None]

        btc_d_now   = btc_d_vals[-1]  if btc_d_vals  else 0.0
        usdt_d_now  = usdt_d_vals[-1] if usdt_d_vals else 0.0
        btc_d_slope  = _slope(btc_d_vals[-SLOPE_BARS:])
        usdt_d_slope = _slope(usdt_d_vals[-SLOPE_BARS:])

        btc_d_trend  = _trend(btc_d_slope,  0.05)
        usdt_d_trend = _trend(usdt_d_slope, 0.02)

        # Dominance signal synthesis
        if usdt_d_trend == "FALLING" and btc_d_trend == "FALLING":
            dominance_signal = "ALTSEASON"
        elif usdt_d_trend == "FALLING":
            dominance_signal = "RISK_ON"
        elif usdt_d_trend == "RISING":
            dominance_signal = "RISK_OFF"
        elif btc_d_trend == "RISING":
            dominance_signal = "BTC_DOMINANCE_RISING"
        else:
            dominance_signal = "NEUTRAL"

        return {
            "btc_dominance":    round(btc_d_now,  4),
            "btc_d_trend":      btc_d_trend,
            "usdt_dominance":   round(usdt_d_now, 4),
            "usdt_d_trend":     usdt_d_trend,
            "dominance_signal": dominance_signal,
        }
