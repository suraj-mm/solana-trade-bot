"""
Structural Confluence Engine (The Brain).

Aggregates all intelligence signals (BOS, Sweeps, FVGs, Orderblocks, Trend, PD Arrays, Context)
into a final trade probability score and setup grade (A+, A, B, NOISE).
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from database.models import (
    SolStructureConfluence, SolOhlcv, SolFeatureStore, SolTrendState,
    SolPDArray, SolBOS, SolCHOCH, SolLiquiditySweep, SolFVG, SolOrderblock, SolSession
)
from intelligence.validators import validate_structure_confluence_record
from utils.retry import async_retry

logger = logging.getLogger(__name__)


class ConfluenceEngine:
    """
    Central decision intelligence engine that computes weighted confluence scores
    for bullish and bearish bias based on recent structural events and current context.
    """

    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory
        # Baseline Weights (can be dynamically adjusted by regime later)
        self.weights = {
            "BOS": 20,
            "CHOCH": 25,
            "SWEEP": 20,
            "FVG": 15,
            "ORDERBLOCK": 20,
            "CVD": 15,
            "OI": 10,
            "SESSION": 10,
            "TREND": 10,
            "PD_ARRAY": 15
        }
        self.max_score = sum(self.weights.values())

    async def process_latest(self, timestamp: datetime, timeframe: str = "1m") -> None:
        """
        Calculates confluence score for the current timestamp.
        """
        ts_ms = int(timestamp.timestamp() * 1000)

        async with self.session_factory() as session:
            # 1. Fetch current candle
            stmt_candle = select(SolOhlcv).where(SolOhlcv.timeframe == timeframe, SolOhlcv.timestamp == ts_ms).limit(1)
            candle = (await session.execute(stmt_candle)).scalars().first()
            if not candle:
                return

            # Lookback window for structural signals (e.g., last 30 minutes)
            lookback = ts_ms - (30 * 60 * 1000)

            # 2. Fetch context
            context = (await session.execute(select(SolFeatureStore).where(SolFeatureStore.timestamp == ts_ms).limit(1))).scalars().first()
            trend = (await session.execute(select(SolTrendState).where(SolTrendState.timestamp == ts_ms, SolTrendState.timeframe == timeframe).limit(1))).scalars().first()
            pd_array = (await session.execute(select(SolPDArray).where(SolPDArray.timestamp == ts_ms, SolPDArray.timeframe == timeframe).limit(1))).scalars().first()
            session_rec = (await session.execute(select(SolSession).where(SolSession.timestamp == ts_ms).limit(1))).scalars().first()

            # 3. Fetch recent structural events
            # We look for the MOST RECENT event within the lookback window.
            recent_bos = (await session.execute(
                select(SolBOS).where(SolBOS.timeframe == timeframe, SolBOS.timestamp >= lookback).order_by(SolBOS.timestamp.desc()).limit(1)
            )).scalars().first()

            recent_choch = (await session.execute(
                select(SolCHOCH).where(SolCHOCH.timeframe == timeframe, SolCHOCH.timestamp >= lookback).order_by(SolCHOCH.timestamp.desc()).limit(1)
            )).scalars().first()

            recent_sweep = (await session.execute(
                select(SolLiquiditySweep).where(SolLiquiditySweep.timeframe == timeframe, SolLiquiditySweep.timestamp >= lookback).order_by(SolLiquiditySweep.timestamp.desc()).limit(1)
            )).scalars().first()

            recent_fvg = (await session.execute(
                select(SolFVG).where(SolFVG.timeframe == timeframe, SolFVG.timestamp >= lookback).order_by(SolFVG.timestamp.desc()).limit(1)
            )).scalars().first()

            recent_ob = (await session.execute(
                select(SolOrderblock).where(SolOrderblock.timeframe == timeframe, SolOrderblock.timestamp >= lookback).order_by(SolOrderblock.timestamp.desc()).limit(1)
            )).scalars().first()

            # --- Calculate Bullish and Bearish Scores ---
            bullish_score = 0.0
            bearish_score = 0.0

            # BOS
            if recent_bos:
                multiplier = 1.0 if recent_bos.quality_score == "HIGH" else 0.5
                if recent_bos.bos_type == "BULLISH": bullish_score += self.weights["BOS"] * multiplier
                else: bearish_score += self.weights["BOS"] * multiplier

            # CHOCH
            if recent_choch:
                multiplier = recent_choch.confluence_score  # 0.0 to 1.0
                if recent_choch.choch_type == "BULLISH": bullish_score += self.weights["CHOCH"] * multiplier
                else: bearish_score += self.weights["CHOCH"] * multiplier

            # Sweep
            if recent_sweep:
                multiplier = recent_sweep.reversal_probability
                if recent_sweep.sweep_type == "BULLISH_SWEEP": bullish_score += self.weights["SWEEP"] * multiplier
                else: bearish_score += self.weights["SWEEP"] * multiplier

            # FVG
            if recent_fvg and recent_fvg.mitigation_state != "FULLY_MITIGATED":
                multiplier = 1.0 if recent_fvg.quality_score == "HIGH" else 0.5
                if recent_fvg.fvg_type == "BULLISH_FVG": bullish_score += self.weights["FVG"] * multiplier
                else: bearish_score += self.weights["FVG"] * multiplier

            # Orderblock
            if recent_ob and recent_ob.mitigation_state in ("FRESH", "PARTIAL"):
                multiplier = 1.0 if recent_ob.quality_score == "HIGH" else 0.5
                if recent_ob.ob_type in ("BULLISH_OB", "MITIGATION_BLOCK"): bullish_score += self.weights["ORDERBLOCK"] * multiplier
                else: bearish_score += self.weights["ORDERBLOCK"] * multiplier

            # PD Array (We want to buy in Discount, sell in Premium)
            if pd_array:
                if pd_array.premium_discount_state == "DISCOUNT":
                    bullish_score += self.weights["PD_ARRAY"]
                elif pd_array.premium_discount_state == "PREMIUM":
                    bearish_score += self.weights["PD_ARRAY"]

            # Feature Store Context
            if context:
                # CVD
                if (context.cvd or 0) > 0: bullish_score += self.weights["CVD"]
                elif (context.cvd or 0) < 0: bearish_score += self.weights["CVD"]

                # OI
                if (context.oi_delta or 0) > 0:
                    # Rising OI generally amplifies the current dominant structural score
                    if bullish_score > bearish_score: bullish_score += self.weights["OI"]
                    else: bearish_score += self.weights["OI"]

            # Session Context
            if session_rec and session_rec.session_strength > 0.5:
                # Active sessions give weight to the dominant bias
                if bullish_score > bearish_score: bullish_score += self.weights["SESSION"]
                else: bearish_score += self.weights["SESSION"]

            # Trend Context
            if trend:
                if trend.trend_state in ("STRONG_BULLISH", "WEAK_BULLISH", "ACCUMULATION"):
                    bullish_score += self.weights["TREND"] * (trend.continuation_probability or 1.0)
                elif trend.trend_state in ("STRONG_BEARISH", "WEAK_BEARISH", "DISTRIBUTION"):
                    bearish_score += self.weights["TREND"] * (trend.continuation_probability or 1.0)

            # Normalize Scores to 0-100 percentage
            max_possible = self.max_score
            b_score_norm = (bullish_score / max_possible) * 100.0
            s_score_norm = (bearish_score / max_possible) * 100.0
            
            # Dominant bias and confidence
            is_bullish_bias = b_score_norm >= s_score_norm
            dominant_score = max(b_score_norm, s_score_norm)
            confidence = dominant_score / 100.0

            # Setup Grading
            grade = "NOISE"
            if dominant_score >= 80:
                grade = "A+"
            elif dominant_score >= 60:
                grade = "A"
            elif dominant_score >= 40:
                grade = "B"

            # Context strings
            trend_align = trend.trend_state if trend else "UNKNOWN"
            session_align = session_rec.session_name if session_rec else "UNKNOWN"
            regime_align = context.market_regime if context else "UNKNOWN"

            record_data = {
                "timestamp": candle.timestamp,
                "timeframe": timeframe,
                "bullish_score": b_score_norm,
                "bearish_score": s_score_norm,
                "confidence_score": confidence,
                "setup_grade": grade,
                "trend_alignment": trend_align,
                "session_alignment": session_align,
                "regime_alignment": regime_align
            }

            validate_structure_confluence_record(record_data)
            await self._persist_record(record_data)

    @async_retry(retries=3, delay=1.0)
    async def _persist_record(self, data: dict[str, Any]) -> None:
        async with self.session_factory() as session:
            record = SolStructureConfluence(
                timestamp=data["timestamp"],
                timeframe=data["timeframe"],
                bullish_score=data["bullish_score"],
                bearish_score=data["bearish_score"],
                confidence_score=data["confidence_score"],
                setup_grade=data["setup_grade"],
                trend_alignment=data["trend_alignment"],
                session_alignment=data["session_alignment"],
                regime_alignment=data["regime_alignment"],
                created_at=datetime.utcnow()
            )
            await session.merge(record)
            await session.commit()
            if data['setup_grade'] in ("A+", "A"):
                logger.info(f"High probability setup detected at {data['timestamp']}: Grade {data['setup_grade']}, Confidence {data['confidence_score']:.2f}")
