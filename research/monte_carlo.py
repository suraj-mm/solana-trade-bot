"""
Monte Carlo Engine.

Runs thousands of randomized trade sequence simulations based on the historical
backtest outcome distribution. Estimates extreme tail risk and Risk of Ruin 
(probability of hitting 100% drawdown).
"""
from __future__ import annotations

import logging
import random
import numpy as np
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from database.models import SolMonteCarlo, SolTradeOutcome
from intelligence.validators import validate_monte_carlo_record
from utils.retry import async_retry

logger = logging.getLogger(__name__)


class MonteCarloEngine:
    """
    Stress-tests edge durability by randomizing execution sequences.
    """

    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory

    async def run_simulation(self, backtest_id: str, simulations: int = 1000, initial_capital: float = 10000.0) -> None:
        async with self.session_factory() as session:
            stmt = select(SolTradeOutcome.pnl).where(SolTradeOutcome.backtest_id == backtest_id)
            pnls = list((await session.execute(stmt)).scalars().all())

            if not pnls:
                logger.warning(f"No outcomes found for Monte Carlo on {backtest_id}.")
                return

            num_trades = len(pnls)
            max_drawdowns = []
            ruins = 0

            # Convert % PnL to multipliers (e.g. 5.0% -> 1.05)
            # Assuming compounding for the stress test
            multipliers = [1 + (p / 100.0) for p in pnls]

            for _ in range(simulations):
                # Resample with replacement
                sim_sequence = np.random.choice(multipliers, size=num_trades, replace=True)
                
                equity_curve = [initial_capital]
                peak = initial_capital
                max_dd = 0.0
                
                for trade_mult in sim_sequence:
                    new_equity = equity_curve[-1] * trade_mult
                    equity_curve.append(new_equity)
                    
                    if new_equity > peak:
                        peak = new_equity
                    
                    dd = (peak - new_equity) / peak
                    if dd > max_dd:
                        max_dd = dd
                        
                    if new_equity <= 0:
                        ruins += 1
                        break
                        
                max_drawdowns.append(max_dd)

            # Analyze simulation results
            max_drawdowns.sort()
            
            # Expected Drawdown (Median)
            exp_dd = np.median(max_drawdowns) * 100.0
            
            # Worst-case Drawdown (99th percentile)
            worst_case_dd = np.percentile(max_drawdowns, 99) * 100.0
            
            # Risk of Ruin
            risk_of_ruin = (ruins / simulations) * 100.0
            
            # Tail Risk (Probability of DD > 20%)
            tail_count = sum(1 for dd in max_drawdowns if dd > 0.20)
            tail_risk = (tail_count / simulations) * 100.0

            record_data = {
                "backtest_id": backtest_id,
                "simulation_runs": simulations,
                "expected_drawdown": float(exp_dd),
                "worst_case_drawdown": float(worst_case_dd),
                "risk_of_ruin": float(risk_of_ruin),
                "tail_risk": float(tail_risk)
            }
            
            validate_monte_carlo_record(record_data)
            await self._persist_record(record_data)
            
            logger.info(f"Monte Carlo {backtest_id} complete. Risk of Ruin: {risk_of_ruin:.2f}%. Worst DD: {worst_case_dd:.2f}%.")


    @async_retry(retries=3, delay=1.0)
    async def _persist_record(self, data: dict[str, Any]) -> None:
        async with self.session_factory() as session:
            record = SolMonteCarlo(
                backtest_id=data["backtest_id"],
                simulation_runs=data["simulation_runs"],
                expected_drawdown=data["expected_drawdown"],
                worst_case_drawdown=data["worst_case_drawdown"],
                risk_of_ruin=data["risk_of_ruin"],
                tail_risk=data["tail_risk"],
                created_at=datetime.utcnow()
            )
            await session.merge(record)
            await session.commit()
