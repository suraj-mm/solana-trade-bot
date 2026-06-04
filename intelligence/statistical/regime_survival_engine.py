"""
PHASE 11.5 MODULE 3: REGIME SURVIVAL ENGINE
===========================================
Determines whether BEYORA survives different macro environments.
Tracks Accumulation, Manipulation, Expansion, Distribution, Bull, Bear, Range, Volatility.
"""
from __future__ import annotations
import logging
from typing import Dict, Any, List

from sqlalchemy import select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.ext.asyncio import AsyncSession

from database.models import SolValidatedSignal

logger = logging.getLogger(__name__)

class RegimeSurvivalEngine:
    def __init__(self, session_factory: sessionmaker[AsyncSession]):
        self.session_factory = session_factory

    async def calculate_survival(self) -> Dict[str, Any]:
        """
        Groups real trades by market phase and btc_state to calculate survival score.
        """
        try:
            async with self.session_factory() as session:
                stmt = select(SolValidatedSignal).where(SolValidatedSignal.outcome.in_(["WIN", "LOSS"]))
                rows = list((await session.execute(stmt)).scalars().all())

            if not rows:
                return {"status": "NO_DATA"}

            def calc_exp(subset: List[SolValidatedSignal]) -> float:
                if not subset: return 0.0
                return sum(r.realized_rr for r in subset) / len(subset)

            phases = set(r.market_phase for r in rows if r.market_phase)
            btc_states = set(r.btc_state for r in rows if r.btc_state)

            phase_performance = {}
            for p in phases:
                subset = [r for r in rows if r.market_phase == p]
                phase_performance[p] = {
                    "trades": len(subset),
                    "expectancy": round(calc_exp(subset), 3)
                }
                
            btc_performance = {}
            for b in btc_states:
                subset = [r for r in rows if r.btc_state == b]
                btc_performance[b] = {
                    "trades": len(subset),
                    "expectancy": round(calc_exp(subset), 3)
                }

            # Regime Survival Score
            # Percentage of regimes where expectancy > 0
            total_regimes = len(phase_performance) + len(btc_performance)
            survived_regimes = sum(1 for v in phase_performance.values() if v["expectancy"] > 0) + \
                               sum(1 for v in btc_performance.values() if v["expectancy"] > 0)
            
            survival_score = (survived_regimes / total_regimes) * 100 if total_regimes > 0 else 0.0

            return {
                "status": "COMPUTED",
                "survival_score": round(survival_score, 1),
                "phase_performance": phase_performance,
                "btc_performance": btc_performance
            }

        except Exception as e:
            logger.error(f"[RegimeSurvival] Analysis failed: {e}")
            return {"status": "ERROR"}
