"""
Phase Performance Analytics — Phase X.3 (Tier 12)
=================================================
Determines whether specific market phases actually produce profitable setups.
Groups historical setups by Phase and computes true statistical Edge per phase.
"""
from __future__ import annotations

import math
import logging
from typing import Dict, Any, List

from sqlalchemy import select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.ext.asyncio import AsyncSession

from database.models import SolSetupPerformance

logger = logging.getLogger(__name__)

class PhasePerformanceEngine:
    """
    Evaluates setups based on their underlying Market Phase.
    """
    
    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory

    async def analyze_phase(self, phase_name: str, min_trades: int = 15) -> Dict[str, Any]:
        """
        Analyzes the historical performance of all setups that occurred during `phase_name`.
        """
        async with self.session_factory() as session:
            stmt = (
                select(SolSetupPerformance)
                .where(SolSetupPerformance.market_phase == phase_name)
                .order_by(SolSetupPerformance.timestamp.asc())
            )
            rows = list((await session.execute(stmt)).scalars().all())

        if not rows:
            return self._empty_edge(phase_name)

        total_trades = len(rows)
        if total_trades < min_trades:
            logger.warning(
                f"[PhasePerf] Phase '{phase_name}' has insufficient data ({total_trades}/{min_trades})."
            )

        wins = [r for r in rows if r.outcome == "WIN"]
        losses = [r for r in rows if r.outcome == "LOSS"]
        win_rate = len(wins) / total_trades

        realized_rrs = []
        for r in rows:
            rr = r.realized_rr if r.realized_rr is not None else 0.0
            if r.outcome == "LOSS" and rr > 0: rr = -rr
            elif r.outcome == "LOSS" and rr == 0.0: rr = -1.0
            realized_rrs.append(rr)

        actual_wins = [rr for rr in realized_rrs if rr > 0]
        actual_losses = [rr for rr in realized_rrs if rr < 0]
        
        avg_win = sum(actual_wins) / len(actual_wins) if actual_wins else 0.0
        avg_loss = abs(sum(actual_losses) / len(actual_losses)) if actual_losses else 1.0

        expectancy = (win_rate * avg_win) - ((1.0 - win_rate) * avg_loss)
        
        gross_profit = sum(actual_wins)
        gross_loss = abs(sum(actual_losses))
        profit_factor = gross_profit / gross_loss if gross_loss > 0 else float('inf')

        # Drawdown calculation
        peak = 0.0
        current_eq = 0.0
        max_dd = 0.0
        for rr in realized_rrs:
            current_eq += rr
            if current_eq > peak: peak = current_eq
            dd = peak - current_eq
            if dd > max_dd: max_dd = dd

        # Sharpe & Sortino
        sharpe = 0.0
        sortino = 0.0
        if total_trades > 1:
            mean_rr = sum(realized_rrs) / total_trades
            variance = sum((x - mean_rr) ** 2 for x in realized_rrs) / (total_trades - 1)
            std_dev = math.sqrt(variance) if variance > 0 else 0.0
            if std_dev > 0:
                sharpe = mean_rr / std_dev
            
            # Sortino only considers downside deviation
            downside = [x for x in realized_rrs if x < 0]
            if downside:
                down_variance = sum(x ** 2 for x in downside) / len(downside)
                down_dev = math.sqrt(down_variance)
                if down_dev > 0:
                    sortino = mean_rr / down_dev

        return {
            "phase": phase_name,
            "sample_size": total_trades,
            "win_rate": round(win_rate * 100, 2),
            "expectancy": round(expectancy, 3),
            "profit_factor": round(profit_factor, 2),
            "max_drawdown_rr": round(max_dd, 2),
            "sharpe_ratio": round(sharpe, 2),
            "sortino_ratio": round(sortino, 2),
            "is_tradable": total_trades >= min_trades and expectancy > 0.1
        }

    def _empty_edge(self, phase_name: str) -> Dict[str, Any]:
        return {
            "phase": phase_name,
            "sample_size": 0,
            "win_rate": 0.0,
            "expectancy": 0.0,
            "profit_factor": 0.0,
            "max_drawdown_rr": 0.0,
            "sharpe_ratio": 0.0,
            "sortino_ratio": 0.0,
            "is_tradable": False
        }
