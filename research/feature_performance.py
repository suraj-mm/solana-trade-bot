"""
Feature Performance Engine.

Analyzes the statistical edge of specific AI features (e.g. Bullish Sweep + FVG)
by mapping SolSignalStore feature vectors to SolTradeOutcomes.
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from database.models import SolFeaturePerformance, SolTradeOutcome, SolSignalStore
from intelligence.validators import validate_feature_performance_record
from utils.retry import async_retry

logger = logging.getLogger(__name__)


class FeaturePerformanceEngine:
    """
    Identifies which confluence factors actually generate edge.
    """

    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory

    async def analyze_features(self, backtest_id: str) -> None:
        """
        Groups trade outcomes by the features present in their original signal store record.
        """
        async with self.session_factory() as session:
            # Join Outcomes with Signal Store Features
            # In a real DB with massive scale, this would be a complex analytical query or materialized view.
            # We simulate the Python side grouping here.
            stmt = select(SolTradeOutcome, SolSignalStore).join(
                SolSignalStore, SolTradeOutcome.signal_id == SolSignalStore.signal_id
            ).where(SolTradeOutcome.backtest_id == backtest_id)
            
            results = list(await session.execute(stmt))
            
            if not results:
                return
            
            # Map features to outcomes
            feature_stats = {} # feature_name -> { feature_value -> { wins: 0, total: 0, rr_sum: 0 } }
            
            for outcome, store in results:
                fv = store.feature_vector or {}
                # Example features to track
                track_keys = ["regime", "trend", "liquidity"]
                
                for key in track_keys:
                    val = fv.get(key)
                    if not val:
                        continue
                    
                    if key not in feature_stats:
                        feature_stats[key] = {}
                    if val not in feature_stats[key]:
                        feature_stats[key][val] = {"wins": 0, "total": 0, "rr_sum": 0.0}
                        
                    feature_stats[key][val]["total"] += 1
                    feature_stats[key][val]["rr_sum"] += outcome.rr_achieved
                    if outcome.outcome == "WIN":
                        feature_stats[key][val]["wins"] += 1
            
            # Persist stats
            for feat_name, values in feature_stats.items():
                for feat_val, stats in values.items():
                    total = stats["total"]
                    if total == 0:
                        continue
                        
                    win_rate = (stats["wins"] / total) * 100.0
                    avg_rr = stats["rr_sum"] / total
                    
                    record_data = {
                        "backtest_id": backtest_id,
                        "feature_name": feat_name,
                        "feature_value": str(feat_val),
                        "win_rate": win_rate,
                        "avg_rr": avg_rr,
                        "sample_size": total
                    }
                    
                    validate_feature_performance_record(record_data)
                    await self._persist_record(record_data)


    @async_retry(retries=3, delay=1.0)
    async def _persist_record(self, data: dict[str, Any]) -> None:
        async with self.session_factory() as session:
            record = SolFeaturePerformance(
                backtest_id=data["backtest_id"],
                feature_name=data["feature_name"],
                feature_value=data["feature_value"],
                win_rate=data["win_rate"],
                avg_rr=data["avg_rr"],
                sample_size=data["sample_size"],
                created_at=datetime.utcnow()
            )
            await session.merge(record)
            await session.commit()
