"""
PHASE 11.1 MODULE 2: PHASE ACCURACY ENGINE
==========================================
Verifies Market Phase classification accuracy.
Determines if BEYORA is correctly predicting Accumulation, Manipulation, Expansion, Distribution.
"""
from __future__ import annotations
import logging
from typing import Dict, Any

from sqlalchemy import select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.ext.asyncio import AsyncSession

from database.models import SolValidatedSignal

logger = logging.getLogger(__name__)

class PhaseAccuracyEngine:
    def __init__(self, session_factory: sessionmaker[AsyncSession]):
        self.session_factory = session_factory

    async def verify_phase_accuracy(self) -> Dict[str, Any]:
        """
        Calculates phase stability by measuring how often a predicted phase leads to a 
        profitably mapped regime outcome (proxy for phase correctness).
        """
        try:
            async with self.session_factory() as session:
                stmt = select(SolValidatedSignal).where(SolValidatedSignal.outcome.in_(["WIN", "LOSS"]))
                rows = list((await session.execute(stmt)).scalars().all())

            if not rows:
                return {"status": "NO_DATA"}

            phases = {"ACCUMULATION": 0, "MANIPULATION": 0, "EXPANSION": 0, "DISTRIBUTION": 0, "UNKNOWN": 0}
            phase_wins = {"ACCUMULATION": 0, "MANIPULATION": 0, "EXPANSION": 0, "DISTRIBUTION": 0, "UNKNOWN": 0}

            for r in rows:
                p = r.market_phase
                if p not in phases:
                    phases[p] = 0
                    phase_wins[p] = 0
                
                phases[p] += 1
                if r.outcome == "WIN":
                    phase_wins[p] += 1

            alerts = []
            report = {}
            total_accuracy = 0.0
            
            for p, count in phases.items():
                if count > 0:
                    accuracy = (phase_wins[p] / count) * 100
                    report[p] = {"trades": count, "implied_accuracy": round(accuracy, 1)}
                    total_accuracy += accuracy
                    
                    if accuracy < 30.0:
                        alerts.append(f"Phase Alert: Misclassified {p} (Implied Accuracy < 30%).")
                else:
                    report[p] = {"trades": 0, "implied_accuracy": 0.0}

            avg_acc = total_accuracy / len([c for c in phases.values() if c > 0]) if any(c > 0 for c in phases.values()) else 0.0

            return {
                "status": "VERIFIED" if len(alerts) == 0 else "WARNING",
                "average_phase_accuracy": round(avg_acc, 2),
                "alerts": alerts,
                "report": report
            }

        except Exception as e:
            logger.error(f"[PhaseAccuracy] Verification failed: {e}")
            return {"status": "ERROR"}
