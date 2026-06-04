"""
Tiers 2.5–2.9 — Narrative-First Intelligence Package
======================================================
BEYORA EVOLUTION: Narrative-First Decision Architecture

Execution order:
  2.5  MarketNarrativeEngine    — What is happening? (4-state)
  2.6  ParticipantEngine        — Who is trapped?
  2.7  PathOfLeastResistanceEngine — Which direction is easier?
  2.8  ScenarioEngine           — What futures are possible?
  2.9  TradeEligibilityEngine   — Should we trade at all? (VETO)
"""
from intelligence.narrative.narrative_context import (
    NarrativeContext, NULL_NARRATIVE_CONTEXT,
    NS_ACCUMULATING, NS_DISTRIBUTING, NS_TRENDING_UP, NS_TRENDING_DOWN, NS_UNKNOWN,
    NT_TO_NS_MAP,
)
from intelligence.narrative.market_narrative_engine import MarketNarrativeEngine
from intelligence.narrative.participant_engine import (
    ParticipantEngine, ParticipantSnapshot, NULL_PARTICIPANT_SNAPSHOT,
)
from intelligence.narrative.path_of_least_resistance import (
    PathOfLeastResistanceEngine, PathSnapshot, NULL_PATH_SNAPSHOT,
)
from intelligence.narrative.scenario_engine import (
    ScenarioEngine, ScenarioSet, Scenario, NULL_SCENARIO_SET,
)
from intelligence.narrative.trade_eligibility import (
    TradeEligibilityEngine, EligibilityResult, NULL_ELIGIBILITY,
    VERDICT_ALLOWED, VERDICT_WAIT, VERDICT_NO_TRADE, VERDICT_INVALIDATED,
)

__all__ = [
    # Context / dataclasses
    "NarrativeContext",
    "NULL_NARRATIVE_CONTEXT",
    "NS_ACCUMULATING",
    "NS_DISTRIBUTING",
    "NS_TRENDING_UP",
    "NS_TRENDING_DOWN",
    "NS_UNKNOWN",
    "NT_TO_NS_MAP",

    # Tier 2.5 — Narrative
    "MarketNarrativeEngine",

    # Tier 2.6 — Participants
    "ParticipantEngine",
    "ParticipantSnapshot",
    "NULL_PARTICIPANT_SNAPSHOT",

    # Tier 2.7 — Path
    "PathOfLeastResistanceEngine",
    "PathSnapshot",
    "NULL_PATH_SNAPSHOT",

    # Tier 2.8 — Scenarios
    "ScenarioEngine",
    "ScenarioSet",
    "Scenario",
    "NULL_SCENARIO_SET",

    # Tier 2.9 — Eligibility (VETO)
    "TradeEligibilityEngine",
    "EligibilityResult",
    "NULL_ELIGIBILITY",
    "VERDICT_ALLOWED",
    "VERDICT_WAIT",
    "VERDICT_NO_TRADE",
    "VERDICT_INVALIDATED",
]
