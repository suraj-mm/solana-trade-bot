"""
Market Narrative Engine — Tier 2.5
=====================================
Transforms raw Tier 1+2 intelligence into a human-readable market story.

Answers:
  1. What is happening in the market right now?
  2. Why is it happening?
  3. What is likely to happen next?

Narrative is determined by Phase + Context + Structure.
Once generated, it informs all downstream Tiers (3-13).
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.ext.asyncio import AsyncSession

from database.models import SolTrendState, SolLiquidityPool, SolMarketNarrative
from intelligence.market_phase.phase_context import PhaseContext, NULL_PHASE_CONTEXT
from intelligence.context.context_snapshot import ContextSnapshot, NULL_CONTEXT_SNAPSHOT
from intelligence.narrative.narrative_context import (
    NarrativeContext, NULL_NARRATIVE_CONTEXT,
    NT_ACCUMULATION, NT_EXPANSION_BULLISH, NT_EXPANSION_BEARISH,
    NT_DISTRIBUTION, NT_MANIP_BULLISH, NT_MANIP_BEARISH,
    NT_RE_ACCUMULATION, NT_RE_DISTRIBUTION, NT_CONSOLIDATION, NT_UNKNOWN,
    NT_TO_NS_MAP, NS_UNKNOWN,
)
from utils.retry import async_retry

logger = logging.getLogger(__name__)


# ── Narrative Templates ────────────────────────────────────────────────────────
# Each template is a tuple of (what, why, next, action)

def _accum_narrative(phase: PhaseContext, ctx: ContextSnapshot) -> tuple[str, str, str, str]:
    rh = phase.range_high or 0
    rl = phase.range_low  or 0
    w  = f"{what_is_happening}" if (what_is_happening := f"{rh:.2f}-{rl:.2f}" if rh and rl else "an unresolved range") else "an unresolved range"
    return (
        f"Price is constructing an institutional accumulation cause within {w}. "
        f"Phase confidence: {phase.phase_confidence:.0f}%.",
        f"Institutions are systematically absorbing sell-side supply. "
        f"Volume compression and CVD stability indicate patient accumulation. "
        f"Context is {ctx.context_alignment} with {ctx.htf_governing_bias} HTF bias.",
        f"Expect a Wyckoff Spring (sweep below {rl:.2f}) to hunt buy-side stops "
        f"before explosive bullish expansion. After Spring retest, go LONG.",
        f"Wait for Spring below {rl:.2f}. Enter on reversal candle. Target HTF liquidity above {rh:.2f}.",
    )


def _expansion_bull_narrative(phase: PhaseContext, ctx: ContextSnapshot, liq_level: float = 0) -> tuple[str, str, str, str]:
    target = f"{liq_level:.2f}" if liq_level else "next major liquidity pool"
    return (
        f"Market is in bullish expansion. Institutional markup phase is active. "
        f"Phase strength: {phase.phase_strength}.",
        f"Accumulation cause has been completed. Smart money is now distributing inventory at higher prices. "
        f"HTF bias is {ctx.htf_governing_bias} with {ctx.context_grade} context quality.",
        f"Continue bullish expansion toward {target}. Pullbacks to OB/FVG are buying opportunities.",
        f"Enter on pullbacks to Order Blocks or FVGs. Do NOT fade the trend. Target: {target}.",
    )


def _expansion_bear_narrative(phase: PhaseContext, ctx: ContextSnapshot, liq_level: float = 0) -> tuple[str, str, str, str]:
    target = f"{liq_level:.2f}" if liq_level else "next major liquidity pool below"
    return (
        f"Market is in bearish expansion. Institutional markdown phase is active. "
        f"Phase strength: {phase.phase_strength}.",
        f"Distribution cause has been completed. Smart money is now covering longs and adding shorts. "
        f"HTF bias is {ctx.htf_governing_bias}.",
        f"Continue bearish expansion toward {target}. Rallies to OB/FVG are selling opportunities.",
        f"Enter shorts on rallies to Order Blocks or FVGs. Do NOT buy this market. Target: {target}.",
    )


def _distribution_narrative(phase: PhaseContext, ctx: ContextSnapshot) -> tuple[str, str, str, str]:
    rh = phase.range_high or 0
    return (
        f"Price is constructing an institutional distribution cause near {rh:.2f}. "
        f"Phase confidence: {phase.phase_confidence:.0f}%.",
        f"Institutions are offloading inventory at a premium. Buyer traps (Upthrusts) "
        f"are engineered to create demand for institutions to sell into.",
        f"Expect an Upthrust After Distribution (UTAD) above {rh:.2f} as a final bull trap, "
        f"followed by bearish expansion. AVOID longs.",
        f"Wait for UTAD above {rh:.2f}. Enter short on rejection candle. Target: bearish expansion.",
    )


def _manip_bull_narrative(phase: PhaseContext) -> tuple[str, str, str, str]:
    swept = phase.range_low or 0
    hunt  = "complete" if not phase.is_manipulation else "in progress"
    return (
        f"Bullish manipulation sweep detected. Institutional stop hunt targeted "
        f"{swept:.2f} ({hunt}).",
        f"Institutions needed sell-side liquidity to fill large long positions. "
        f"This engineered move below {swept:.2f} provided the fuel.",
        f"After sweep confirmation, expect aggressive bullish reversal. "
        f"This IS the entry signal \u2014 the manipulation creates the opportunity.",
        f"Enter LONG on reversal candle close above {swept:.2f}. "
        f"Stop below manipulation low. Target: pre-sweep high.",
    )


def _manip_bear_narrative(phase: PhaseContext) -> tuple[str, str, str, str]:
    swept = phase.range_high or 0
    hunt  = "complete" if not phase.is_manipulation else "in progress"
    return (
        f"Bearish manipulation sweep detected. Institutional stop hunt targeted "
        f"{swept:.2f} ({hunt}).",
        f"Institutions needed buy-side liquidity to fill large short positions. "
        f"This engineered move above {swept:.2f} provided the fuel.",
        f"After sweep confirmation, expect aggressive bearish reversal. "
        f"This IS the entry signal.",
        f"Enter SHORT on rejection candle close below {swept:.2f}. "
        f"Stop above manipulation high. Target: pre-sweep low.",
    )


def _consolidation_narrative(ctx: ContextSnapshot) -> tuple[str, str, str, str]:
    return (
        f"Market is in consolidation. No clear institutional phase detected.",
        f"Price is ranging without directional commitment. "
        f"HTF bias is {ctx.htf_governing_bias} but structure is unclear.",
        f"Wait for phase clarity before committing to a direction. "
        f"Watch for breakout of current range with volume.",
        f"No trade. Wait for phase classification above 60% confidence.",
    )


def _determine_narrative_type(phase: PhaseContext, ctx: ContextSnapshot) -> str:
    p = phase.phase
    if p == "ACCUMULATION":
        return NT_ACCUMULATION
    if p == "DISTRIBUTION":
        return NT_DISTRIBUTION
    if p == "MANIPULATION":
        mt = phase.manipulation_type or ""
        if mt == "BULLISH": return NT_MANIP_BULLISH
        if mt == "BEARISH": return NT_MANIP_BEARISH
        return NT_CONSOLIDATION
    if p == "EXPANSION":
        return NT_EXPANSION_BULLISH if ctx.htf_governing_bias == "BULLISH" else NT_EXPANSION_BEARISH
    if p == "RE_ACCUMULATION":
        return NT_RE_ACCUMULATION
    if p == "RE_DISTRIBUTION":
        return NT_RE_DISTRIBUTION
    return NT_CONSOLIDATION


def _recommended_bias(nt: str) -> str:
    return {
        NT_ACCUMULATION:      "WAIT",   # Wait for Spring
        NT_EXPANSION_BULLISH: "LONG",
        NT_EXPANSION_BEARISH: "SHORT",
        NT_DISTRIBUTION:      "WAIT",   # Wait for UTAD
        NT_MANIP_BULLISH:     "LONG",
        NT_MANIP_BEARISH:     "SHORT",
        NT_RE_ACCUMULATION:   "LONG",
        NT_RE_DISTRIBUTION:   "SHORT",
        NT_CONSOLIDATION:     "NEUTRAL",
        NT_UNKNOWN:           "NEUTRAL",
    }.get(nt, "NEUTRAL")


class MarketNarrativeEngine:
    """
    Tier 2.5: Synthesizes Phase + Context → human-readable narrative.
    Persists to sol_market_narrative.
    """

    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory

    async def process_latest(
        self,
        timestamp: datetime,
        timeframe: str = "15m",
        phase_ctx: Optional[PhaseContext]     = None,
        context_snapshot: Optional[ContextSnapshot] = None,
        **kwargs,
    ) -> NarrativeContext:
        ts_ms = int(timestamp.timestamp() * 1000)
        phase   = phase_ctx      or NULL_PHASE_CONTEXT
        context = context_snapshot or NULL_CONTEXT_SNAPSHOT

        # Fetch nearest liquidity level from DB
        liq_level = await self._nearest_liquidity(ts_ms, timeframe, phase)

        # Determine narrative type
        nt = _determine_narrative_type(phase, context)

        # Build the three answers
        what, why, nxt, action = self._build_answers(nt, phase, context, liq_level)

        # Confidence = phase_confidence * 0.6 + context_score * 0.4
        confidence = phase.phase_confidence * 0.6 + context.context_score * 0.4
        strength   = "STRONG" if confidence >= 70 else ("MODERATE" if confidence >= 45 else "WEAK")

        rec_bias   = _recommended_bias(nt)
        full       = f"{what} {why} {nxt}"

        # Structure component from trend state
        struct_comp = await self._structure_component(ts_ms, timeframe)

        # ── BEYORA EVOLUTION: Canonical 4-State Narrative State ──────────────
        # Map the legacy NT_ type to one of the 4 canonical NS_ states
        narrative_state      = NT_TO_NS_MAP.get(nt, NS_UNKNOWN)
        # State confidence is slightly lower than raw confidence (4-state is coarser)
        state_confidence     = round(min(100.0, confidence * 0.95), 2)

        narrative = NarrativeContext(
            narrative_type             = nt,
            narrative_state            = narrative_state,
            narrative_state_confidence = state_confidence,
            what_is_happening          = what,
            why_is_it_happening        = why,
            what_is_likely_next        = nxt,
            narrative_confidence       = round(confidence, 2),
            narrative_strength         = strength,
            recommended_bias           = rec_bias,
            recommended_action         = action,
            phase_component            = phase.phase,
            context_component          = context.context_alignment,
            structure_component        = struct_comp,
            liquidity_component        = f"{liq_level:.2f}" if liq_level else "NONE",
            full_narrative             = full,
        )

        await self._persist(ts_ms, timeframe, narrative)
        logger.info(
            f"[Narrative] {nt} → state={narrative_state} conf={confidence:.1f}% bias={rec_bias} | {what[:60]}..."
        )
        return narrative

    def _build_answers(
        self,
        nt: str,
        phase: PhaseContext,
        ctx: ContextSnapshot,
        liq_level: float,
    ) -> tuple[str, str, str, str]:
        if nt == NT_ACCUMULATION:       return _accum_narrative(phase, ctx)
        if nt == NT_EXPANSION_BULLISH:  return _expansion_bull_narrative(phase, ctx, liq_level)
        if nt == NT_EXPANSION_BEARISH:  return _expansion_bear_narrative(phase, ctx, liq_level)
        if nt == NT_DISTRIBUTION:       return _distribution_narrative(phase, ctx)
        if nt == NT_MANIP_BULLISH:      return _manip_bull_narrative(phase)
        if nt == NT_MANIP_BEARISH:      return _manip_bear_narrative(phase)
        if nt in (NT_RE_ACCUMULATION,): return _expansion_bull_narrative(phase, ctx, liq_level)
        if nt in (NT_RE_DISTRIBUTION,): return _expansion_bear_narrative(phase, ctx, liq_level)
        return _consolidation_narrative(ctx)

    async def _nearest_liquidity(self, ts_ms: int, timeframe: str, phase: PhaseContext) -> float:
        """Fetch the nearest active liquidity pool level."""
        async with self.session_factory() as session:
            stmt = (
                select(SolLiquidityPool)
                .where(
                    SolLiquidityPool.timeframe == timeframe,
                    SolLiquidityPool.is_swept == False,
                )
                .order_by(SolLiquidityPool.timestamp.desc())
                .limit(5)
            )
            rows = list((await session.execute(stmt)).scalars().all())
            if rows:
                return rows[0].level
        return 0.0

    async def _structure_component(self, ts_ms: int, timeframe: str) -> str:
        """Fetch current trend state label."""
        async with self.session_factory() as session:
            stmt = (
                select(SolTrendState)
                .where(SolTrendState.timeframe == timeframe,
                       SolTrendState.timestamp <= ts_ms)
                .order_by(SolTrendState.timestamp.desc())
                .limit(1)
            )
            row = (await session.execute(stmt)).scalars().first()
            if row:
                return row.trend_state
        return "UNKNOWN"

    @async_retry(retries=3, delay=1.0)
    async def _persist(self, ts_ms: int, timeframe: str, n: NarrativeContext) -> None:
        async with self.session_factory() as session:
            rec = SolMarketNarrative(
                timestamp=ts_ms,
                timeframe=timeframe,
                **n.to_db_dict(),
            )
            await session.merge(rec)
            await session.commit()
