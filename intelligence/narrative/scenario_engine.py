"""
Scenario Engine — Tier 2.8
============================
BEYORA EVOLUTION: Narrative-First Decision Architecture

Core Question: What futures are realistically possible?

PROFESSIONAL PRINCIPLE: Never allow single-path thinking.

Every market situation has multiple possible outcomes.
The trader must know all 3 scenarios BEFORE entering a trade:
  A) Most probable outcome (the trade thesis)
  B) Alternate outcome (what invalidates the thesis)
  C) Tail risk scenario (the low-probability, high-consequence event)

This engine generates 3 named, probability-weighted scenarios from the
upstream narrative, participant, and path intelligence.

Output:
  ScenarioSet with:
    - scenario_a: Label, probability (%), description, direction
    - scenario_b: Label, probability (%), description, direction
    - scenario_c: Label, probability (%), description, direction
    - primary_scenario: Which scenario is most likely
    - scenario_confidence: How confident we are in scenario A
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.orm import sessionmaker
from sqlalchemy.ext.asyncio import AsyncSession

from database.models import SolScenarioSet
from intelligence.narrative.narrative_context import (
    NarrativeContext, NULL_NARRATIVE_CONTEXT,
    NS_TRENDING_UP, NS_TRENDING_DOWN, NS_ACCUMULATING, NS_DISTRIBUTING, NS_UNKNOWN,
)
from intelligence.narrative.participant_engine import (
    ParticipantSnapshot, NULL_PARTICIPANT_SNAPSHOT,
)
from intelligence.narrative.path_of_least_resistance import (
    PathSnapshot, NULL_PATH_SNAPSHOT,
)
from utils.retry import async_retry

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Scenario:
    """A single market scenario with label, probability, description, and direction."""
    label:       str   = ""
    probability: float = 33.0   # %
    description: str   = ""
    direction:   str   = "NEUTRAL"   # LONG | SHORT | NEUTRAL


@dataclass(frozen=True)
class ScenarioSet:
    """Three competing market scenarios — no single-path thinking."""

    scenario_a: Scenario = field(default_factory=Scenario)
    scenario_b: Scenario = field(default_factory=Scenario)
    scenario_c: Scenario = field(default_factory=Scenario)

    primary_scenario:     str   = ""
    scenario_confidence:  float = 0.0

    def to_api_list(self) -> list[dict]:
        """Returns scenarios ordered by probability for API consumption."""
        return [
            {"label": s.label, "probability": s.probability,
             "description": s.description, "direction": s.direction}
            for s in sorted(
                [self.scenario_a, self.scenario_b, self.scenario_c],
                key=lambda x: x.probability,
                reverse=True
            )
            if s.label  # skip empty scenarios
        ]

    def to_db_dict(self) -> dict:
        return {
            "scenario_a_label":       self.scenario_a.label,
            "scenario_a_probability": self.scenario_a.probability,
            "scenario_a_description": self.scenario_a.description,
            "scenario_a_direction":   self.scenario_a.direction,
            "scenario_b_label":       self.scenario_b.label,
            "scenario_b_probability": self.scenario_b.probability,
            "scenario_b_description": self.scenario_b.description,
            "scenario_b_direction":   self.scenario_b.direction,
            "scenario_c_label":       self.scenario_c.label,
            "scenario_c_probability": self.scenario_c.probability,
            "scenario_c_description": self.scenario_c.description,
            "scenario_c_direction":   self.scenario_c.direction,
            "primary_scenario":       self.primary_scenario,
            "scenario_confidence":    self.scenario_confidence,
        }


NULL_SCENARIO_SET = ScenarioSet()


# ── Scenario Templates ────────────────────────────────────────────────────────
# Each template is (label, description_template, direction)
# Probabilities are dynamically assigned based on upstream signals.

_SCENARIO_LIBRARY = {
    "BULLISH_CONTINUATION": (
        "Bullish Continuation",
        "Price holds above key structure, buyers absorb selling pressure, expansion continues higher.",
        "LONG",
    ),
    "BEARISH_CONTINUATION": (
        "Bearish Continuation",
        "Price holds below key structure, sellers remain in control, markdown accelerates lower.",
        "SHORT",
    ),
    "BULLISH_REVERSAL": (
        "Bullish Reversal",
        "Exhausted sellers, trapped shorts being squeezed, price reclaims key structure to the upside.",
        "LONG",
    ),
    "BEARISH_REVERSAL": (
        "Bearish Reversal",
        "Distribution complete, trapped longs liquidating, price breaks below key support.",
        "SHORT",
    ),
    "SHORT_SQUEEZE": (
        "Short Squeeze",
        "Overleveraged shorts forced to cover, funding extremes reverse, rapid spike upward.",
        "LONG",
    ),
    "LONG_LIQUIDATION": (
        "Long Liquidation",
        "Overleveraged longs margin-called, cascade of forced sells, sharp drop.",
        "SHORT",
    ),
    "RANGE_EXPANSION_UP": (
        "Range Expansion Upward",
        "Price breaks above range with volume, institutional accumulation complete, expansion phase begins.",
        "LONG",
    ),
    "RANGE_EXPANSION_DOWN": (
        "Range Expansion Downward",
        "Price breaks below range with volume, distribution complete, markdown phase begins.",
        "SHORT",
    ),
    "CONSOLIDATION": (
        "Continued Consolidation",
        "Neither side gains control, price coils tighter, ranging action continues.",
        "NEUTRAL",
    ),
    "FALSE_BREAKOUT": (
        "False Breakout / Liquidity Hunt",
        "Price briefly exceeds key level to grab stops, then reverses sharply in opposite direction.",
        "NEUTRAL",
    ),
}


class ScenarioEngine:
    """
    Tier 2.8: Generates 3 competing market scenarios.

    Uses narrative state, participant trap, and path of least resistance
    to select and weight the most contextually appropriate scenarios.

    Critical Rule: Probabilities of A + B + C = 100%.
    """

    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory

    async def process_latest(
        self,
        timestamp: datetime,
        timeframe: str = "15m",
        narrative_ctx: Optional[NarrativeContext] = None,
        participant_snap: Optional[ParticipantSnapshot] = None,
        path_snap: Optional[PathSnapshot] = None,
        **kwargs,
    ) -> ScenarioSet:
        narr = narrative_ctx    or NULL_NARRATIVE_CONTEXT
        part = participant_snap or NULL_PARTICIPANT_SNAPSHOT
        path = path_snap        or NULL_PATH_SNAPSHOT
        ts_ms = int(timestamp.timestamp() * 1000)

        try:
            a, b, c = self._select_scenarios(narr, part, path)

            # Ensure probabilities sum to 100
            total = a.probability + b.probability + c.probability
            if total > 0 and abs(total - 100.0) > 0.5:
                factor = 100.0 / total
                a = Scenario(a.label, round(a.probability * factor, 1), a.description, a.direction)
                b = Scenario(b.label, round(b.probability * factor, 1), b.description, b.direction)
                c = Scenario(c.label, round(100.0 - a.probability - b.probability, 1), c.description, c.direction)

            scenario_set = ScenarioSet(
                scenario_a           = a,
                scenario_b           = b,
                scenario_c           = c,
                primary_scenario     = a.label,
                scenario_confidence  = round(a.probability, 1),
            )

            await self._persist(ts_ms, timeframe, scenario_set)
            logger.info(
                f"[Scenario] A={a.label}({a.probability:.0f}%) "
                f"B={b.label}({b.probability:.0f}%) "
                f"C={c.label}({c.probability:.0f}%)"
            )
            return scenario_set

        except Exception as exc:
            logger.error(f"[ScenarioEngine] Failed: {exc}", exc_info=True)
            return NULL_SCENARIO_SET

    def _select_scenarios(
        self,
        narr: NarrativeContext,
        part: ParticipantSnapshot,
        path: PathSnapshot,
    ) -> tuple[Scenario, Scenario, Scenario]:
        """
        Select the 3 most contextually appropriate scenarios and assign probabilities.

        Logic tree based on narrative state × participant trap × path pressure.
        """
        ns = narr.narrative_state
        ps = part.participant_state
        pd = path.easier_direction
        ts = part.trap_strength_score  # 0–100

        # Helper to build Scenario from library key
        def _s(key: str, prob: float) -> Scenario:
            label, desc, direction = _SCENARIO_LIBRARY[key]
            return Scenario(label=label, probability=prob, description=desc, direction=direction)

        # ── TRENDING UP ───────────────────────────────────────────────────────
        if ns == NS_TRENDING_UP:
            if ps == "SHORTS_TRAPPED":
                # Classic short squeeze setup
                a = _s("SHORT_SQUEEZE",        60 + ts * 0.1)
                b = _s("BULLISH_CONTINUATION", 25)
                c = _s("FALSE_BREAKOUT",       15 - ts * 0.05)
            elif ps == "LONGS_TRAPPED":
                # Warning: trend weakening, longs over-extended
                a = _s("BEARISH_REVERSAL",     45 + ts * 0.15)
                b = _s("BULLISH_CONTINUATION", 35)
                c = _s("CONSOLIDATION",        20)
            else:
                # Clean trend, nobody trapped
                a = _s("BULLISH_CONTINUATION", 60)
                b = _s("FALSE_BREAKOUT",       25)
                c = _s("CONSOLIDATION",        15)

        # ── TRENDING DOWN ─────────────────────────────────────────────────────
        elif ns == NS_TRENDING_DOWN:
            if ps == "LONGS_TRAPPED":
                # Classic long liquidation setup
                a = _s("LONG_LIQUIDATION",     60 + ts * 0.1)
                b = _s("BEARISH_CONTINUATION", 25)
                c = _s("FALSE_BREAKOUT",       15 - ts * 0.05)
            elif ps == "SHORTS_TRAPPED":
                # Warning: downtrend weakening, squeeze risk
                a = _s("BEARISH_CONTINUATION", 40)
                b = _s("BULLISH_REVERSAL",     35 + ts * 0.15)
                c = _s("CONSOLIDATION",        25)
            else:
                # Clean downtrend
                a = _s("BEARISH_CONTINUATION", 60)
                b = _s("FALSE_BREAKOUT",       25)
                c = _s("CONSOLIDATION",        15)

        # ── ACCUMULATING ──────────────────────────────────────────────────────
        elif ns == NS_ACCUMULATING:
            if pd == "UP":
                a = _s("RANGE_EXPANSION_UP",    50)
                b = _s("CONSOLIDATION",         30)
                c = _s("RANGE_EXPANSION_DOWN",  20)
            elif pd == "DOWN":
                a = _s("RANGE_EXPANSION_DOWN",  45)
                b = _s("CONSOLIDATION",         35)
                c = _s("RANGE_EXPANSION_UP",    20)
            else:
                a = _s("CONSOLIDATION",         45)
                b = _s("RANGE_EXPANSION_UP",    30)
                c = _s("RANGE_EXPANSION_DOWN",  25)

        # ── DISTRIBUTING ──────────────────────────────────────────────────────
        elif ns == NS_DISTRIBUTING:
            if pd == "DOWN":
                a = _s("RANGE_EXPANSION_DOWN",  55)
                b = _s("BEARISH_REVERSAL",      25)
                c = _s("CONSOLIDATION",         20)
            elif pd == "UP":
                a = _s("FALSE_BREAKOUT",        45)
                b = _s("CONSOLIDATION",         35)
                c = _s("RANGE_EXPANSION_DOWN",  20)
            else:
                a = _s("CONSOLIDATION",         40)
                b = _s("RANGE_EXPANSION_DOWN",  35)
                c = _s("BEARISH_REVERSAL",      25)

        # ── UNKNOWN / DEFAULT ─────────────────────────────────────────────────
        else:
            a = _s("CONSOLIDATION",         40)
            b = _s("RANGE_EXPANSION_UP",    30)
            c = _s("RANGE_EXPANSION_DOWN",  30)

        # Clamp probabilities to valid range
        a = Scenario(a.label, max(5.0, min(90.0, a.probability)), a.description, a.direction)
        b = Scenario(b.label, max(5.0, min(90.0, b.probability)), b.description, b.direction)
        c = Scenario(c.label, max(5.0, min(90.0, c.probability)), c.description, c.direction)

        return a, b, c

    @async_retry(retries=3, delay=1.0)
    async def _persist(self, ts_ms: int, timeframe: str, ss: ScenarioSet) -> None:
        async with self.session_factory() as session:
            rec = SolScenarioSet(
                timestamp  = ts_ms,
                timeframe  = timeframe,
                created_at = datetime.now(timezone.utc),
                **ss.to_db_dict(),
            )
            await session.merge(rec)
            await session.commit()
