"""
Trade Outcome Engine.

Calculates the exact result of closed signals. Determines Maximum Favorable Excursion (MFE) 
and Maximum Adverse Excursion (MAE) to measure how much heat the trade took and how much 
money was left on the table.
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from database.models import SolTradeOutcome
from intelligence.validators import validate_trade_outcome_record
from utils.retry import async_retry

logger = logging.getLogger(__name__)


class TradeOutcomeEngine:
    """
    Evaluates completed trades to assign WIN/LOSS and excursion metrics.
    """

    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory

    async def register_outcome(
        self,
        backtest_id: str,
        signal_id: str,
        entry_ts: int,
        exit_ts: int,
        entry_price: float,
        exit_price: float,
        side: str,
        high_during_trade: float,
        low_during_trade: float,
        risk_amount: float = 1.0 # Standardize to 1R for generic expectancy
    ) -> None:
        """
        Calculates and persists the trade outcome.
        This is called by the Backtester Engine when a trade hits SL/TP.
        """
        # Calculate PnL (percentage move)
        if side == "LONG":
            pnl_pct = (exit_price - entry_price) / entry_price
            mfe_pct = (high_during_trade - entry_price) / entry_price
            mae_pct = (low_during_trade - entry_price) / entry_price
        else:
            pnl_pct = (entry_price - exit_price) / entry_price
            mfe_pct = (entry_price - low_during_trade) / entry_price
            mae_pct = (entry_price - high_during_trade) / entry_price

        # Categorize Outcome
        # Assuming typical transaction fees of ~0.04% each way = 0.08% total
        breakeven_threshold = 0.0008
        
        if pnl_pct > breakeven_threshold:
            outcome = "WIN"
        elif pnl_pct < -breakeven_threshold:
            outcome = "LOSS"
        else:
            outcome = "BREAKEVEN"

        # Calculate RR Achieved (assuming 1R risk profile passed in)
        # In a real system, you'd calculate this based on the distance to the initial SL
        # Here we just mock it using a generic ratio for the structure
        rr_achieved = pnl_pct * 100.0 # Placeholder scaling

        record_data = {
            "backtest_id": backtest_id,
            "signal_id": signal_id,
            "entry_timestamp": entry_ts,
            "exit_timestamp": exit_ts,
            "outcome": outcome,
            "pnl": pnl_pct * 100.0, # Store as percentage
            "rr_achieved": rr_achieved,
            "max_favorable_excursion": max(0.0, mfe_pct * 100.0),
            "max_adverse_excursion": min(0.0, mae_pct * 100.0)
        }

        validate_trade_outcome_record(record_data)
        await self._persist_record(record_data)


    @async_retry(retries=3, delay=1.0)
    async def _persist_record(self, data: dict[str, Any]) -> None:
        async with self.session_factory() as session:
            record = SolTradeOutcome(
                backtest_id=data["backtest_id"],
                signal_id=data["signal_id"],
                entry_timestamp=data["entry_timestamp"],
                exit_timestamp=data["exit_timestamp"],
                outcome=data["outcome"],
                pnl=data["pnl"],
                rr_achieved=data["rr_achieved"],
                max_favorable_excursion=data["max_favorable_excursion"],
                max_adverse_excursion=data["max_adverse_excursion"],
                created_at=datetime.utcnow()
            )
            await session.merge(record)
            await session.commit()
