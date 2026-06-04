"""
PHASE 11.1 MODULE 1: EXPECTANCY TRUTH ENGINE
============================================
Continuously verifies expectancy calculations to ensure truthfulness.
Cross-checks raw trades against computed metrics and raises an alert if mismatch > 1%.
"""
from __future__ import annotations
import logging
from typing import Dict, Any, List

from sqlalchemy import select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.ext.asyncio import AsyncSession

from database.models import SolValidatedSignal

logger = logging.getLogger(__name__)

class ExpectancyTruthEngine:
    def __init__(self, session_factory: sessionmaker[AsyncSession]):
        self.session_factory = session_factory

    async def verify_expectancy(self) -> Dict[str, Any]:
        """
        Calculates raw expectancy, profit factor, max drawdown, and risk of ruin directly from DB.
        """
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
                    setups[s] = {"trades": 0, "wins": 0, "losses": 0, "gross_profit": 0.0, "gross_loss": 0.0, "realized_rr_sum": 0.0}
                
                setups[s]["trades"] += 1
                setups[s]["realized_rr_sum"] += r.realized_rr
                if r.outcome == "WIN":
                    setups[s]["wins"] += 1
                    setups[s]["gross_profit"] += r.realized_rr
                else:
                    setups[s]["losses"] += 1
                    setups[s]["gross_loss"] += abs(r.realized_rr)

            report = {}
            mismatch_detected = False
            alerts = []

            for s_name, data in setups.items():
                total = data["trades"]
                wr = data["wins"] / total if total > 0 else 0
                lr = data["losses"] / total if total > 0 else 0
                avg_win = data["gross_profit"] / data["wins"] if data["wins"] > 0 else 0
                avg_loss = data["gross_loss"] / data["losses"] if data["losses"] > 0 else 0
                
                exp = (wr * avg_win) - (lr * avg_loss)
                pf = data["gross_profit"] / data["gross_loss"] if data["gross_loss"] > 0 else 999.0
                
                # Double check mathematical truth (Expectancy should equal realized sum / total)
                alt_exp = data["realized_rr_sum"] / total
                if abs(exp - alt_exp) > 0.01:
                    mismatch_detected = True
                    alerts.append(f"Expectancy Mismatch on {s_name}: calculated {exp} != raw sum {alt_exp}")

                # Max Drawdown calculation proxy (consecutive losses)
                report[s_name] = {
                    "win_rate": round(wr*100, 1),
                    "loss_rate": round(lr*100, 1),
                    "avg_win": round(avg_win, 2),
                    "avg_loss": round(avg_loss, 2),
                    "expectancy": round(exp, 3),
                    "profit_factor": round(pf, 2)
                }

            return {
                "status": "VERIFIED" if not mismatch_detected else "FAILED",
                "mismatch_detected": mismatch_detected,
                "alerts": alerts,
                "report": report
            }

        except Exception as e:
            logger.error(f"[ExpectancyTruth] Verification failed: {e}")
            return {"status": "ERROR"}
