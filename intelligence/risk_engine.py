"""
Risk Engine.

Calculates dynamic, structure and volatility (ATR)-based risk profiles.
Generates invalidation points (Stop Loss) and liquidity targets (Take Profit).
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from database.models import (
    SolRiskProfile, SolTradeCandidate, SolOhlcv, SolFeatureStore,
    SolMarketStructure
)
from intelligence.validators import validate_risk_profile_record
from utils.retry import async_retry

logger = logging.getLogger(__name__)


class RiskEngine:
    """
    Computes institutional risk parameters for potential trade candidates.
    """

    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory
        # Multipliers for dynamic ATR padding
        self.base_atr_multiplier = 0.5
        self.tp_atr_multiplier = 2.0

    async def process_latest(self, timestamp: datetime, timeframe: str = "1m") -> None:
        ts_ms = int(timestamp.timestamp() * 1000)

        async with self.session_factory() as session:
            # Check for active candidates at this timestamp
            stmt_cands = select(SolTradeCandidate).where(SolTradeCandidate.timeframe == timeframe, SolTradeCandidate.timestamp == ts_ms)
            candidates = list((await session.execute(stmt_cands)).scalars().all())

            if not candidates:
                return

            # Fetch Context (ATR, current price)
            stmt_candle = select(SolOhlcv).where(SolOhlcv.timeframe == timeframe, SolOhlcv.timestamp == ts_ms).limit(1)
            candle = (await session.execute(stmt_candle)).scalars().first()

            stmt_fs = select(SolFeatureStore).where(SolFeatureStore.timestamp == ts_ms).limit(1)
            fs = (await session.execute(stmt_fs)).scalars().first()

            if not candle or not fs:
                return

            # Fetch recent structure for Stop Loss placement
            stmt_high = select(SolMarketStructure).where(SolMarketStructure.timeframe == timeframe, SolMarketStructure.swing_type == "SWING_HIGH").order_by(SolMarketStructure.timestamp.desc()).limit(1)
            recent_high = (await session.execute(stmt_high)).scalars().first()

            stmt_low = select(SolMarketStructure).where(SolMarketStructure.timeframe == timeframe, SolMarketStructure.swing_type == "SWING_LOW").order_by(SolMarketStructure.timestamp.desc()).limit(1)
            recent_low = (await session.execute(stmt_low)).scalars().first()

            atr = fs.atr or 0.0
            # If in expansion, widen stops
            atr_pad = self.base_atr_multiplier * atr
            if fs.market_regime == "EXPANSION" or fs.market_regime == "VOLATILE":
                atr_pad = 1.0 * atr

            for cand in candidates:
                entry = candle.close
                sl = 0.0
                tp = 0.0
                struct_ctx = "NONE"

                if cand.candidate_type == "LONG":
                    # SL below the most recent swing low minus ATR padding
                    if recent_low:
                        sl = recent_low.structure_level - atr_pad
                        struct_ctx = "BELOW_SWING_LOW"
                    else:
                        sl = entry - (atr * 1.5)
                        struct_ctx = "ATR_BASED"
                    
                    tp = entry + ((entry - sl) * self.tp_atr_multiplier) # Base target is 2R

                elif cand.candidate_type == "SHORT":
                    # SL above the most recent swing high plus ATR padding
                    if recent_high:
                        sl = recent_high.structure_level + atr_pad
                        struct_ctx = "ABOVE_SWING_HIGH"
                    else:
                        sl = entry + (atr * 1.5)
                        struct_ctx = "ATR_BASED"

                    tp = entry - ((sl - entry) * self.tp_atr_multiplier)

                # R:R Calculation
                risk = abs(entry - sl)
                reward = abs(tp - entry)
                rr = reward / risk if risk > 0 else 0.0

                grade = "POOR"
                if rr >= 3.0: grade = "EXCELLENT"
                elif rr >= 2.0: grade = "GOOD"
                elif rr >= 1.0: grade = "ACCEPTABLE"

                record_data = {
                    "timestamp": ts_ms,
                    "timeframe": timeframe,
                    "candidate_type": cand.candidate_type,
                    "entry_price": entry,
                    "stop_loss": sl,
                    "take_profit": tp,
                    "rr_ratio": rr,
                    "atr_context": atr,
                    "structure_context": struct_ctx,
                    "volatility_adjustment": atr_pad,
                    "risk_grade": grade
                }

                validate_risk_profile_record(record_data)
                await self._persist_record(record_data)

    @async_retry(retries=3, delay=1.0)
    async def _persist_record(self, data: dict[str, Any]) -> None:
        async with self.session_factory() as session:
            record = SolRiskProfile(
                timestamp=data["timestamp"],
                timeframe=data["timeframe"],
                candidate_type=data["candidate_type"],
                entry_price=data["entry_price"],
                stop_loss=data["stop_loss"],
                take_profit=data["take_profit"],
                rr_ratio=data["rr_ratio"],
                atr_context=data["atr_context"],
                structure_context=data["structure_context"],
                volatility_adjustment=data["volatility_adjustment"],
                risk_grade=data["risk_grade"],
                created_at=datetime.utcnow()
            )
            await session.merge(record)
            await session.commit()
