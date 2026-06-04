"""
Signal Scoring Engine.

Applies dynamic, regime-aware institutional weighting to evaluate Trade Candidates.
Outputs the final definitive signal confidence and tier.
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from database.models import SolSignalScore, SolTradeCandidate, SolSignalContext
from intelligence.validators import validate_signal_score_record
from utils.retry import async_retry

logger = logging.getLogger(__name__)


class SignalScoringEngine:
    """
    Evaluates candidates using adaptive weights based on market regime and volatility.
    """

    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory

        # Base Weights
        self.base_weights = {
            "TREND": 20,
            "SWEEP": 15,
            "FVG": 10,
            "OB": 10,
            "OI": 15,
            "CVD": 15,
            "SESSION": 5,
            "REGIME": 10
        }

    async def process_latest(self, timestamp: datetime, timeframe: str = "1m", phase_ctx=None, **kwargs) -> None:
        ts_ms = int(timestamp.timestamp() * 1000)

        async with self.session_factory() as session:
            stmt_ctx = select(SolSignalContext).where(SolSignalContext.timeframe == timeframe, SolSignalContext.timestamp == ts_ms).limit(1)
            context = (await session.execute(stmt_ctx)).scalars().first()
            if not context:
                return

            stmt_cands = select(SolTradeCandidate).where(SolTradeCandidate.timeframe == timeframe, SolTradeCandidate.timestamp == ts_ms)
            candidates = list((await session.execute(stmt_cands)).scalars().all())

            if not candidates:
                return

        # ── Phase 1.1: Resolve PhaseContext ────────────────────────────
        from intelligence.market_phase.phase_context import PhaseContext, NULL_PHASE_CONTEXT
        ctx = phase_ctx if isinstance(phase_ctx, PhaseContext) else NULL_PHASE_CONTEXT

        # Phase gate: refuse to score if phase is completely unknown
        if ctx.phase == "UNKNOWN" and ctx.phase_confidence < 30.0:
            logger.info(
                f"[SignalScoring] BLOCKED ts={ts_ms} — "
                f"Phase UNKNOWN (conf={ctx.phase_confidence:.1f}%). "
                f"Insufficient phase data for scoring."
            )
            return

        async with self.session_factory() as session:

            # Determine Dynamic Weights based on Regime
            weights = self.base_weights.copy()
            if context.market_regime == "TRENDING":
                weights["TREND"] = 30
                weights["SWEEP"] = 10  # Pullbacks are shallow
            elif context.market_regime == "VOLATILE":
                weights["SWEEP"] = 25  # Stop hunts are huge
                weights["OI"] = 10
                weights["CVD"] = 10
            elif context.market_regime == "RANGING":
                weights["SWEEP"] = 20
                weights["OB"] = 15     # Edges of the range
                weights["TREND"] = 5

            bullish_score = 0.0
            bearish_score = 0.0

            for cand in candidates:
                # Base candidate score is derived from its raw confluence strength
                raw_strength = cand.confluence_strength or 0.0
                adjusted = 0.0
                
                # Apply regime-aware weighting based on context flags
                if cand.trend_alignment in ("STRONG_BULLISH", "STRONG_BEARISH"):
                    adjusted += weights["TREND"]
                
                if "SWEEP" in context.liquidity_context:
                    adjusted += weights["SWEEP"]
                
                if context.fvg_quality and context.fvg_quality > 0.7:
                    adjusted += weights["FVG"]
                    
                if "OB" in context.orderblock_context or "BLOCK" in context.orderblock_context:
                    adjusted += weights["OB"]
                    
                if context.oi_strength and context.oi_strength > 0.7:
                    adjusted += weights["OI"]
                    
                if context.cvd_alignment:
                    adjusted += weights["CVD"]
                    
                if context.session_name not in ("UNKNOWN", "ASIAN_DEAD_ZONE"):
                    adjusted += weights["SESSION"]
                    
                if cand.regime_alignment == context.market_regime:
                    adjusted += weights["REGIME"]

                # Max possible adjusted is sum of all weights
                total_weight = sum(weights.values())
                final_normalized = (adjusted / total_weight) * 100.0

                # ── Phase 1.1: Apply Phase Score Multiplier ────────────────
                direction = cand.candidate_type  # "LONG" or "SHORT"
                phase_mult = ctx.score_multiplier(direction)
                phase_adjusted = final_normalized * phase_mult

                logger.debug(
                    f"[SignalScoring] Phase={ctx.phase} Dir={direction} "
                    f"Mult={phase_mult:.2f} "
                    f"Score: {final_normalized:.1f} → {phase_adjusted:.1f}"
                )

                if cand.candidate_type == "LONG":
                    bullish_score = phase_adjusted
                else:
                    bearish_score = phase_adjusted

            # The final signal confidence is the max of bullish/bearish setups present
            confidence = max(bullish_score, bearish_score)
            
            tier = "NOISE"
            strength = "WEAK"
            if confidence >= 85:
                tier = "INSTITUTIONAL"
                strength = "EXTREME"
            elif confidence >= 70:
                tier = "HIGH"
                strength = "STRONG"
            elif confidence >= 50:
                tier = "MEDIUM"
                strength = "MODERATE"

            record_data = {
                "timestamp": ts_ms,
                "timeframe": timeframe,
                "bullish_score": bullish_score,
                "bearish_score": bearish_score,
                "signal_confidence": confidence,
                "signal_strength": strength,
                "signal_tier": tier,
                "regime_context": context.market_regime,
                "session_context": context.session_name
            }

            validate_signal_score_record(record_data)
            await self._persist_record(record_data)

    @async_retry(retries=3, delay=1.0)
    async def _persist_record(self, data: dict[str, Any]) -> None:
        async with self.session_factory() as session:
            record = SolSignalScore(
                timestamp=data["timestamp"],
                timeframe=data["timeframe"],
                bullish_score=data["bullish_score"],
                bearish_score=data["bearish_score"],
                signal_confidence=data["signal_confidence"],
                signal_strength=data["signal_strength"],
                signal_tier=data["signal_tier"],
                regime_context=data["regime_context"],
                session_context=data["session_context"],
                created_at=datetime.utcnow()
            )
            await session.merge(record)
            await session.commit()
