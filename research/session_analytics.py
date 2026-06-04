"""
Session Analytics Engine.

Calculates how the backtested strategy performed across distinct market time-of-day sessions
(e.g., Asia, London, NY, Overlaps).
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from database.models import SolSessionAnalytic, SolTradeOutcome, SolSignalStore, SolSignalContext
from intelligence.validators import validate_session_analytic_record
from utils.retry import async_retry

logger = logging.getLogger(__name__)


class SessionAnalyticsEngine:
    """
    Slices total backtest expectancy into specific market time-of-day sessions.
    """

    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory

    async def analyze_sessions(self, backtest_id: str) -> None:
        async with self.session_factory() as session:
            # Join Outcomes with Context to get the session name
            stmt = select(SolTradeOutcome, SolSignalContext).join(
                SolSignalContext, SolTradeOutcome.entry_timestamp == SolSignalContext.timestamp
            ).where(SolTradeOutcome.backtest_id == backtest_id)
            
            results = list(await session.execute(stmt))
            
            if not results:
                return
            
            # Map sessions to outcomes
            session_stats = {} # session_name -> { wins: 0, total: 0, pnl_sum: 0, loss_sum: 0 }
            
            for outcome, ctx in results:
                sess = ctx.session_name or "UNKNOWN"
                
                if sess not in session_stats:
                    session_stats[sess] = {"wins": 0, "total": 0, "pnl_sum": 0.0, "loss_sum": 0.0}
                    
                session_stats[sess]["total"] += 1
                if outcome.outcome == "WIN":
                    session_stats[sess]["wins"] += 1
                    session_stats[sess]["pnl_sum"] += outcome.pnl
                elif outcome.outcome == "LOSS":
                    session_stats[sess]["loss_sum"] += abs(outcome.pnl)

            # Persist stats
            for sess, stats in session_stats.items():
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
                    "session_name": str(sess),
                    "win_rate": win_rate * 100.0,
                    "expectancy": expectancy,
                    "profit_factor": profit_factor,
                    "total_trades": total
                }
                
                validate_session_analytic_record(record_data)
                await self._persist_record(record_data)


    @async_retry(retries=3, delay=1.0)
    async def _persist_record(self, data: dict[str, Any]) -> None:
        async with self.session_factory() as session:
            record = SolSessionAnalytic(
                backtest_id=data["backtest_id"],
                session_name=data["session_name"],
                win_rate=data["win_rate"],
                expectancy=data["expectancy"],
                profit_factor=data["profit_factor"],
                total_trades=data["total_trades"],
                created_at=datetime.utcnow()
            )
            await session.merge(record)
            await session.commit()
