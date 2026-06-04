"""
Trend State Engine.

Classifies overarching market trend state (Strong Bullish, Compression, Accumulation, etc.)
by combining structural swings, CVD, Open Interest, and volume momentum.
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from database.models import SolTrendState, SolOhlcv, SolFeatureStore, SolMarketStructure
from intelligence.validators import validate_trend_state_record
from utils.retry import async_retry

logger = logging.getLogger(__name__)


class TrendStateEngine:
    """
    Synthesizes market structure, volume, CVD, and Open Interest to classify the current trend state
    and transition probabilities.
    """

    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory

    async def process_latest(self, timestamp: datetime, timeframe: str = "1m") -> None:
        """
        Process the latest OHLCV data to classify the trend state.
        """
        ts_ms = int(timestamp.timestamp() * 1000)

        async with self.session_factory() as session:
            # 1. Fetch latest candle and feature context
            stmt_candle = (
                select(SolOhlcv)
                .where(SolOhlcv.timeframe == timeframe, SolOhlcv.timestamp == ts_ms)
                .limit(1)
            )
            res_candle = await session.execute(stmt_candle)
            candle = res_candle.scalars().first()
            if not candle:
                return

            stmt_context = (
                select(SolFeatureStore)
                .where(SolFeatureStore.timestamp == candle.timestamp)
                .limit(1)
            )
            res_context = await session.execute(stmt_context)
            context = res_context.scalars().first()
            if not context:
                return

            # 2. Fetch last 2 major structural swings to determine structure alignment
            stmt_swings = (
                select(SolMarketStructure)
                .where(SolMarketStructure.timeframe == timeframe)
                .order_by(SolMarketStructure.timestamp.desc())
                .limit(2)
            )
            res_swings = await session.execute(stmt_swings)
            swings = list(res_swings.scalars().all())

            # Default logic for trend state
            structure_bullish = False
            structure_bearish = False
            compression = False

            if len(swings) >= 2:
                recent = swings[0]
                prev = swings[1]
                if recent.higher_lower_flag in ("HIGHER_HIGH", "HIGHER_LOW"):
                    structure_bullish = True
                elif recent.higher_lower_flag in ("LOWER_LOW", "LOWER_HIGH"):
                    structure_bearish = True

            # 3. Analyze Regime and Feature Alignment
            state = "COMPRESSION"
            continuation_prob = 0.5
            reversal_prob = 0.5
            trend_strength = 0.0

            # Incorporating Market Regime and ADX
            if context.market_regime == "TRENDING":
                trend_strength = min((context.adx or 0.0) / 100.0, 1.0)
                if structure_bullish and (context.cvd or 0) > 0:
                    state = "STRONG_BULLISH"
                    continuation_prob = 0.7 + (trend_strength * 0.2)
                    reversal_prob = 1.0 - continuation_prob
                elif structure_bearish and (context.cvd or 0) < 0:
                    state = "STRONG_BEARISH"
                    continuation_prob = 0.7 + (trend_strength * 0.2)
                    reversal_prob = 1.0 - continuation_prob
                elif structure_bullish:
                    state = "WEAK_BULLISH" # Structurally bullish but missing CVD support
                    continuation_prob = 0.55
                elif structure_bearish:
                    state = "WEAK_BEARISH"
                    continuation_prob = 0.55

            elif context.market_regime == "VOLATILE":
                # High volatility often precedes or characterizes Expansion
                state = "EXPANSION"
                trend_strength = min((context.rvol or 1.0) / 3.0, 1.0)
                # Hard to predict direction without specific breakout
                continuation_prob = 0.5
                reversal_prob = 0.5

            elif context.market_regime == "RANGING":
                if structure_bullish:
                    state = "DISTRIBUTION"  # Range after bullish structure -> possible distribution
                    reversal_prob = 0.6
                    continuation_prob = 0.4
                elif structure_bearish:
                    state = "ACCUMULATION"  # Range after bearish structure -> possible accumulation
                    reversal_prob = 0.6
                    continuation_prob = 0.4
                else:
                    state = "COMPRESSION"
            else:
                # LOW_VOL
                state = "COMPRESSION"
                reversal_prob = 0.5
                continuation_prob = 0.5
                trend_strength = 0.1

            record_data = {
                "timestamp": candle.timestamp,
                "timeframe": timeframe,
                "trend_state": state,
                "trend_strength": trend_strength,
                "continuation_probability": min(max(continuation_prob, 0.0), 1.0),
                "reversal_probability": min(max(reversal_prob, 0.0), 1.0),
                "compression_flag": state == "COMPRESSION",
                "expansion_flag": state == "EXPANSION",
            }
            
            validate_trend_state_record(record_data)
            await self._persist_record(record_data)

    @async_retry(retries=3, delay=1.0)
    async def _persist_record(self, data: dict[str, Any]) -> None:
        async with self.session_factory() as session:
            record = SolTrendState(
                timestamp=data["timestamp"],
                timeframe=data["timeframe"],
                trend_state=data["trend_state"],
                trend_strength=data["trend_strength"],
                continuation_probability=data["continuation_probability"],
                reversal_probability=data["reversal_probability"],
                compression_flag=data["compression_flag"],
                expansion_flag=data["expansion_flag"],
                created_at=datetime.utcnow()
            )
            await session.merge(record)
            await session.commit()
