"""
Statistical Research Engine — Phase X.3
=======================================
Transforms historical trade outcomes (SolSetupPerformance) into verifiable edge metrics.
Calculates: Frequency, Win Rate, Average RR, Expectancy, Profit Factor, Drawdown, Sharpe.

Every setup must earn its right to exist through this mathematical verification.
"""
from __future__ import annotations

import math
import logging
from typing import Optional
from sqlalchemy import select, func
from sqlalchemy.orm import sessionmaker
from sqlalchemy.ext.asyncio import AsyncSession

from database.models import SolSetupPerformance

logger = logging.getLogger(__name__)

class StatisticalResearchEngine:
    """
    Computes hard statistical edge for setups based on historical data.
    """
    
    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory

    async def compute_edge(self, setup_type: str, min_trades: int = 30) -> dict:
        """
        Calculates mathematical expectancy and risk metrics for a specific setup.
        Requires at least `min_trades` to consider the edge valid.
        """
        async with self.session_factory() as session:
            stmt = select(SolSetupPerformance).where(SolSetupPerformance.setup_type == setup_type)
            rows = list((await session.execute(stmt)).scalars().all())

        if not rows:
            return self._empty_edge()

        total_trades = len(rows)
        if total_trades < min_trades:
            logger.warning(f"[Research] Setup '{setup_type}' has insufficient data ({total_trades}/{min_trades}). Edge unverified.")

        wins = [r for r in rows if r.outcome == "WIN" and r.realized_rr is not None]
        losses = [r for r in rows if r.outcome == "LOSS" and r.realized_rr is not None]

        win_rate = len(wins) / total_trades if total_trades > 0 else 0.0

        avg_win_rr = sum(w.realized_rr for w in wins) / len(wins) if wins else 0.0
        avg_loss_rr = sum(l.realized_rr for l in losses) / len(losses) if losses else 0.0
        # For expectancy formula: (Win Rate * Avg Win) - (Loss Rate * Avg Loss)
        # Using RR terms, Loss is typically 1R. 
        # If realized_rr for loss is negative (e.g. -1), we add it. 
        # Let's ensure losses are treated as negative for the math.
        
        realized_rrs = []
        for r in rows:
            if r.realized_rr is not None:
                if r.outcome == "LOSS" and r.realized_rr > 0:
                    realized_rrs.append(-r.realized_rr)
                elif r.outcome == "LOSS" and r.realized_rr < 0:
                    realized_rrs.append(r.realized_rr)
                else:
                    realized_rrs.append(r.realized_rr)
            else:
                realized_rrs.append(0.0)

        # Recalculate robust averages
        actual_wins = [r for r in realized_rrs if r > 0]
        actual_losses = [r for r in realized_rrs if r < 0]
        
        avg_win = sum(actual_wins) / len(actual_wins) if actual_wins else 0.0
        avg_loss = abs(sum(actual_losses) / len(actual_losses)) if actual_losses else 1.0

        expectancy = (win_rate * avg_win) - ((1.0 - win_rate) * avg_loss)
        
        gross_profit = sum(actual_wins)
        gross_loss = abs(sum(actual_losses))
        profit_factor = gross_profit / gross_loss if gross_loss > 0 else float('inf')

        # Simple Standard Deviation of RRs for Sharpe
        if total_trades > 1:
            mean_rr = sum(realized_rrs) / total_trades
            variance = sum((x - mean_rr) ** 2 for x in realized_rrs) / (total_trades - 1)
            std_dev = math.sqrt(variance)
            sharpe = mean_rr / std_dev if std_dev > 0 else 0.0
        else:
            sharpe = 0.0

        return {
            "setup_type": setup_type,
            "total_trades": total_trades,
            "win_rate": round(win_rate * 100, 2),
            "avg_win_rr": round(avg_win, 2),
            "avg_loss_rr": round(avg_loss, 2),
            "expectancy": round(expectancy, 3),
            "profit_factor": round(profit_factor, 2),
            "sharpe_ratio": round(sharpe, 2),
            "is_verified": total_trades >= min_trades and expectancy > 0
        }

    def _empty_edge(self) -> dict:
        return {
            "setup_type": "UNKNOWN",
            "total_trades": 0,
            "win_rate": 0.0,
            "avg_win_rr": 0.0,
            "avg_loss_rr": 0.0,
            "expectancy": 0.0,
            "profit_factor": 0.0,
            "sharpe_ratio": 0.0,
            "is_verified": False
        }
