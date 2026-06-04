"""
Execution State Machine — Tier 13
=====================================
Tracks signal lifecycle from detection to close.

States:
  SCANNING        → Signal being evaluated by all tiers
  CANDIDATE       → Passed Phase + Context gates (score > 50)
  PLANNING        → Trade plans being generated
  WAITING_RETEST  → Plan locked, waiting for price to reach entry level
  ARMED           → At retest level, ready to fire
  LIVE            → Trade triggered, position open
  PARTIAL_CLOSE   → TP1 hit, running TP2/TP3
  CLOSED          → Trade fully closed (WIN/LOSS/BREAKEVEN)
  INVALIDATED     → Setup invalidated before entry

Transitions:
  SCANNING → CANDIDATE     : score > 50 AND phase_confidence > 40
  CANDIDATE → PLANNING     : confluence_score > 65
  PLANNING → WAITING_RETEST: plan created (retest_required=True)
  PLANNING → ARMED         : plan created (retest_required=False OR already at entry)
  WAITING_RETEST → ARMED   : price at retest level (within 0.1%)
  ARMED → LIVE             : entry triggered
  LIVE → PARTIAL_CLOSE     : TP1 hit
  LIVE/PARTIAL → CLOSED    : TP2/TP3 hit OR stop loss hit
  ANY → INVALIDATED        : price crosses invalidation level
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.ext.asyncio import AsyncSession

from database.models import SolExecutionState
from utils.retry import async_retry

logger = logging.getLogger(__name__)

# Valid states and transitions
VALID_TRANSITIONS = {
    "SCANNING":        {"CANDIDATE", "INVALIDATED"},
    "CANDIDATE":       {"PLANNING", "INVALIDATED"},
    "PLANNING":        {"WAITING_RETEST", "ARMED", "INVALIDATED"},
    "WAITING_RETEST":  {"ARMED", "INVALIDATED"},
    "ARMED":           {"LIVE", "INVALIDATED"},
    "LIVE":            {"PARTIAL_CLOSE", "CLOSED", "INVALIDATED"},
    "PARTIAL_CLOSE":   {"CLOSED"},
    "CLOSED":          set(),
    "INVALIDATED":     set(),
}


class ExecutionState:
    """Mutable execution state for one signal."""

    def __init__(self, signal_id: str, direction: str, timestamp: int, timeframe: str) -> None:
        self.signal_id    = signal_id
        self.direction    = direction
        self.timestamp    = timestamp
        self.timeframe    = timeframe
        self.state        = "SCANNING"
        self.last_state   = "SCANNING"
        self.transitions  = [{"state": "SCANNING", "timestamp": datetime.now(timezone.utc).isoformat()}]
        self.confluence_score:  float = 0.0
        self.ai_rank_score:     float = 0.0
        self.trade_plan_id:     Optional[int] = None
        self.plan_type_selected: Optional[str] = None
        self.outcome:           Optional[str] = None
        self.outcome_rr:        Optional[float] = None
        self.invalidation_reason: Optional[str] = None

    def can_transition_to(self, new_state: str) -> bool:
        return new_state in VALID_TRANSITIONS.get(self.state, set())

    def transition(self, new_state: str, reason: str = "") -> bool:
        if not self.can_transition_to(new_state):
            logger.warning(
                f"[FSM] INVALID transition {self.state}→{new_state} for signal={self.signal_id}"
            )
            return False
        self.last_state = self.state
        self.state      = new_state
        self.transitions.append({
            "state":     new_state,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "reason":    reason,
        })
        logger.info(f"[FSM] {self.signal_id}: {self.last_state}→{new_state} | {reason}")
        return True

    def is_terminal(self) -> bool:
        return self.state in ("CLOSED", "INVALIDATED")


class ExecutionStateMachine:
    """
    Tier 13: Manages execution FSM for all active signals.
    Persists state transitions to sol_execution_state.
    """

    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory
        self._active: dict[str, ExecutionState] = {}   # signal_id → ExecutionState

    async def get_or_create(
        self,
        signal_id: str,
        direction: str,
        timestamp: int,
        timeframe: str,
    ) -> ExecutionState:
        if signal_id not in self._active:
            # Try to load from DB
            existing = await self._load(signal_id)
            if existing:
                self._active[signal_id] = existing
            else:
                self._active[signal_id] = ExecutionState(signal_id, direction, timestamp, timeframe)
                await self._persist(self._active[signal_id])
        return self._active[signal_id]

    async def advance(
        self,
        signal_id: str,
        new_state: str,
        reason: str = "",
        **fields,
    ) -> Optional[ExecutionState]:
        """Advance a signal's execution state. Returns updated state or None on failure."""
        state = self._active.get(signal_id)
        if not state:
            logger.warning(f"[FSM] Signal {signal_id} not in active states")
            return None

        for k, v in fields.items():
            if hasattr(state, k):
                setattr(state, k, v)

        if state.transition(new_state, reason):
            await self._persist(state)
            if state.is_terminal():
                self._active.pop(signal_id, None)
            return state
        return None

    async def check_invalidation(
        self,
        signal_id: str,
        current_price: float,
        invalidation_price: float,
        direction: str,
    ) -> bool:
        """Returns True if the trade should be invalidated based on price."""
        state = self._active.get(signal_id)
        if not state or state.is_terminal():
            return False

        invalidated = (
            (direction == "LONG"  and current_price < invalidation_price) or
            (direction == "SHORT" and current_price > invalidation_price)
        )
        if invalidated:
            await self.advance(
                signal_id, "INVALIDATED",
                reason=f"Price {current_price:.4f} crossed invalidation {invalidation_price:.4f}",
                invalidation_reason=f"Price {current_price:.4f} breached {invalidation_price:.4f}",
            )
        return invalidated

    async def _load(self, signal_id: str) -> Optional[ExecutionState]:
        try:
            async with self.session_factory() as session:
                row = (await session.execute(
                    select(SolExecutionState)
                    .where(SolExecutionState.signal_id == signal_id)
                )).scalars().first()
                if not row:
                    return None
                es = ExecutionState(row.signal_id, row.direction or "LONG", row.timestamp, row.timeframe)
                es.state = row.state
                try:
                    es.transitions = json.loads(row.state_transitions) if row.state_transitions else []
                except Exception:
                    es.transitions = []
                return es
        except Exception as exc:
            logger.warning(f"[FSM] Load failed for {signal_id}: {exc}")
            return None

    @async_retry(retries=3, delay=1.0)
    async def _persist(self, es: ExecutionState) -> None:
        async with self.session_factory() as session:
            now = datetime.now(timezone.utc)
            row = SolExecutionState(
                signal_id          = es.signal_id,
                timestamp          = es.timestamp,
                timeframe          = es.timeframe,
                state              = es.state,
                direction          = es.direction,
                confluence_score   = es.confluence_score,
                ai_rank_score      = es.ai_rank_score,
                trade_plan_id      = es.trade_plan_id,
                plan_type_selected = es.plan_type_selected,
                outcome            = es.outcome,
                outcome_rr         = es.outcome_rr,
                invalidation_reason = es.invalidation_reason,
                state_transitions  = json.dumps(es.transitions),
                last_state         = es.last_state,
                updated_at         = now,
            )
            await session.merge(row)
            await session.commit()
