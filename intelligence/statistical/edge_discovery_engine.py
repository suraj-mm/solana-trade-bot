"""
Edge Discovery Engine — Phase X.3 (Tier 13)
===========================================
Scans the Edge Discovery Database (SolSetupPerformance) to find the most profitable setups.
Generates an Edge Discovery Report ranking setups, sessions, and market phases.
"""
from __future__ import annotations

import logging
from typing import Dict, Any, List

from sqlalchemy import select, distinct
from sqlalchemy.orm import sessionmaker
from sqlalchemy.ext.asyncio import AsyncSession

from database.models import SolSetupPerformance
from intelligence.statistical.expectancy_engine import ExpectancyEngine
from intelligence.statistical.phase_performance_engine import PhasePerformanceEngine

logger = logging.getLogger(__name__)

class EdgeDiscoveryEngine:
    """
    Ranks setups by mathematical expectancy to discover true statistical edge.
    """
    
    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory
        self.expectancy_engine = ExpectancyEngine(session_factory)
        self.phase_engine = PhasePerformanceEngine(session_factory)

    async def generate_edge_report(self, min_trades: int = 20) -> Dict[str, Any]:
        """
        Scans all setups and phases to find top performers and worst performers.
        """
        async with self.session_factory() as session:
            # Get unique setup types
            setup_stmt = select(distinct(SolSetupPerformance.setup_type))
            setup_types = list((await session.execute(setup_stmt)).scalars().all())

            # Get unique phases
            phase_stmt = select(distinct(SolSetupPerformance.market_phase)).where(SolSetupPerformance.market_phase.is_not(None))
            phases = list((await session.execute(phase_stmt)).scalars().all())
            
            # Get unique sessions
            session_stmt = select(distinct(SolSetupPerformance.session)).where(SolSetupPerformance.session.is_not(None))
            sessions = list((await session.execute(session_stmt)).scalars().all())

        setup_results = []
        for stype in setup_types:
            res = await self.expectancy_engine.compute_edge(stype, min_trades=min_trades)
            if res["sample_size"] >= min_trades:
                setup_results.append(res)

        phase_results = []
        for phase in phases:
            res = await self.phase_engine.analyze_phase(phase, min_trades=min_trades)
            if res["sample_size"] >= min_trades:
                phase_results.append(res)

        # Sort Setups
        best_expectancy_setups = sorted(setup_results, key=lambda x: x["expectancy"], reverse=True)
        best_pf_setups = sorted(setup_results, key=lambda x: x["profit_factor"], reverse=True)
        worst_setups = sorted(setup_results, key=lambda x: x["expectancy"])

        # Sort Phases
        best_phases = sorted(phase_results, key=lambda x: x["expectancy"], reverse=True)

        return {
            "top_expectancy_setups": best_expectancy_setups[:5],
            "top_profit_factor_setups": best_pf_setups[:5],
            "worst_performing_setups": worst_setups[:5],
            "best_market_phases": best_phases[:3],
            "report_summary": (
                f"Scanned {len(setup_types)} setups across {len(phases)} phases. "
                f"Found {len(best_expectancy_setups)} verified setups with sample > {min_trades}."
            )
        }
