"""
PHASE 11.5 MODULE 7: SETUP SURVIVAL TEST
========================================
Stress tests every setup to determine:
- Best Setup
- Worst Setup
- Most Durable Setup
- Most Fragile Setup
"""
from __future__ import annotations
import logging
from typing import Dict, Any, List

from sqlalchemy import select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.ext.asyncio import AsyncSession

from database.models import SolValidatedSignal

logger = logging.getLogger(__name__)

class SetupSurvivalEngine:
    def __init__(self, session_factory: sessionmaker[AsyncSession]):
        self.session_factory = session_factory

    async def run_survival_test(self) -> Dict[str, Any]:
        try:
            async with self.session_factory() as session:
                stmt = select(SolValidatedSignal).where(SolValidatedSignal.outcome.in_(["WIN", "LOSS"]))
                rows = list((await session.execute(stmt)).scalars().all())

            if not rows:
                return {"status": "NO_DATA"}

            setups = {}
            for r in rows:
                s = r.setup_type
                if s not in setups:
                    setups[s] = {"trades": 0, "wins": 0, "rr": 0.0, "phases_won": set(), "sessions_won": set()}
                
                setups[s]["trades"] += 1
                setups[s]["rr"] += r.realized_rr
                if r.outcome == "WIN":
                    setups[s]["wins"] += 1
                    if r.market_phase: setups[s]["phases_won"].add(r.market_phase)
                    if r.session: setups[s]["sessions_won"].add(r.session)

            valid_setups = []
            for s_name, data in setups.items():
                if data["trades"] >= 30: # Enforce 30 min limit
                    exp = data["rr"] / data["trades"]
                    wr = data["wins"] / data["trades"]
                    durability_score = len(data["phases_won"]) + len(data["sessions_won"])
                    
                    valid_setups.append({
                        "setup": s_name,
                        "expectancy": round(exp, 3),
                        "win_rate": round(wr*100, 1),
                        "durability": durability_score
                    })

            if not valid_setups:
                return {"status": "NO_QUALIFIED_SETUPS"}

            # Sorts
            by_exp = sorted(valid_setups, key=lambda x: x["expectancy"], reverse=True)
            by_dur = sorted(valid_setups, key=lambda x: x["durability"], reverse=True)

            return {
                "status": "COMPUTED",
                "best_setup": by_exp[0],
                "worst_setup": by_exp[-1],
                "most_durable": by_dur[0],
                "most_fragile": by_dur[-1]
            }

        except Exception as e:
            logger.error(f"[SetupSurvival] Failed: {e}")
            return {"status": "ERROR"}
