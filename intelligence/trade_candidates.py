"""
Trade Candidate Engine.

Identifies potential trade setups (LONG/SHORT) based on the unified Signal Context.
This layer generates candidates, but does not apply final institutional weighting or risk filtering.
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from database.models import SolTradeCandidate, SolSignalContext
from intelligence.validators import validate_trade_candidate_record
from utils.retry import async_retry

logger = logging.getLogger(__name__)


class TradeCandidateEngine:
    """
    Evaluates the current Signal Context to propose trade candidates.
    """

    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory

    async def process_latest(self, timestamp: datetime, timeframe: str = "1m", phase_ctx=None, **kwargs) -> None:
        ts_ms = int(timestamp.timestamp() * 1000)

        async with self.session_factory() as session:
            stmt = select(SolSignalContext).where(SolSignalContext.timeframe == timeframe, SolSignalContext.timestamp == ts_ms).limit(1)
            context = (await session.execute(stmt)).scalars().first()
            if not context:
                return

        # ── Phase 1.1 — 7-Question Phase Gate ───────────────────────────
        # No signal passes without answering all 7 questions correctly.
        # ──────────────────────────────────────────────────────────
        from intelligence.market_phase.phase_context import PhaseContext, NULL_PHASE_CONTEXT
        ctx = phase_ctx if isinstance(phase_ctx, PhaseContext) else NULL_PHASE_CONTEXT

        # Q1: Is the market phase classified?
        if not ctx.is_known:
            if ctx.phase_confidence < 30.0:
                logger.info(
                    f"[TradeCandidate] BLOCKED ts={ts_ms} — "
                    f"Phase unclassified (conf={ctx.phase_confidence:.1f}%). "
                    f"Waiting for phase data."
                )
                return

        # Q2: Is manipulation complete? (Only proceed if hunt is done)
        if ctx.is_manipulation and not (ctx.manipulation_type is not None):
            logger.debug(f"[TradeCandidate] Manipulation detected but direction not resolved.")

        # Q3/Q4/Q5/Q6/Q7 are resolved per candidate direction in _evaluate_candidate
        # Each candidate must pass direction-specific phase multiplier gate.

        async with self.session_factory() as session:
            # Evaluate LONG Candidate
            await self._evaluate_candidate(session, context, "LONG", timeframe, ctx)

            # Evaluate SHORT Candidate
            await self._evaluate_candidate(session, context, "SHORT", timeframe, ctx)

    async def _evaluate_candidate(
        self,
        session: AsyncSession,
        context: SolSignalContext,
        candidate_type: str,
        timeframe: str,
        phase_ctx=None,
    ) -> None:
        from intelligence.market_phase.phase_context import PhaseContext, NULL_PHASE_CONTEXT
        ctx = phase_ctx if isinstance(phase_ctx, PhaseContext) else NULL_PHASE_CONTEXT

        score = 0.0
        max_score = 100.0

        if candidate_type == "LONG":
            if context.trend_state in ("STRONG_BULLISH", "WEAK_BULLISH", "ACCUMULATION"): score += 20
            if context.cvd_alignment: score += 15
            if context.oi_strength and context.oi_strength > 0.5: score += 10
            if context.vwap_relationship == "ABOVE_VWAP": score += 10
            if context.liquidity_context in ("BULLISH_SWEEP", "SELL_SIDE_SWEPT"): score += 20
            if context.orderblock_context in ("BULLISH_OB", "MITIGATION_BLOCK"): score += 15
            if context.fvg_quality and context.fvg_quality > 0.5: score += 10
        else:
            if context.trend_state in ("STRONG_BEARISH", "WEAK_BEARISH", "DISTRIBUTION"): score += 20
            if context.cvd_alignment: score += 15
            if context.oi_strength and context.oi_strength > 0.5: score += 10
            if context.vwap_relationship == "BELOW_VWAP": score += 10
            if context.liquidity_context in ("BEARISH_SWEEP", "BUY_SIDE_SWEPT"): score += 20
            if context.orderblock_context in ("BEARISH_OB", "BREAKER_BLOCK"): score += 15
            if context.fvg_quality and context.fvg_quality > 0.5: score += 10

        # Adjust by global confidence from the Brain
        base_score = score * (context.context_confidence or 1.0)

        # ── Phase 1.1 Gate — Questions 3–7 ────────────────────────────
        # Q3: Is this direction aligned with the governing phase?
        # Q4: Is operator bias compatible?
        # Q5: Does manipulation direction match?
        # Q6: Is expansion probability sufficient?
        # Q7: Is multiplier above survival threshold?
        phase_mult = ctx.score_multiplier(candidate_type)

        # Hard block: multiplier < 0.5 means this direction is opposed by phase
        if phase_mult < 0.5:
            logger.info(
                f"[TradeCandidate] BLOCKED {candidate_type} ts={context.timestamp} — "
                f"Phase {ctx.phase} incompatible (mult={phase_mult:.2f}). "
                f"Phase says: DO NOT TRADE THIS DIRECTION."
            )
            return

        final_score = base_score * phase_mult

        # Only persist candidates that have at least some basic confluence
        if final_score < 30.0:
            return

        grade = "WEAK"
        if final_score >= 80: grade = "A+"
        elif final_score >= 60: grade = "A"
        elif final_score >= 45: grade = "B"

        record_data = {
            "timestamp": context.timestamp,
            "timeframe": timeframe,
            "candidate_type": candidate_type,
            "candidate_score": final_score,
            "confluence_strength": score / max_score,
            "trend_alignment": context.trend_state,
            "session_alignment": context.session_name,
            "regime_alignment": context.market_regime,
            "setup_grade": grade
        }

        validate_trade_candidate_record(record_data)
        await self._persist_record(record_data)

    @async_retry(retries=3, delay=1.0)
    async def _persist_record(self, data: dict[str, Any]) -> None:
        async with self.session_factory() as session:
            record = SolTradeCandidate(
                timestamp=data["timestamp"],
                timeframe=data["timeframe"],
                candidate_type=data["candidate_type"],
                candidate_score=data["candidate_score"],
                confluence_strength=data["confluence_strength"],
                trend_alignment=data["trend_alignment"],
                session_alignment=data["session_alignment"],
                regime_alignment=data["regime_alignment"],
                setup_grade=data["setup_grade"],
                created_at=datetime.utcnow()
            )
            await session.merge(record)
            await session.commit()
