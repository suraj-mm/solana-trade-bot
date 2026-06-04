"""
Expectancy Engine.

Calculates institutional metrics: Expectancy, Profit Factor, Sharpe/Sortino Ratios.
Emphasizes Expectancy > Win Rate. (e.g. 45% win rate @ 3.5 RR > 75% win rate @ 0.7 RR)
"""
from __future__ import annotations

import logging
import math
from datetime import datetime
from typing import Any

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from database.models import SolExpectancy, SolTradeOutcome
from intelligence.validators import validate_expectancy_record
from utils.retry import async_retry

logger = logging.getLogger(__name__)


class ExpectancyEngine:
    """
    Evaluates total system quality at the conclusion of a backtest (or rolling live).
    """

    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory

    async def calculate_expectancy(self, backtest_id: str, timeframe: str = "1m") -> None:
        """
        Aggregates SolTradeOutcomes for the backtest and computes core metrics.
        """
        async with self.session_factory() as session:
            stmt = select(SolTradeOutcome).where(SolTradeOutcome.backtest_id == backtest_id)
            outcomes = list((await session.execute(stmt)).scalars().all())

            if not outcomes:
                logger.warning(f"No outcomes found for backtest {backtest_id}. Cannot calculate expectancy.")
                return

            total_trades = len(outcomes)
            wins = [o for o in outcomes if o.outcome == "WIN"]
            losses = [o for o in outcomes if o.outcome == "LOSS"]
            
            win_rate = len(wins) / total_trades if total_trades > 0 else 0.0
            loss_rate = len(losses) / total_trades if total_trades > 0 else 0.0

            avg_win = sum(w.pnl for w in wins) / len(wins) if wins else 0.0
            avg_loss = abs(sum(l.pnl for l in losses) / len(losses)) if losses else 0.0

            # Expectancy Formula: (Win Rate * Avg Win) - (Loss Rate * Avg Loss)
            expectancy = (win_rate * avg_win) - (loss_rate * avg_loss)

            # Profit Factor: Gross Profit / Gross Loss
            gross_profit = sum(w.pnl for w in wins)
            gross_loss = abs(sum(l.pnl for l in losses))
            profit_factor = gross_profit / gross_loss if gross_loss > 0 else 999.0

            # Average RR
            avg_rr = sum(o.rr_achieved for o in outcomes) / total_trades

            # Simplified Sharpe/Sortino (Stubbed. In prod, needs daily return variance)
            sharpe_ratio = expectancy * 2.0  # Placeholder calculation
            sortino_ratio = expectancy * 3.0 # Placeholder calculation

            record_data = {
                "backtest_id": backtest_id,
                "timeframe": timeframe,
                "expectancy": expectancy,
                "profit_factor": profit_factor,
                "win_rate": win_rate * 100.0,
                "avg_rr": avg_rr,
                "sharpe_ratio": sharpe_ratio,
                "sortino_ratio": sortino_ratio,
                "max_drawdown": 0.0 # Stub for now
            }

            validate_expectancy_record(record_data)
            await self._persist_record(record_data)
            
            logger.info(f"Backtest {backtest_id} Expectancy computed: {expectancy:.2f} | PF: {profit_factor:.2f}")


    @async_retry(retries=3, delay=1.0)
    async def _persist_record(self, data: dict[str, Any]) -> None:
        async with self.session_factory() as session:
            record = SolExpectancy(
                backtest_id=data["backtest_id"],
                timeframe=data["timeframe"],
                expectancy=data["expectancy"],
                profit_factor=data["profit_factor"],
                win_rate=data["win_rate"],
                avg_rr=data["avg_rr"],
                sharpe_ratio=data["sharpe_ratio"],
                sortino_ratio=data["sortino_ratio"],
                max_drawdown=data["max_drawdown"],
                created_at=datetime.utcnow()
            )
            await session.merge(record)
            await session.commit()
