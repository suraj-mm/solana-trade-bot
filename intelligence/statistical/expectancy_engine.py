"""
Expectancy Engine — Phase X.3 (Tier 11)
=======================================
Transforms historical trade outcomes (SolSetupPerformance) into verifiable edge metrics.
Calculates: Sample Size, Win Rate, Average RR, Profit Factor, Expectancy, 
Maximum Drawdown, Average Hold Time, Phase Dependency, Session Dependency.

Every setup must earn its right to exist through this mathematical verification.
"""
from __future__ import annotations

import math
import logging
from typing import Dict, Any, List
from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.ext.asyncio import AsyncSession

from database.models import SolSetupPerformance

logger = logging.getLogger(__name__)

class ExpectancyEngine:
    """
    Computes hard statistical edge for setups based on historical data.
    """
    
    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory

    async def compute_edge(self, setup_type: str, min_trades: int = 30) -> Dict[str, Any]:
        """
        Calculates mathematical expectancy and risk metrics for a specific setup.
        Requires at least `min_trades` to consider the edge valid.
        """
        async with self.session_factory() as session:
            stmt = (
                select(SolSetupPerformance)
                .where(SolSetupPerformance.setup_type == setup_type)
                .order_by(SolSetupPerformance.timestamp.asc())
            )
            rows = list((await session.execute(stmt)).scalars().all())

        if not rows:
            return self._empty_edge(setup_type)

        total_trades = len(rows)
        if total_trades < min_trades:
            logger.warning(
                f"[Expectancy] Setup '{setup_type}' has insufficient data ({total_trades}/{min_trades}). Edge unverified."
            )

        # Basic Stats
        wins = [r for r in rows if r.outcome == "WIN"]
        losses = [r for r in rows if r.outcome == "LOSS"]
        
        win_rate = len(wins) / total_trades

        # Realized RRs
        realized_rrs = []
        for r in rows:
            rr = r.realized_rr if r.realized_rr is not None else 0.0
            # Ensure losses are treated as negative for math
            if r.outcome == "LOSS" and rr > 0:
                rr = -rr
            elif r.outcome == "LOSS" and rr == 0.0:
                rr = -1.0 # default loss assumption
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
            if current_eq > peak:
                peak = current_eq
            dd = peak - current_eq
            if dd > max_dd:
                max_dd = dd

        # Hold Time calculation
        hold_times = [r.duration_ms for r in rows if r.duration_ms]
        avg_hold_ms = sum(hold_times) / len(hold_times) if hold_times else 0

        # Phase Dependency
        phase_perf = defaultdict(list)
        for r, rr in zip(rows, realized_rrs):
            if r.market_phase:
                phase_perf[r.market_phase].append(rr)
        
        best_phase = "NONE"
        best_phase_ev = -999.0
        for phase, rrs in phase_perf.items():
            ev = sum(rrs) / len(rrs)
            if ev > best_phase_ev:
                best_phase_ev = ev
                best_phase = phase

        # Session Dependency
        session_perf = defaultdict(list)
        for r, rr in zip(rows, realized_rrs):
            if r.session:
                session_perf[r.session].append(rr)
        
        best_session = "NONE"
        best_session_ev = -999.0
        for sess, rrs in session_perf.items():
            ev = sum(rrs) / len(rrs)
            if ev > best_session_ev:
                best_session_ev = ev
                best_session = sess

        return {
            "setup_type": setup_type,
            "sample_size": total_trades,
            "win_rate": round(win_rate * 100, 2),
            "avg_win_rr": round(avg_win, 2),
            "avg_loss_rr": round(avg_loss, 2),
            "expectancy": round(expectancy, 3),
            "profit_factor": round(profit_factor, 2),
            "max_drawdown_rr": round(max_dd, 2),
            "avg_hold_minutes": round(avg_hold_ms / 60000, 1),
            "best_phase": best_phase,
            "best_session": best_session,
            "is_verified": total_trades >= min_trades and expectancy > 0
        }

    def _empty_edge(self, setup_type: str) -> Dict[str, Any]:
        return {
            "setup_type": setup_type,
            "sample_size": 0,
            "win_rate": 0.0,
            "avg_win_rr": 0.0,
            "avg_loss_rr": 0.0,
            "expectancy": 0.0,
            "profit_factor": 0.0,
            "max_drawdown_rr": 0.0,
            "avg_hold_minutes": 0.0,
            "best_phase": "NONE",
            "best_session": "NONE",
            "is_verified": False
        }
