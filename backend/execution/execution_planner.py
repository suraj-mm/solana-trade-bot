"""
Execution Planner — Phase 4.5
================================
Determines if a trade is currently ACTIONABLE.
State machine:  WAITING_FOR_RETEST → WAITING_FOR_CONFIRMATION → READY_TO_EXECUTE → INVALIDATED

Integrates: RetestEngine + SmartEntryEngine + RiskQualityFilter + MarketContextEngine
"""
from __future__ import annotations
import logging
from dataclasses import dataclass
from typing import List, Optional

from backend.execution.retest_engine  import RetestEngine,    RETEST_READY, RETEST_INVALIDATED
from backend.execution.smart_entry    import SmartEntryEngine
from backend.execution.risk_quality   import RiskQualityFilter
from backend.execution.market_context import MarketContextEngine

logger = logging.getLogger(__name__)

# ---- State constants -------------------------------------------------------
STATE_WAITING_RETEST   = "WAITING_FOR_RETEST"
STATE_WAITING_CONFIRM  = "WAITING_FOR_CONFIRMATION"
STATE_READY            = "READY_TO_EXECUTE"
STATE_INVALIDATED      = "INVALIDATED"


@dataclass
class ExecutionReadiness:
    state: str
    reasons: List[str]
    entry_zone_low:  float
    entry_zone_high: float
    retest_quality:  float
    smart_score:     float
    risk_verdict:    str
    context_alignment: str
    should_alert: bool


class ExecutionPlanner:
    """
    Orchestrates all execution sub-engines into a single readiness decision.
    Called on every price tick or scheduled evaluation cycle.
    """

    # Minimum smart money score to move from WAITING_FOR_CONFIRMATION → READY
    MIN_SMART_SCORE = 55.0

    def __init__(
        self,
        signal_id: str,
        direction: str,
        live_price: float,
        zone_low: float,
        zone_high: float,
        entry: float,
        stop_loss: float,
        tp2: float,
        market_state: dict,
    ):
        self.signal_id  = signal_id
        self.direction  = direction.upper()
        self.live_price = live_price
        self.zone_low   = zone_low
        self.zone_high  = zone_high
        self.entry      = entry
        self.stop_loss  = stop_loss
        self.tp2        = tp2
        self.state      = market_state

    def evaluate(self) -> ExecutionReadiness:
        reasons: List[str] = []

        # 1. Multi-timeframe context check
        ctx = MarketContextEngine(self.state).evaluate()
        if ctx.alignment not in ("ALIGNED_BULLISH", "ALIGNED_BEARISH"):
            reasons.append(f"HTF context: {ctx.alignment} — higher timeframes not fully aligned")

        # 2. Retest engine
        retest = RetestEngine(
            live_price=self.live_price,
            zone_low=self.zone_low,
            zone_high=self.zone_high,
            market_state=self.state,
            direction=self.direction,
        ).evaluate()

        if retest.status == RETEST_INVALIDATED:
            return ExecutionReadiness(
                state=STATE_INVALIDATED,
                reasons=[retest.reason],
                entry_zone_low=self.zone_low,
                entry_zone_high=self.zone_high,
                retest_quality=0.0,
                smart_score=0.0,
                risk_verdict="REJECT",
                context_alignment=ctx.alignment,
                should_alert=False,
            )

        # 3. Smart Money entry quality
        smart = SmartEntryEngine(self.direction, self.state).evaluate()

        # 4. Risk quality filter
        risk = RiskQualityFilter(
            direction=self.direction,
            live_price=self.live_price,
            entry=self.entry,
            stop_loss=self.stop_loss,
            tp2=self.tp2,
            market_state=self.state,
        ).evaluate()

        if risk.verdict == "REJECT":
            reasons.extend(risk.reasons)
            return ExecutionReadiness(
                state=STATE_INVALIDATED,
                reasons=reasons,
                entry_zone_low=self.zone_low,
                entry_zone_high=self.zone_high,
                retest_quality=retest.retest_quality,
                smart_score=smart.institutional_score,
                risk_verdict="REJECT",
                context_alignment=ctx.alignment,
                should_alert=False,
            )

        # 5. Determine final state
        if retest.status != RETEST_READY:
            state = STATE_WAITING_RETEST
            reasons.append(retest.reason)
        elif smart.institutional_score < self.MIN_SMART_SCORE:
            state = STATE_WAITING_CONFIRM
            reasons.append(f"Smart money score {smart.institutional_score:.0f} below threshold ({self.MIN_SMART_SCORE})")
            reasons.extend(smart.reject_reasons)
        else:
            state = STATE_READY
            reasons.append("✓ Retest confirmed")
            reasons.append(f"✓ Smart money score: {smart.institutional_score:.0f}/100 ({smart.classification})")
            reasons.append(f"✓ Risk quality: {risk.verdict} (RR {risk.rr:.2f}x)")
            reasons.append(f"✓ HTF alignment: {ctx.alignment}")

        should_alert = (state == STATE_READY)

        return ExecutionReadiness(
            state=state,
            reasons=reasons,
            entry_zone_low=self.zone_low,
            entry_zone_high=self.zone_high,
            retest_quality=retest.retest_quality,
            smart_score=smart.institutional_score,
            risk_verdict=risk.verdict,
            context_alignment=ctx.alignment,
            should_alert=should_alert,
        )
