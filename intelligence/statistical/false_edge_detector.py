"""
PHASE 11.5 MODULE 6: FALSE EDGE DETECTOR
========================================
Detects curve-fitting by identifying:
- Small Sample Wins
- Regime-Specific Overfitting
- Confidence Inflation
"""
from __future__ import annotations
import logging
from typing import Dict, Any, List

from sqlalchemy import select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.ext.asyncio import AsyncSession

from database.models import SolValidatedSignal

logger = logging.getLogger(__name__)

class FalseEdgeDetector:
    def __init__(self, session_factory: sessionmaker[AsyncSession]):
        self.session_factory = session_factory

    async def detect_false_edges(self) -> Dict[str, Any]:
        try:
            async with self.session_factory() as session:
                stmt = select(SolValidatedSignal).where(SolValidatedSignal.outcome.in_(["WIN", "LOSS"]))
                rows = list((await session.execute(stmt)).scalars().all())

            if not rows:
                return {"status": "NO_DATA"}

            alerts = []

            # Group by setup
            setups = {}
            for r in rows:
                s = r.setup_type
                if s not in setups:
                    setups[s] = {"wins": 0, "losses": 0, "rr": 0.0, "phases": set(), "high_conf_trades": 0, "high_conf_wins": 0}
                
                if r.outcome == "WIN":
                    setups[s]["wins"] += 1
                    if r.confidence_score and r.confidence_score >= 80:
                        setups[s]["high_conf_wins"] += 1
                else:
                    setups[s]["losses"] += 1
                    
                setups[s]["rr"] += r.realized_rr
                if r.market_phase:
                    setups[s]["phases"].add(r.market_phase)
                    
                if r.confidence_score and r.confidence_score >= 80:
                    setups[s]["high_conf_trades"] += 1

            for s_name, data in setups.items():
                total = data["wins"] + data["losses"]
                exp = data["rr"] / total if total > 0 else 0
                
                # 1. Small Sample Wins
                if exp > 0.5 and total < 30:
                    alerts.append(f"Small Sample Win: Setup '{s_name}' has {exp:.2f}R expectancy but only {total} trades.")
                    
                # 2. Regime-Specific Overfitting
                if exp > 0 and len(data["phases"]) == 1 and total >= 30:
                    alerts.append(f"Regime Overfit: Setup '{s_name}' only profits in a single market phase ({list(data['phases'])[0]}).")
                    
                # 3. Confidence Inflation
                if data["high_conf_trades"] >= 10:
                    hc_wr = data["high_conf_wins"] / data["high_conf_trades"]
                    if hc_wr < 0.5:
                        alerts.append(f"Confidence Inflation: Setup '{s_name}' predicts >80% confidence but wins only {hc_wr*100:.1f}%.")

            return {
                "status": "COMPUTED",
                "false_edge_alerts": alerts,
                "is_clean": len(alerts) == 0
            }

        except Exception as e:
            logger.error(f"[FalseEdge] Detection failed: {e}")
            return {"status": "ERROR"}
