"""
Scenario Planner Engine — Tier 9 (CORE)
=========================================
Generates 3 FROZEN trade plans per direction:
  AGGRESSIVE   — Limit at OB/FVG edge, tight stop
  BALANCED     — Limit at OB/FVG midpoint, structural stop
  CONSERVATIVE — Market on confirmation, wide stop

CRITICAL ENFORCEMENT: Plans are locked (is_locked=True) upon creation.
Once locked, entry/stop/target values CANNOT be modified.
The plan_locked_at timestamp is set immediately.

This is the institutional discipline engine.
No more moving entries. No more chasing stops. No more adjusting targets.
Set it. Lock it. Execute it. Period.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.orm import sessionmaker
from sqlalchemy.ext.asyncio import AsyncSession

from intelligence.market_phase.phase_context import PhaseContext, NULL_PHASE_CONTEXT
from intelligence.context.context_snapshot import ContextSnapshot, NULL_CONTEXT_SNAPSHOT
from intelligence.narrative.narrative_context import NarrativeContext, NULL_NARRATIVE_CONTEXT
from intelligence.trade_planning.trade_plan import (
    TradePlan, TradePlanSet, NULL_TRADE_PLAN_SET,
    PLAN_AGGRESSIVE, PLAN_BALANCED, PLAN_CONSERVATIVE,
)
from intelligence.trade_planning.retest_engine import RetestEngine
from intelligence.trade_planning.entry_optimizer import EntryOptimizer
from intelligence.trade_planning.dynamic_stop import DynamicStopEngine
from intelligence.trade_planning.dynamic_targets import DynamicTargetsEngine
from utils.retry import async_retry

logger = logging.getLogger(__name__)


def _grade(confidence: float) -> str:
    if confidence >= 85: return "S"
    if confidence >= 75: return "A"
    if confidence >= 60: return "B"
    if confidence >= 45: return "C"
    return "D"


class ScenarioPlannerEngine:
    """
    Tier 9 core: assembles 3 frozen trade plans per signal direction.
    """

    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory
        self.retest   = RetestEngine(session_factory)
        self.entries  = EntryOptimizer(session_factory)
        self.stops    = DynamicStopEngine(session_factory)
        self.targets  = DynamicTargetsEngine(session_factory)

    async def process_latest(
        self,
        timestamp: datetime,
        timeframe: str = "15m",
        direction: str = "LONG",
        signal_id: Optional[str] = None,
        phase_ctx:        Optional[PhaseContext]     = None,
        context_snapshot: Optional[ContextSnapshot]  = None,
        narrative_ctx:    Optional[NarrativeContext]  = None,
        **kwargs,
    ) -> TradePlanSet:
        ts_ms = int(timestamp.timestamp() * 1000)
        phase   = phase_ctx      or NULL_PHASE_CONTEXT
        context = context_snapshot or NULL_CONTEXT_SNAPSHOT
        narr    = narrative_ctx   or NULL_NARRATIVE_CONTEXT

        try:
            # ── Step 1: Retest quality ─────────────────────────────────────
            retest_ctx = await self.retest.compute(ts_ms, timeframe, direction)

            # ── Step 2: Entry prices ───────────────────────────────────────
            entry_specs = await self.entries.compute_entries(ts_ms, timeframe, direction)

            # ── Step 3: Manipulation level for stop floor ──────────────────
            manip_level = phase.range_low if direction == "LONG" else phase.range_high

            plans: dict[str, TradePlan] = {}

            for plan_type in [PLAN_AGGRESSIVE, PLAN_BALANCED, PLAN_CONSERVATIVE]:
                entry_spec = entry_specs[plan_type]
                entry = entry_spec.price

                # Step 4: Stops
                stop_data = await self.stops.compute_stops(
                    ts_ms, timeframe, direction, entry, manip_level
                )
                stop_info = stop_data[plan_type]
                stop      = stop_info["stop"]
                stop_basis = stop_info["basis"]

                # Step 5: Targets
                tgt_data = await self.targets.compute_targets(
                    ts_ms, timeframe, direction, entry, stop
                )
                tp1 = tgt_data["tp1"]
                tp2 = tgt_data["tp2"]
                tp3 = tgt_data["tp3"]

                # Skip invalid plans
                if direction == "LONG" and stop >= entry:
                    continue
                if direction == "SHORT" and stop <= entry:
                    continue

                # Plan confidence
                conf  = entry_spec.confidence
                conf *= phase.score_multiplier(direction)
                conf *= context.context_multiplier(direction)
                conf *= narr.narrative_multiplier(direction)
                conf  = min(100.0, max(0.0, conf))

                # Invalidation level
                invalidation = stop * 0.995 if direction == "LONG" else stop * 1.005

                plan = TradePlan(
                    plan_type          = plan_type,
                    direction          = direction,
                    entry_price        = entry,
                    entry_type         = entry_spec.entry_type,
                    stop_loss          = stop,
                    stop_basis         = stop_basis,
                    tp1                = tp1["price"] if tp1 else round(entry * 1.02, 4),
                    tp1_basis          = tp1["basis"] if tp1 else "ATR_ESTIMATE",
                    tp2                = tp2["price"] if tp2 else None,
                    tp2_basis          = tp2["basis"] if tp2 else None,
                    tp3                = tp3["price"] if tp3 else None,
                    tp3_basis          = tp3["basis"] if tp3 else None,
                    risk_reward_tp1    = tp1["rr"]    if tp1 else 1.5,
                    risk_reward_tp2    = tp2["rr"]    if tp2 else 0.0,
                    risk_reward_tp3    = tp3["rr"]    if tp3 else 0.0,
                    risk_amount_pct    = 1.0,
                    retest_required    = retest_ctx.retest_detected,
                    retest_level       = retest_ctx.retest_level if retest_ctx.retest_detected else None,
                    retest_quality     = retest_ctx.retest_quality if retest_ctx.retest_detected else None,
                    plan_confidence    = round(conf, 2),
                    plan_grade         = _grade(conf),
                    invalidation_price = round(invalidation, 4),
                    invalidation_reason= f"Stop breached ({stop_basis})",
                )
                plans[plan_type] = plan

                # Persist plan (locked immediately)
                await self._persist(ts_ms, timeframe, signal_id, plan)

            # ── Step 6: Determine best plan ────────────────────────────────
            best = max(plans.items(), key=lambda x: x[1].plan_confidence) if plans else None
            best_name = best[0] if best else None

            plan_set = TradePlanSet(
                direction    = direction,
                aggressive   = plans.get(PLAN_AGGRESSIVE),
                balanced     = plans.get(PLAN_BALANCED),
                conservative = plans.get(PLAN_CONSERVATIVE),
                best_plan    = best_name,
                timestamp    = ts_ms,
            )

            logger.info(
                f"[ScenarioPlanner] {direction} plans created. Best={best_name} "
                f"Aggressive={plans.get(PLAN_AGGRESSIVE, None) and plans[PLAN_AGGRESSIVE].plan_grade} "
                f"Balanced={plans.get(PLAN_BALANCED, None) and plans[PLAN_BALANCED].plan_grade}"
            )
            return plan_set

        except Exception as exc:
            logger.error(f"[ScenarioPlanner] Failed: {exc}", exc_info=True)
            return NULL_TRADE_PLAN_SET

    @async_retry(retries=3, delay=1.0)
    async def _persist(
        self,
        ts_ms: int,
        timeframe: str,
        signal_id: Optional[str],
        plan: TradePlan,
    ) -> None:
        """Persist plan as LOCKED. No modification allowed after this point."""
        from database.models import SolTradePlan
        async with self.session_factory() as session:
            now = datetime.now(timezone.utc)
            rec = SolTradePlan(
                timestamp         = ts_ms,
                timeframe         = timeframe,
                signal_id         = signal_id,
                plan_type         = plan.plan_type,
                direction         = plan.direction,
                entry_price       = plan.entry_price,
                entry_type        = plan.entry_type,
                stop_loss         = plan.stop_loss,
                stop_basis        = plan.stop_basis,
                tp1               = plan.tp1,
                tp1_basis         = plan.tp1_basis,
                tp2               = plan.tp2,
                tp2_basis         = plan.tp2_basis,
                tp3               = plan.tp3,
                tp3_basis         = plan.tp3_basis,
                risk_reward_tp1   = plan.risk_reward_tp1,
                risk_reward_tp2   = plan.risk_reward_tp2,
                risk_reward_tp3   = plan.risk_reward_tp3,
                risk_amount_pct   = plan.risk_amount_pct,
                retest_required   = plan.retest_required,
                retest_level      = plan.retest_level,
                retest_quality    = plan.retest_quality,
                plan_confidence   = plan.plan_confidence,
                plan_grade        = plan.plan_grade,
                invalidation_price  = plan.invalidation_price,
                invalidation_reason = plan.invalidation_reason,
                # ── LOCK IMMEDIATELY ──────────────────────────────────────
                is_locked         = True,
                locked_at         = now,
                plan_status       = "PENDING",
                created_at        = now,
                updated_at        = now,
            )
            session.add(rec)
            await session.commit()
