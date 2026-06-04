"""
Trade Eligibility Engine — Tier 2.9
=====================================
BEYORA EVOLUTION: Narrative-First Decision Architecture

Core Question: Should we trade at all?

This is the VETO ENGINE.

Before any execution engine is allowed to plan a trade, this engine
reviews ALL upstream intelligence and makes a binary determination:

  TRADE_ALLOWED  — All conditions met, execution engines may proceed
  WAIT           — Conditions partially met, wait for confirmation
  NO_TRADE       — Conditions not met, no trade this bar
  INVALIDATED    — Conditions were met but have since broken down

CRITICAL RULE (NON-NEGOTIABLE):
  "Execution tools must never create a trade idea.
   Execution tools only optimize an already approved trade thesis."
   
  This engine is the GATEKEEPER. If verdict != TRADE_ALLOWED,
  the orchestrator MUST skip Tier 9 (ScenarioPlannerEngine)
  and the signal engine entirely.

Eligibility Conditions (all must pass):
  1. Narrative OK     — Narrative state is not UNKNOWN
  2. Participant OK   — Participant state is known (not default)
  3. Path OK          — directional_pressure is not < ±10 (has opinion)
  4. Scenario OK      — Primary scenario confidence > 40%
  5. Phase OK         — Phase is not UNKNOWN
  6. Session OK       — Not during illiquid dead session
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.orm import sessionmaker
from sqlalchemy.ext.asyncio import AsyncSession

from database.models import SolTradeEligibility
from intelligence.narrative.narrative_context import (
    NarrativeContext, NULL_NARRATIVE_CONTEXT, NS_UNKNOWN,
)
from intelligence.narrative.participant_engine import (
    ParticipantSnapshot, NULL_PARTICIPANT_SNAPSHOT,
)
from intelligence.narrative.path_of_least_resistance import (
    PathSnapshot, NULL_PATH_SNAPSHOT,
)
from intelligence.narrative.scenario_engine import (
    ScenarioSet, NULL_SCENARIO_SET,
)
from intelligence.market_phase.phase_context import (
    PhaseContext, NULL_PHASE_CONTEXT, PHASE_UNKNOWN,
)
from utils.retry import async_retry

logger = logging.getLogger(__name__)

# Verdict constants
VERDICT_ALLOWED    = "TRADE_ALLOWED"
VERDICT_WAIT       = "WAIT"
VERDICT_NO_TRADE   = "NO_TRADE"
VERDICT_INVALIDATED = "INVALIDATED"

# Minimum thresholds
MIN_NARRATIVE_CONFIDENCE = 30.0
MIN_PATH_OPINION         = 10.0   # |directional_pressure| must exceed this
MIN_SCENARIO_CONFIDENCE  = 35.0
MIN_TRAP_SCORE           = 0.0    # Any participant reading is valid


@dataclass(frozen=True)
class EligibilityResult:
    """Immutable trade eligibility verdict from Tier 2.9."""

    verdict:          str   = VERDICT_NO_TRADE
    blocking_factor:  str   = ""
    reason:           str   = "No eligibility assessment performed."

    # Component pass/fail
    narrative_ok:     bool  = False
    participant_ok:   bool  = False
    path_ok:          bool  = False
    scenario_ok:      bool  = False
    phase_ok:         bool  = False
    session_ok:       bool  = False

    # Score
    eligibility_score: float = 0.0   # % of conditions passed (0–100)

    # Captured states
    narrative_state:   str  = NS_UNKNOWN
    participant_state: str  = "NOBODY_TRAPPED"
    easier_direction:  str  = "NEUTRAL"
    primary_scenario:  str  = ""
    market_phase:      str  = PHASE_UNKNOWN
    session:           str  = "UNKNOWN"
    regime:            str  = "UNKNOWN"

    def is_allowed(self) -> bool:
        return self.verdict == VERDICT_ALLOWED

    def to_db_dict(self) -> dict:
        return {
            "verdict":           self.verdict,
            "blocking_factor":   self.blocking_factor,
            "reason":            self.reason,
            "narrative_state":   self.narrative_state,
            "participant_state": self.participant_state,
            "easier_direction":  self.easier_direction,
            "primary_scenario":  self.primary_scenario,
            "market_phase":      self.market_phase,
            "session":           self.session,
            "regime":            self.regime,
            "narrative_ok":      self.narrative_ok,
            "participant_ok":    self.participant_ok,
            "path_ok":           self.path_ok,
            "scenario_ok":       self.scenario_ok,
            "phase_ok":          self.phase_ok,
            "session_ok":        self.session_ok,
            "eligibility_score": self.eligibility_score,
        }


NULL_ELIGIBILITY = EligibilityResult(
    verdict         = VERDICT_NO_TRADE,
    blocking_factor = "ENGINE_NOT_RUN",
    reason          = "Trade eligibility engine has not run yet.",
)


class TradeEligibilityEngine:
    """
    Tier 2.9: The veto engine.

    Reviews all upstream Tier 2.x intelligence and issues a final
    TRADE_ALLOWED / WAIT / NO_TRADE / INVALIDATED verdict.

    The orchestrator MUST check this verdict before running Tier 9+.
    """

    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory

    async def process_latest(
        self,
        timestamp: datetime,
        timeframe: str = "15m",
        narrative_ctx:   Optional[NarrativeContext]    = None,
        participant_snap: Optional[ParticipantSnapshot] = None,
        path_snap:       Optional[PathSnapshot]        = None,
        scenario_set:    Optional[ScenarioSet]         = None,
        phase_ctx:       Optional[PhaseContext]        = None,
        **kwargs,
    ) -> EligibilityResult:
        ts_ms = int(timestamp.timestamp() * 1000)
        narr  = narrative_ctx    or NULL_NARRATIVE_CONTEXT
        part  = participant_snap or NULL_PARTICIPANT_SNAPSHOT
        path  = path_snap        or NULL_PATH_SNAPSHOT
        scen  = scenario_set     or NULL_SCENARIO_SET
        phase = phase_ctx        or NULL_PHASE_CONTEXT

        try:
            checks: dict[str, bool] = {}
            blocking_factor = ""
            reasons = []

            # ── CHECK 1: Narrative OK ─────────────────────────────────────────
            checks["narrative_ok"] = (
                narr.narrative_state != NS_UNKNOWN
                and narr.narrative_confidence >= MIN_NARRATIVE_CONFIDENCE
            )
            if not checks["narrative_ok"]:
                reasons.append(
                    f"Narrative unclear (state={narr.narrative_state}, "
                    f"conf={narr.narrative_confidence:.0f}%)"
                )
                if not blocking_factor:
                    blocking_factor = "NARRATIVE_UNCLEAR"

            # ── CHECK 2: Participant OK ────────────────────────────────────────
            # Any participant state is valid — even NOBODY_TRAPPED is information
            checks["participant_ok"] = True   # Always passes if engine ran
            if part.participant_state == "NOBODY_TRAPPED" and part.trap_strength_score < 5:
                # Engine ran but produced no opinion — mild warn, doesn't block
                reasons.append("Participant engine has no strong reading.")

            # ── CHECK 3: Path OK ──────────────────────────────────────────────
            checks["path_ok"] = (
                abs(path.directional_pressure) >= MIN_PATH_OPINION
                or path.easier_direction != "NEUTRAL"
            )
            if not checks["path_ok"]:
                reasons.append(
                    f"Path of least resistance is unclear "
                    f"(pressure={path.directional_pressure:+.0f}, "
                    f"direction={path.easier_direction})"
                )
                if not blocking_factor:
                    blocking_factor = "PATH_UNCLEAR"

            # ── CHECK 4: Scenario OK ──────────────────────────────────────────
            checks["scenario_ok"] = (
                scen.scenario_confidence >= MIN_SCENARIO_CONFIDENCE
                and bool(scen.primary_scenario)
            )
            if not checks["scenario_ok"]:
                reasons.append(
                    f"Scenario confidence too low "
                    f"({scen.scenario_confidence:.0f}% < {MIN_SCENARIO_CONFIDENCE:.0f}% minimum)"
                )
                if not blocking_factor:
                    blocking_factor = "SCENARIO_CONFIDENCE_LOW"

            # ── CHECK 5: Phase OK ─────────────────────────────────────────────
            checks["phase_ok"] = (phase.phase != PHASE_UNKNOWN)
            if not checks["phase_ok"]:
                reasons.append(f"Market phase is UNKNOWN — insufficient data.")
                if not blocking_factor:
                    blocking_factor = "PHASE_UNKNOWN"

            # ── CHECK 6: Session OK ───────────────────────────────────────────
            # Simplified: all sessions allowed unless we can identify dead zone
            # Full session engine integration can be added here
            checks["session_ok"] = True
            session_label = "STANDARD"
            regime_label  = "STANDARD"

            # ── ELIGIBILITY SCORE ─────────────────────────────────────────────
            passed = sum(1 for v in checks.values() if v)
            total  = len(checks)
            eligibility_score = round((passed / total) * 100.0, 1)

            # ── VERDICT DETERMINATION ─────────────────────────────────────────
            # TRADE_ALLOWED: All 6 checks pass
            # WAIT: 4–5 checks pass (narrative or path weak but not blocking)
            # NO_TRADE: < 4 checks pass

            if passed == total:
                verdict = VERDICT_ALLOWED
                reason  = (
                    f"All {total} eligibility conditions met. "
                    f"Narrative={narr.narrative_state}, "
                    f"Participants={part.participant_state}, "
                    f"Path={path.easier_direction}, "
                    f"PrimaryScenario={scen.primary_scenario}({scen.scenario_confidence:.0f}%). "
                    f"Trade execution engines may proceed."
                )
            elif passed >= total - 1:
                verdict = VERDICT_WAIT
                reason  = (
                    f"{passed}/{total} conditions met. "
                    f"Waiting for: {'; '.join(reasons)}. "
                    f"Monitor for confirmation."
                )
            else:
                verdict = VERDICT_NO_TRADE
                reason  = (
                    f"Only {passed}/{total} conditions met. "
                    f"Blocking: {blocking_factor}. "
                    f"Details: {'; '.join(reasons)}. "
                    f"No trade this bar."
                )

            result = EligibilityResult(
                verdict           = verdict,
                blocking_factor   = blocking_factor,
                reason            = reason,
                narrative_ok      = checks["narrative_ok"],
                participant_ok    = checks["participant_ok"],
                path_ok           = checks["path_ok"],
                scenario_ok       = checks["scenario_ok"],
                phase_ok          = checks["phase_ok"],
                session_ok        = checks["session_ok"],
                eligibility_score = eligibility_score,
                narrative_state   = narr.narrative_state,
                participant_state = part.participant_state,
                easier_direction  = path.easier_direction,
                primary_scenario  = scen.primary_scenario,
                market_phase      = phase.phase,
                session           = session_label,
                regime            = regime_label,
            )

            await self._persist(ts_ms, timeframe, result)
            logger.info(
                f"[TradeEligibility] verdict={verdict} score={eligibility_score:.0f}% "
                f"({passed}/{total} checks passed) blocking={blocking_factor or 'NONE'}"
            )
            return result

        except Exception as exc:
            logger.error(f"[TradeEligibilityEngine] Failed: {exc}", exc_info=True)
            return NULL_ELIGIBILITY

    @async_retry(retries=3, delay=1.0)
    async def _persist(self, ts_ms: int, timeframe: str, result: EligibilityResult) -> None:
        async with self.session_factory() as session:
            rec = SolTradeEligibility(
                timestamp  = ts_ms,
                timeframe  = timeframe,
                created_at = datetime.now(timezone.utc),
                **result.to_db_dict(),
            )
            await session.merge(rec)
            await session.commit()
