"""
Signal Validation Engine.

The final gatekeeper. Scans scored candidates and risk profiles for fatal flaws
(low volume, counter-trend, dead sessions) and explicitly REJECTS or APPROVES the signal.
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from database.models import (
    SolSignalValidation, SolSignalScore, SolRiskProfile, SolFeatureStore,
    SolTradeCandidate
)
from intelligence.validators import validate_signal_validation_record
from utils.retry import async_retry

logger = logging.getLogger(__name__)


class SignalValidationEngine:
    """
    Applies strict disqualification rules to trade candidates before they can be executed.
    """

    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory

    async def process_latest(self, timestamp: datetime, timeframe: str = "1m") -> None:
        ts_ms = int(timestamp.timestamp() * 1000)

        async with self.session_factory() as session:
            # 1. Fetch Candidates, Scores, and Risk Profiles
            stmt_cands = select(SolTradeCandidate).where(SolTradeCandidate.timeframe == timeframe, SolTradeCandidate.timestamp == ts_ms)
            candidates = list((await session.execute(stmt_cands)).scalars().all())

            if not candidates:
                return

            stmt_fs = select(SolFeatureStore).where(SolFeatureStore.timestamp == ts_ms).limit(1)
            fs = (await session.execute(stmt_fs)).scalars().first()

            for cand in candidates:
                # Fetch related score and risk
                stmt_score = select(SolSignalScore).where(SolSignalScore.timeframe == timeframe, SolSignalScore.timestamp == ts_ms).limit(1)
                score = (await session.execute(stmt_score)).scalars().first()

                stmt_risk = select(SolRiskProfile).where(
                    SolRiskProfile.timeframe == timeframe, 
                    SolRiskProfile.timestamp == ts_ms,
                    SolRiskProfile.candidate_type == cand.candidate_type
                ).limit(1)
                risk = (await session.execute(stmt_risk)).scalars().first()

                status = "VALID"
                reason = "NONE"
                risk_flag = False
                val_score = 100.0

                # RULE 1: Session Dead Zone
                if cand.session_alignment == "ASIAN_DEAD_ZONE":
                    status = "REJECTED"
                    reason = "DEAD_SESSION_LOW_VOLUME"
                    val_score = 0.0

                # RULE 2: Counter Trend
                elif cand.candidate_type == "LONG" and cand.trend_alignment in ("STRONG_BEARISH", "DISTRIBUTION"):
                    status = "REJECTED"
                    reason = "COUNTER_TREND"
                    val_score = 10.0
                elif cand.candidate_type == "SHORT" and cand.trend_alignment in ("STRONG_BULLISH", "ACCUMULATION"):
                    status = "REJECTED"
                    reason = "COUNTER_TREND"
                    val_score = 10.0

                # RULE 3: Poor Risk Reward
                elif risk and risk.risk_grade == "POOR":
                    status = "REJECTED"
                    reason = "POOR_RISK_REWARD"
                    val_score = 20.0

                # RULE 4: Low Signal Strength
                elif score and score.signal_tier == "NOISE":
                    status = "REJECTED"
                    reason = "LOW_CONFIDENCE_NOISE"
                    val_score = 30.0

                # RULE 5: Weak OI Confirmation (Downgrade to WEAK_SIGNAL)
                elif fs and (fs.oi_delta is None or abs(fs.oi_delta) < 1000):
                    if status == "VALID":
                        status = "WEAK_SIGNAL"
                        reason = "WEAK_OI_CONFIRMATION"
                        val_score -= 20.0

                # Set Risk Flag if high volatility
                if fs and fs.market_regime == "VOLATILE":
                    risk_flag = True
                    if status == "VALID":
                        status = "HIGH_RISK"
                        reason = "HIGH_VOLATILITY_REGIME"
                        val_score -= 10.0

                record_data = {
                    "timestamp": ts_ms,
                    "timeframe": timeframe,
                    "candidate_type": cand.candidate_type,
                    "validation_status": status,
                    "rejection_reason": reason,
                    "validation_score": val_score,
                    "risk_flag": risk_flag
                }

                validate_signal_validation_record(record_data)
                await self._persist_record(record_data)
                
                if status == "VALID":
                    logger.info(f"Signal {cand.candidate_type} passed validation at {ts_ms}. Score: {val_score}")

    @async_retry(retries=3, delay=1.0)
    async def _persist_record(self, data: dict[str, Any]) -> None:
        async with self.session_factory() as session:
            record = SolSignalValidation(
                timestamp=data["timestamp"],
                timeframe=data["timeframe"],
                candidate_type=data["candidate_type"],
                validation_status=data["validation_status"],
                rejection_reason=data["rejection_reason"],
                validation_score=data["validation_score"],
                risk_flag=data["risk_flag"],
                created_at=datetime.utcnow()
            )
            await session.merge(record)
            await session.commit()
