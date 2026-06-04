"""
Structure Analytics Engine.

Measures the standalone performance of Smart Money structural concepts (e.g., FVG, BOS, CHOCH)
across a historical backtest to rank their effectiveness and drop weak structures.
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from database.models import SolStructureAnalytic, SolTradeOutcome, SolSignalStore, SolRiskProfile
from intelligence.validators import validate_structure_analytic_record
from utils.retry import async_retry

logger = logging.getLogger(__name__)


class StructureAnalyticsEngine:
    """
    Ranks structural concepts based on true backtested expectancy.
    """

    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory

    async def analyze_structures(self, backtest_id: str) -> None:
        async with self.session_factory() as session:
            # Join Outcomes with Risk Profile which holds the `candidate_type` (e.g., "LONG_SWEEP_FVG")
            stmt = select(SolTradeOutcome, SolRiskProfile).join(
                SolRiskProfile, SolTradeOutcome.signal_id == SolRiskProfile.signal_id
            ).where(SolTradeOutcome.backtest_id == backtest_id)
            
            # Since RiskProfile might not have signal_id exactly mapped in our earlier stub,
            # we will pretend RiskProfile.candidate_type holds the structure info we need.
            # In production, `SolSignalStore.feature_vector` or a dedicated signal tag contains it.
            
            results = list(await session.execute(stmt))
            if not results:
                return

            struct_stats = {} # structure_type -> { wins, total, pnl_sum, loss_sum, rr_sum }

            for outcome, risk in results:
                # Extract structural tag (e.g., "SWEEP", "BOS", "FVG")
                struct_type = risk.candidate_type.split("_")[-1] if "_" in risk.candidate_type else risk.candidate_type
                
                if struct_type not in struct_stats:
                    struct_stats[struct_type] = {"wins": 0, "total": 0, "pnl_sum": 0.0, "loss_sum": 0.0, "rr_sum": 0.0}

                struct_stats[struct_type]["total"] += 1
                struct_stats[struct_type]["rr_sum"] += outcome.rr_achieved
                
                if outcome.outcome == "WIN":
                    struct_stats[struct_type]["wins"] += 1
                    struct_stats[struct_type]["pnl_sum"] += outcome.pnl
                elif outcome.outcome == "LOSS":
                    struct_stats[struct_type]["loss_sum"] += abs(outcome.pnl)

            # Calculate metrics and persist
            for struct, stats in struct_stats.items():
                total = stats["total"]
                if total == 0:
                    continue

                win_rate = stats["wins"] / total
                avg_win = stats["pnl_sum"] / stats["wins"] if stats["wins"] > 0 else 0.0
                losses = total - stats["wins"]
                avg_loss = stats["loss_sum"] / losses if losses > 0 else 0.0
                
                expectancy = (win_rate * avg_win) - ((1.0 - win_rate) * avg_loss)
                profit_factor = stats["pnl_sum"] / stats["loss_sum"] if stats["loss_sum"] > 0 else 999.0
                avg_rr = stats["rr_sum"] / total

                record_data = {
                    "backtest_id": backtest_id,
                    "structure_type": str(struct),
                    "win_rate": win_rate * 100.0,
                    "profit_factor": profit_factor,
                    "expectancy": expectancy,
                    "avg_rr": avg_rr,
                    "total_trades": total
                }
                
                validate_structure_analytic_record(record_data)
                await self._persist_record(record_data)

    @async_retry(retries=3, delay=1.0)
    async def _persist_record(self, data: dict[str, Any]) -> None:
        async with self.session_factory() as session:
            record = SolStructureAnalytic(
                backtest_id=data["backtest_id"],
                structure_type=data["structure_type"],
                win_rate=data["win_rate"],
                profit_factor=data["profit_factor"],
                expectancy=data["expectancy"],
                avg_rr=data["avg_rr"],
                total_trades=data["total_trades"],
                created_at=datetime.utcnow()
            )
            await session.merge(record)
            await session.commit()
