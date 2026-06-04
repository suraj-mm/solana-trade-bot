"""
Signal Store (AI Training DB).

Aggregates all components of a PENDING/ACTIVE signal into a single large flat row.
Used as the foundational dataset for Machine Learning, Reinforcement Learning, and Backtesting.
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from database.models import (
    SolSignalStore, SolSignalState, SolSignalContext, SolSignalScore, 
    SolRiskProfile, SolFeatureStore, SolOhlcv
)
from intelligence.validators import validate_signal_store_record
from utils.retry import async_retry

logger = logging.getLogger(__name__)


class SignalStoreEngine:
    """
    Persists heavily contextualized feature vectors whenever a new signal is generated.
    """

    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory

    async def process_latest(self, timestamp: datetime, timeframe: str = "1m") -> None:
        ts_ms = int(timestamp.timestamp() * 1000)

        async with self.session_factory() as session:
            # Look for newly PENDING signals
            stmt_state = select(SolSignalState).where(
                SolSignalState.timestamp == ts_ms,
                SolSignalState.timeframe == timeframe,
                SolSignalState.current_state == "PENDING"
            )
            states = list((await session.execute(stmt_state)).scalars().all())

            for state in states:
                # 1. Has it already been stored?
                stmt_exist = select(SolSignalStore).where(SolSignalStore.signal_id == state.signal_id).limit(1)
                existing = (await session.execute(stmt_exist)).scalars().first()
                if existing:
                    continue

                # 2. Gather Data
                stmt_ctx = select(SolSignalContext).where(SolSignalContext.timestamp == state.timestamp).limit(1)
                ctx = (await session.execute(stmt_ctx)).scalars().first()

                stmt_score = select(SolSignalScore).where(SolSignalScore.timestamp == state.timestamp).limit(1)
                score = (await session.execute(stmt_score)).scalars().first()

                stmt_fs = select(SolFeatureStore).where(SolFeatureStore.timestamp == state.timestamp).limit(1)
                fs = (await session.execute(stmt_fs)).scalars().first()

                # Get the matching risk profile
                stmt_risk = select(SolRiskProfile).where(SolRiskProfile.timestamp == state.timestamp)
                risks = list((await session.execute(stmt_risk)).scalars().all())
                
                # Default to None, we'll try to find the best match based on context
                risk_data = {}
                if risks:
                    # just take the first one for the snapshot
                    target_risk = risks[0]
                    risk_data = {
                        "entry": target_risk.entry_price,
                        "sl": target_risk.stop_loss,
                        "tp": target_risk.take_profit,
                        "rr": target_risk.rr_ratio
                    }

                feature_vector = {
                    "regime": fs.market_regime if fs else None,
                    "atr": fs.atr if fs else None,
                    "cvd": fs.cvd if fs else None,
                    "oi_delta": fs.oi_delta if fs else None,
                    "trend": ctx.trend_state if ctx else None,
                    "liquidity": ctx.liquidity_context if ctx else None,
                    "vwap_rel": ctx.vwap_relationship if ctx else None
                }

                score_data = {
                    "confidence": score.signal_confidence if score else 0.0,
                    "tier": score.signal_tier if score else "NOISE",
                    "bullish": score.bullish_score if score else 0.0,
                    "bearish": score.bearish_score if score else 0.0
                }

                record_data = {
                    "timestamp": ts_ms,
                    "timeframe": timeframe,
                    "signal_id": state.signal_id,
                    "feature_vector": feature_vector,
                    "signal_score": score_data,
                    "risk_profile": risk_data,
                    "lifecycle_state": "PENDING",
                    "outcome_placeholder": None
                }
                
                validate_signal_store_record(record_data)
                await self._persist_record(record_data)


    @async_retry(retries=3, delay=1.0)
    async def _persist_record(self, data: dict[str, Any]) -> None:
        async with self.session_factory() as session:
            record = SolSignalStore(
                timestamp=data["timestamp"],
                timeframe=data["timeframe"],
                signal_id=data["signal_id"],
                feature_vector=data["feature_vector"],
                signal_score=data["signal_score"],
                risk_profile=data["risk_profile"],
                lifecycle_state=data["lifecycle_state"],
                outcome_placeholder=data["outcome_placeholder"],
                created_at=datetime.utcnow()
            )
            await session.merge(record)
            await session.commit()
