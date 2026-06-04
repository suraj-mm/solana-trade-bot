"""
Entry Optimizer — Tier 9
==========================
Computes the optimal entry price from multiple confluence levels.

Entry optimization hierarchy:
  1. If price is AT an OB: entry = OB midpoint (50% of OB range)
  2. If price is AT an FVG: entry = FVG 50% level
  3. If retest of structure: entry = broken level ±0.1%
  4. If momentum entry (market): entry = current price
  5. Fallback: entry = current price

Entry types:
  LIMIT     — Set limit order at computed level (best fill)
  MARKET    — Enter at current price (conservative confirmation)
  STOP_LIMIT — Enter on break of key level (aggressive breakout)
"""
from __future__ import annotations
import logging
from dataclasses import dataclass
from typing import Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker
from database.models import SolOhlcv, SolOrderblock, SolFVG

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class EntrySpec:
    price:      float
    entry_type: str   # LIMIT | MARKET | STOP_LIMIT
    basis:      str
    confidence: float = 0.0


class EntryOptimizer:
    """
    Computes three entry prices (aggressive / balanced / conservative)
    from available SMC levels.
    """

    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory

    async def compute_entries(
        self,
        ts_ms: int,
        timeframe: str,
        direction: str,
    ) -> dict[str, EntrySpec]:
        """
        Returns: {
          "AGGRESSIVE":   EntrySpec (limit at OB/FVG edge),
          "BALANCED":     EntrySpec (limit at OB/FVG 50%),
          "CONSERVATIVE": EntrySpec (market on confirmation),
        }
        """
        async with self.session_factory() as session:
            ohlcv = (await session.execute(
                select(SolOhlcv)
                .where(SolOhlcv.timeframe == timeframe, SolOhlcv.timestamp <= ts_ms)
                .order_by(SolOhlcv.timestamp.desc())
                .limit(1)
            )).scalars().first()
            price = ohlcv.close if ohlcv else 0.0

            ob_type = "BULLISH_OB" if direction == "LONG" else "BEARISH_OB"
            ob = (await session.execute(
                select(SolOrderblock)
                .where(
                    SolOrderblock.timeframe == timeframe,
                    SolOrderblock.ob_type == ob_type,
                    SolOrderblock.mitigation_state.in_(["FRESH", "PARTIAL"]),
                    SolOrderblock.timestamp <= ts_ms,
                )
                .order_by(SolOrderblock.timestamp.desc())
                .limit(1)
            )).scalars().first()

            fvg_type = "BULLISH_FVG" if direction == "LONG" else "BEARISH_FVG"
            fvg = (await session.execute(
                select(SolFVG)
                .where(
                    SolFVG.timeframe == timeframe,
                    SolFVG.fvg_type == fvg_type,
                    SolFVG.mitigation_state.in_(["UNMITIGATED", "PARTIAL"]),
                    SolFVG.timestamp <= ts_ms,
                )
                .order_by(SolFVG.timestamp.desc())
                .limit(1)
            )).scalars().first()

        # ── Aggressive: OB edge or FVG edge ───────────────────────────────
        if ob:
            if direction == "LONG":
                agg_price = round(ob.ob_low + (ob.ob_high - ob.ob_low) * 0.25, 4)
                bal_price = round((ob.ob_high + ob.ob_low) / 2, 4)
            else:
                agg_price = round(ob.ob_high - (ob.ob_high - ob.ob_low) * 0.25, 4)
                bal_price = round((ob.ob_high + ob.ob_low) / 2, 4)
            agg = EntrySpec(agg_price, "LIMIT", "OB_EDGE_25PCT", 85.0)
            bal = EntrySpec(bal_price, "LIMIT", "OB_MIDPOINT_50PCT", 75.0)
        elif fvg:
            mid = round((fvg.fvg_high + fvg.fvg_low) / 2, 4)
            edge = round(fvg.fvg_low + (fvg.fvg_high - fvg.fvg_low) * 0.2, 4) if direction == "LONG" \
                   else round(fvg.fvg_high - (fvg.fvg_high - fvg.fvg_low) * 0.2, 4)
            agg = EntrySpec(edge, "LIMIT", "FVG_EDGE_20PCT", 70.0)
            bal = EntrySpec(mid,  "LIMIT", "FVG_MIDPOINT_50PCT", 65.0)
        else:
            # No SMC level — use current price
            agg = EntrySpec(round(price, 4), "LIMIT", "CURRENT_PRICE_LIMIT", 40.0)
            bal = EntrySpec(round(price, 4), "LIMIT", "CURRENT_PRICE_LIMIT", 40.0)

        # Conservative: market entry (confirmation, worst fill, safest logic)
        con = EntrySpec(round(price, 4), "MARKET", "MARKET_CONFIRMATION", 55.0)

        return {
            "AGGRESSIVE":   agg,
            "BALANCED":     bal,
            "CONSERVATIVE": con,
        }
