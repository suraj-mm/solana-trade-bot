"""
Sweep Intelligence Engine — BEYORA Frontier Expansion v2.0
============================================================
MASTER AGGREGATOR for all sweep sub-engines.

This is Tier 4.5 in the orchestrator pipeline.
It runs AFTER sweeps.py (raw detection) and BEFORE SMC engines.

Pipeline:
  1. Read latest raw sweep from SolLiquiditySweep
  2. Fetch supporting data (rvol, OI change, funding, trend)
  3. Run Classification → Acceptance → Intent → Quality → Psychology → Counter-Thesis
  4. Assemble SweepIntelligenceSnapshot (frozen)
  5. Determine decision_impact
  6. Persist to sol_sweep_intelligence
  7. Return snapshot for Confluence (Tier 10) + AI Ranker (Tier 12)

CRITICAL RULES:
  - Sweeps are EVIDENCE, not SIGNALS.
  - No trade may be generated directly from a sweep.
  - Sweep intelligence is an advisory input to Confluence.

CONSUMES (all existing — nothing replaced):
  SolLiquiditySweep (sweeps.py output)
  SolLiquidity (liquidity.py pool state)
  SolFeatureStore (rvol)
  SolOI (open interest)
  SolFunding (funding rate)
  PhaseContext, ContextSnapshot, NarrativeContext, OrderflowSnapshot

PRODUCES:
  SweepIntelligenceSnapshot → Confluence, AI Ranker, API, Frontend
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from database.models import (
    SolLiquiditySweep, SolLiquidity, SolFeatureStore,
    SolOpenInterest, SolFunding, SolSweepIntelligence,
)
from intelligence.sweep_intelligence.sweep_snapshot import (
    SweepIntelligenceSnapshot, NULL_SWEEP_SNAPSHOT,
)
from intelligence.sweep_intelligence.sweep_classification import SweepClassifier
from intelligence.sweep_intelligence.sweep_acceptance import SweepAcceptanceEngine
from intelligence.sweep_intelligence.sweep_intent import SweepIntentClassifier
from intelligence.sweep_intelligence.sweep_quality import SweepQualityScorer
from intelligence.sweep_intelligence.sweep_psychology import SweepPsychologyEngine
from intelligence.sweep_intelligence.sweep_counter_thesis import SweepCounterThesisEngine
from intelligence.sweep_intelligence.sweep_memory import SweepMemoryEngine
from utils.retry import async_retry

logger = logging.getLogger(__name__)

# How far back (ms) to look for a recent sweep
SWEEP_LOOKBACK_MS = 15 * 60 * 1000 * 4   # 4 bars of 15m = 1 hour


class SweepIntelligenceEngine:
    """
    Master aggregator for sweep intelligence.
    Orchestrates 6 sub-engines to produce a full SweepIntelligenceSnapshot.
    """

    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory
        self.classifier    = SweepClassifier()
        self.acceptance    = SweepAcceptanceEngine()
        self.intent_clf    = SweepIntentClassifier()
        self.quality_scorer = SweepQualityScorer()
        self.psychology    = SweepPsychologyEngine()
        self.counter_thesis = SweepCounterThesisEngine()
        self.memory        = SweepMemoryEngine()

    async def process_latest(
        self,
        timestamp: datetime,
        timeframe: str = "15m",
        phase_ctx=None,
        context_snapshot=None,
        narrative_ctx=None,
        orderflow_snap=None,
        **kwargs,
    ) -> SweepIntelligenceSnapshot:
        """
        Main entry point. Called by orchestrator at Tier 4.5.
        Returns SweepIntelligenceSnapshot (frozen).
        """
        ts_ms = int(timestamp.timestamp() * 1000)

        async with self.session_factory() as session:
            # ── Step 1: Find most recent raw sweep ────────────────────────────
            sweep_row = await self._fetch_latest_sweep(session, ts_ms, timeframe)
            if not sweep_row:
                logger.debug("[SweepIntel] No recent sweep found — returning NULL")
                return NULL_SWEEP_SNAPSHOT

            sweep_type = sweep_row.sweep_type
            sweep_ts   = sweep_row.timestamp
            logger.info(
                f"[SweepIntel] Processing {sweep_type} at ts={sweep_ts}"
            )

            # ── Step 2: Fetch supporting data ─────────────────────────────────
            rvol          = await self._fetch_rvol(session, sweep_ts)
            oi_change_pct = await self._fetch_oi_change(session, sweep_ts)
            funding_rate  = await self._fetch_funding(session, sweep_ts)
            swept_level   = await self._fetch_swept_level(session, sweep_ts, timeframe)
            pre_trend     = self._determine_pre_trend(phase_ctx, context_snapshot)

            # ── Step 3a: Classification ───────────────────────────────────────
            sweep_class, class_score = self.classifier.classify(
                sweep_type=sweep_type,
                rvol=rvol,
                phase_ctx=phase_ctx,
                context_snap=context_snapshot,
                narrative_ctx=narrative_ctx,
                oi_trend="RISING" if oi_change_pct > 2 else ("FALLING" if oi_change_pct < -2 else "FLAT"),
                funding_rate=funding_rate,
            )

            # ── Step 3b: Acceptance ───────────────────────────────────────────
            acceptance_state, acceptance_score, bars_post = await self.acceptance.analyze(
                session=session,
                sweep_timestamp_ms=sweep_ts,
                sweep_type=sweep_type,
                swept_level=swept_level,
                timeframe=timeframe,
            )

            # ── Step 3c: Intent ───────────────────────────────────────────────
            sweep_intent, intent_confidence, intent_reasoning = self.intent_clf.classify(
                sweep_type=sweep_type,
                acceptance_state=acceptance_state,
                phase_ctx=phase_ctx,
                orderflow_snap=orderflow_snap,
                context_snap=context_snapshot,
                oi_change_pct=oi_change_pct,
                funding_rate=funding_rate,
            )

            # ── Step 3d: Quality ──────────────────────────────────────────────
            quality_score, quality_components = self.quality_scorer.score(
                sweep_type=sweep_type,
                rvol=rvol,
                phase_ctx=phase_ctx,
                orderflow_snap=orderflow_snap,
                context_snap=context_snapshot,
                oi_change_pct=oi_change_pct,
                funding_rate=funding_rate,
            )

            # ── Step 3e: Psychology ───────────────────────────────────────────
            trap_type, trap_severity, psych_pressure, trapped_side, fomo = \
                self.psychology.analyze(
                    sweep_type=sweep_type,
                    acceptance_state=acceptance_state,
                    acceptance_score=acceptance_score,
                    rvol=rvol,
                    orderflow_snap=orderflow_snap,
                    sweep_class=sweep_class,
                    pre_sweep_trend=pre_trend,
                )

            # ── Step 3f: Counter-Thesis ───────────────────────────────────────
            counter_thesis, failure_prob, conf_reduction, invalidation = \
                self.counter_thesis.critique(
                    sweep_type=sweep_type,
                    sweep_class=sweep_class,
                    sweep_intent=sweep_intent,
                    acceptance_state=acceptance_state,
                    sweep_quality_score=quality_score,
                    phase_ctx=phase_ctx,
                    context_snap=context_snapshot,
                    narrative_ctx=narrative_ctx,
                    orderflow_snap=orderflow_snap,
                )

            # ── Step 3g: Historical Memory ────────────────────────────────────
            win_rate, avg_rr, cont_prob, hist_matches = await self.memory.analyze(
                session=session,
                sweep_type=sweep_type,
                sweep_class=sweep_class,
                sweep_intent=sweep_intent,
                timeframe=timeframe,
            )

            # ── Step 4: Decision Impact ───────────────────────────────────────
            decision_impact = self._determine_decision(
                sweep_type, sweep_class, acceptance_state,
                quality_score, failure_prob, phase_ctx,
            )

            # ── Step 5: Confidence & Narrative ────────────────────────────────
            sweep_confidence = round(
                (quality_score * 0.4 + acceptance_score * 0.3 + intent_confidence * 0.3)
                * (1.0 - conf_reduction / 30.0),
                2,
            )
            sweep_confidence = max(0.0, min(100.0, sweep_confidence))

            narrative = self._build_narrative(
                sweep_type, sweep_class, sweep_intent,
                acceptance_state, trap_type, decision_impact,
            )

            # ── Step 6: Assemble frozen snapshot ──────────────────────────────
            snapshot = SweepIntelligenceSnapshot(
                timestamp=sweep_ts,
                timeframe=timeframe,
                sweep_type=sweep_type,
                sweep_class=sweep_class,
                sweep_intent=sweep_intent,
                intent_confidence=intent_confidence,
                acceptance_state=acceptance_state,
                acceptance_score=acceptance_score,
                bars_post_sweep=bars_post,
                sweep_quality_score=quality_score,
                phase_alignment=quality_components.get("phase_alignment", 0.0),
                volume_component=quality_components.get("volume_component", 0.0),
                oi_component=quality_components.get("oi_component", 0.0),
                cvd_component=quality_components.get("cvd_component", 0.0),
                orderflow_component=quality_components.get("orderflow_component", 0.0),
                session_component=quality_components.get("session_component", 0.0),
                funding_component=quality_components.get("funding_component", 0.0),
                context_component=quality_components.get("context_component", 0.0),
                trap_type=trap_type,
                trap_severity=trap_severity,
                psychological_pressure=psych_pressure,
                trapped_side_estimate=trapped_side,
                fomo_detected=fomo,
                counter_thesis=counter_thesis,
                failure_probability=failure_prob,
                confidence_reduction=conf_reduction,
                invalidation_conditions=invalidation,
                historical_win_rate=win_rate,
                historical_avg_rr=avg_rr,
                continuation_probability=cont_prob,
                historical_matches=hist_matches,
                decision_impact=decision_impact,
                sweep_confidence=sweep_confidence,
                narrative_summary=narrative,
            )

            # ── Step 7: Persist ───────────────────────────────────────────────
            await self._persist(session, snapshot)

            logger.info(
                f"[SweepIntel] COMPLETE: class={sweep_class} intent={sweep_intent} "
                f"quality={quality_score:.1f} accept={acceptance_state} "
                f"trap={trap_type}({trap_severity}) "
                f"counter_fail={failure_prob:.2f} → {decision_impact} "
                f"conf={sweep_confidence:.1f}"
            )
            return snapshot

    # ── Data Fetchers ─────────────────────────────────────────────────────────

    async def _fetch_latest_sweep(
        self, session: AsyncSession, ts_ms: int, timeframe: str
    ) -> Optional[SolLiquiditySweep]:
        """Find the most recent sweep within the lookback window."""
        stmt = (
            select(SolLiquiditySweep)
            .where(
                SolLiquiditySweep.timeframe == timeframe,
                SolLiquiditySweep.timestamp >= ts_ms - SWEEP_LOOKBACK_MS,
                SolLiquiditySweep.timestamp <= ts_ms,
            )
            .order_by(SolLiquiditySweep.timestamp.desc())
            .limit(1)
        )
        res = await session.execute(stmt)
        return res.scalars().first()

    async def _fetch_rvol(self, session: AsyncSession, ts_ms: int) -> float:
        """Fetch RVOL from feature store nearest to sweep timestamp."""
        stmt = (
            select(SolFeatureStore.rvol)
            .where(SolFeatureStore.timestamp <= ts_ms)
            .order_by(SolFeatureStore.timestamp.desc())
            .limit(1)
        )
        res = await session.execute(stmt)
        val = res.scalars().first()
        return float(val) if val else 1.0

    async def _fetch_oi_change(self, session: AsyncSession, ts_ms: int) -> float:
        """Estimate OI change % in last 2 bars around sweep."""
        stmt = (
            select(SolOpenInterest.open_interest)
            .where(SolOpenInterest.timestamp <= ts_ms)
            .order_by(SolOpenInterest.timestamp.desc())
            .limit(2)
        )
        res = await session.execute(stmt)
        rows = res.scalars().all()
        if len(rows) < 2 or not rows[1] or rows[1] == 0:
            return 0.0
        return ((rows[0] - rows[1]) / rows[1]) * 100

    async def _fetch_funding(self, session: AsyncSession, ts_ms: int) -> float:
        """Fetch latest funding rate."""
        stmt = (
            select(SolFunding.funding_rate)
            .where(SolFunding.timestamp <= ts_ms)
            .order_by(SolFunding.timestamp.desc())
            .limit(1)
        )
        res = await session.execute(stmt)
        val = res.scalars().first()
        return float(val) if val else 0.0

    async def _fetch_swept_level(
        self, session: AsyncSession, ts_ms: int, timeframe: str
    ) -> float:
        """Find the liquidity level that was swept."""
        stmt = (
            select(SolLiquidity.liquidity_level)
            .where(
                SolLiquidity.timeframe == timeframe,
                SolLiquidity.sweep_status == "SWEPT",
            )
            .order_by(SolLiquidity.timestamp.desc())
            .limit(1)
        )
        res = await session.execute(stmt)
        val = res.scalars().first()
        return float(val) if val else 0.0

    # ── Helpers ───────────────────────────────────────────────────────────────

    @staticmethod
    def _determine_pre_trend(phase_ctx, context_snap) -> str:
        """Determine the pre-sweep market trend for FOMO detection."""
        if context_snap:
            htf_bias = getattr(context_snap, "htf_governing_bias", "NEUTRAL") or "NEUTRAL"
            if htf_bias == "BULLISH":
                return "BULLISH"
            elif htf_bias == "BEARISH":
                return "BEARISH"
        return "NEUTRAL"

    @staticmethod
    def _determine_decision(
        sweep_type: str, sweep_class: str, acceptance: str,
        quality: float, failure_prob: float, phase_ctx,
    ) -> str:
        """
        Map sweep analysis into a decision impact.
        CRITICAL: This is advisory only — feeds into Confluence, never trades directly.
        """
        # Hard block
        if failure_prob > 0.85:
            return "NO_TRADE"

        # Insufficient quality
        if quality < 40 or sweep_class == "WEAK":
            return "NEUTRAL"

        # Strong setup: quality high, acceptance confirmed, failure low
        if quality >= 65 and acceptance == "ACCEPTED" and failure_prob < 0.50:
            if sweep_type == "BULLISH_SWEEP":
                return "STRONG_LONG"
            else:
                return "STRONG_SHORT"

        # Moderate setup: decent quality, partial acceptance
        if quality >= 50 and acceptance in ("ACCEPTED", "PARTIAL"):
            return "WAIT_RETEST"

        # Acceptance rejected but quality OK = possible reversal signal
        if acceptance == "REJECTED" and quality >= 55:
            # Rejected sweep = possible reversal (opposite direction)
            if sweep_type == "BULLISH_SWEEP":
                return "STRONG_SHORT"  # SSL swept and rejected = bearish
            else:
                return "STRONG_LONG"   # BSL swept and rejected = bullish

        # Invalidated if phase explicitly contradicts
        if phase_ctx:
            phase = getattr(phase_ctx, "phase", "UNKNOWN")
            if (sweep_type == "BULLISH_SWEEP" and phase == "DISTRIBUTION") or \
               (sweep_type == "BEARISH_SWEEP" and phase == "ACCUMULATION"):
                if failure_prob > 0.65:
                    return "INVALIDATED"

        return "NEUTRAL"

    @staticmethod
    def _build_narrative(
        sweep_type: str, sweep_class: str, sweep_intent: str,
        acceptance: str, trap_type: str, decision: str,
    ) -> str:
        """Build a one-sentence plain English narrative."""
        direction = "bullish" if sweep_type == "BULLISH_SWEEP" else "bearish"
        class_str = sweep_class.lower()
        intent_str = sweep_intent.replace("_", " ").lower()
        accept_str = acceptance.lower()
        trap_str = trap_type.replace("_", " ").lower() if trap_type != "NONE" else "no trapped participants"

        return (
            f"{class_str.capitalize()} {direction} sweep detected — "
            f"intent: {intent_str}, "
            f"level {accept_str}, "
            f"{trap_str}. "
            f"Decision: {decision.replace('_', ' ')}."
        )

    @async_retry(retries=3, delay=1.0)
    async def _persist(
        self, session: AsyncSession, snap: SweepIntelligenceSnapshot
    ) -> None:
        """Persist sweep intelligence to database."""
        rec = SolSweepIntelligence(
            timestamp=snap.timestamp,
            timeframe=snap.timeframe,
            sweep_type=snap.sweep_type,
            sweep_class=snap.sweep_class,
            sweep_intent=snap.sweep_intent,
            intent_confidence=snap.intent_confidence,
            acceptance_state=snap.acceptance_state,
            acceptance_score=snap.acceptance_score,
            sweep_quality_score=snap.sweep_quality_score,
            trap_type=snap.trap_type,
            trap_severity=snap.trap_severity,
            psychological_pressure=snap.psychological_pressure,
            counter_thesis=snap.counter_thesis,
            failure_probability=snap.failure_probability,
            confidence_reduction=snap.confidence_reduction,
            decision_impact=snap.decision_impact,
            sweep_confidence=snap.sweep_confidence,
            narrative_summary=snap.narrative_summary,
            created_at=datetime.now(timezone.utc),
        )
        await session.merge(rec)
        await session.commit()
