"""
Regime Analytics Engine.

Calculates how the backtested strategy performed across distinct market conditions
(e.g., Trending, Ranging, Volatile).
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from database.models import SolRegimeAnalytic, SolTradeOutcome, SolSignalStore
from intelligence.validators import validate_regime_analytic_record
from utils.retry import async_retry

logger = logging.getLogger(__name__)


class RegimeAnalyticsEngine:
    """
    Slices total backtest expectancy into specific market regimes.
    """

    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory

    async def analyze_regimes(self, backtest_id: str) -> None:
        async with self.session_factory() as session:
            stmt = select(SolTradeOutcome, SolSignalStore).join(
                SolSignalStore, SolTradeOutcome.signal_id == SolSignalStore.signal_id
            ).where(SolTradeOutcome.backtest_id == backtest_id)
            
            results = list(await session.execute(stmt))
            
            if not results:
                return
            
            # Map regimes to outcomes
            regime_stats = {} # regime_name -> { wins: 0, total: 0, pnl_sum: 0, loss_sum: 0 }
            
            for outcome, store in results:
                fv = store.feature_vector or {}
                regime = fv.get("regime", "UNKNOWN")
                
                if regime not in regime_stats:
                    regime_stats[regime] = {"wins": 0, "total": 0, "pnl_sum": 0.0, "loss_sum": 0.0}
                    
                regime_stats[regime]["total"] += 1
                if outcome.outcome == "WIN":
                    regime_stats[regime]["wins"] += 1
                    regime_stats[regime]["pnl_sum"] += outcome.pnl
                elif outcome.outcome == "LOSS":
                    regime_stats[regime]["loss_sum"] += abs(outcome.pnl)

            # Persist stats
            for regime, stats in regime_stats.items():
                total = stats["total"]
                if total == 0:
                    continue
                    
                win_rate = (stats["wins"] / total)
                loss_rate = 1.0 - win_rate
                
                avg_win = stats["pnl_sum"] / stats["wins"] if stats["wins"] > 0 else 0.0
                losses_count = total - stats["wins"]
                avg_loss = stats["loss_sum"] / losses_count if losses_count > 0 else 0.0
                
                expectancy = (win_rate * avg_win) - (loss_rate * avg_loss)
                profit_factor = stats["pnl_sum"] / stats["loss_sum"] if stats["loss_sum"] > 0 else 999.0
                
                record_data = {
                    "backtest_id": backtest_id,
                    "market_regime": str(regime),
                    "win_rate": win_rate * 100.0,
                    "expectancy": expectancy,
                    "profit_factor": profit_factor,
                    "total_trades": total
                }
                
                validate_regime_analytic_record(record_data)
                await self._persist_record(record_data)


    @async_retry(retries=3, delay=1.0)
    async def _persist_record(self, data: dict[str, Any]) -> None:
        async with self.session_factory() as session:
            record = SolRegimeAnalytic(
                backtest_id=data["backtest_id"],
                market_regime=data["market_regime"],
                win_rate=data["win_rate"],
                expectancy=data["expectancy"],
                profit_factor=data["profit_factor"],
                total_trades=data["total_trades"],
                created_at=datetime.utcnow()
            )
            await session.merge(record)
            await session.commit()
