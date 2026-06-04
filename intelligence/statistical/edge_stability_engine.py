"""
PHASE 11.5 MODULE 2: EDGE STABILITY ENGINE
==========================================
Measures whether edge survives over time on LIVE data.
Tracks 7 Day, 14 Day, 30 Day, 60 Day, 90 Day Rolling windows.
"""
from __future__ import annotations
import logging
from datetime import datetime, timezone
from typing import Dict, Any, List

from sqlalchemy import select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.ext.asyncio import AsyncSession

from database.models import SolValidatedSignal

logger = logging.getLogger(__name__)

class EdgeStabilityEngine:
    def __init__(self, session_factory: sessionmaker[AsyncSession]):
        self.session_factory = session_factory

    async def calculate_stability(self) -> Dict[str, Any]:
        """
        Calculates Edge Stability Score across 7/14/30/60/90 day rolling windows.
        """
        now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
        day_ms = 86400 * 1000
        
        windows = {
            "7d": now_ms - (7 * day_ms),
            "14d": now_ms - (14 * day_ms),
            "30d": now_ms - (30 * day_ms),
            "60d": now_ms - (60 * day_ms),
            "90d": now_ms - (90 * day_ms)
        }

        try:
            async with self.session_factory() as session:
                stmt = select(SolValidatedSignal).where(
                    SolValidatedSignal.outcome.in_(["WIN", "LOSS"]),
                    SolValidatedSignal.timestamp >= windows["90d"]
                )
                rows = list((await session.execute(stmt)).scalars().all())

            if not rows:
                return {"status": "NO_DATA"}

            def calc_metrics(subset: List[SolValidatedSignal]) -> dict:
                n = len(subset)
                if n == 0:
                    return {"exp": 0.0, "pf": 0.0, "wr": 0.0, "trades": 0}
                wins = [r for r in subset if r.outcome == "WIN"]
                losses = [r for r in subset if r.outcome == "LOSS"]
                
                exp = sum(r.realized_rr for r in subset) / n
                wr = len(wins) / n
                
                gross_profit = sum(r.realized_rr for r in wins)
                gross_loss = abs(sum(r.realized_rr for r in losses))
                pf = gross_profit / gross_loss if gross_loss > 0 else 999.0
                
                return {"exp": round(exp, 3), "pf": round(pf, 2), "wr": round(wr*100, 1), "trades": n}

            report = {}
            for w_name, w_start in windows.items():
                subset = [r for r in rows if r.timestamp >= w_start]
                report[w_name] = calc_metrics(subset)

            # Analyze Stability
            # Compare 7d vs 90d to detect improvement or decay
            recent_exp = report["7d"]["exp"]
            baseline_exp = report["90d"]["exp"]
            
            if report["90d"]["trades"] < 50:
                stability_status = "INSUFFICIENT_DATA"
            elif recent_exp < 0 and baseline_exp > 0:
                stability_status = "EDGE_COLLAPSE"
            elif recent_exp < (baseline_exp * 0.5):
                stability_status = "EDGE_DECAY"
            elif recent_exp > (baseline_exp * 1.5):
                stability_status = "EDGE_IMPROVEMENT"
            else:
                stability_status = "STABLE"

            return {
                "status": "COMPUTED",
                "stability_status": stability_status,
                "windows": report
            }

        except Exception as e:
            logger.error(f"[EdgeStability] Analysis failed: {e}")
            return {"status": "ERROR"}
