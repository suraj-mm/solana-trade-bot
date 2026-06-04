"""
Setup DNA Engine — Tier 11
============================
Creates a 20-feature normalized fingerprint for every setup.
Features are used for cosine similarity search against historical setups.

Feature vector (all 0.0-1.0 normalized):
  0:  phase_confidence       (0-100 → 0-1)
  1:  phase_type             (ACCUMULATION=1, EXPANSION=0.75, MANIPULATION=0.5, DISTRIBUTION=0.25, OTHER=0)
  2:  context_score          (0-100 → 0-1)
  3:  bias_aligned           (1=ALIGNED, 0.5=MIXED, 0=OPPOSED)
  4:  manipulation_window    (bool)
  5:  expansion_window       (bool)
  6:  btc_divergence         (bool)
  7:  narrative_confidence   (0-100 → 0-1)
  8:  narrative_aligned      (1=aligned, 0=not)
  9:  structure_bullish      (bool)
  10: orderflow_score        (0-100 → 0-1)
  11: absorption_detected    (bool)
  12: cvd_divergence         (bool)
  13: volume_above_poc       (bool)
  14: session_quality        (OVERLAP=1, NY=0.75, LONDON=0.5, ASIA=0.25, OFF=0)
  15: confluence_score       (0-100 → 0-1)
  16: liq_cascade_potential  (0-100 → 0-1)
  17: ob_present             (bool)
  18: fvg_present            (bool)
  19: retest_quality         (HIGH=1, MEDIUM=0.5, LOW=0.2, NONE=0)
"""
from __future__ import annotations

import json
import logging
from datetime import datetime
from typing import Optional

from sqlalchemy.orm import sessionmaker
from sqlalchemy.ext.asyncio import AsyncSession

from intelligence.market_phase.phase_context import PhaseContext, NULL_PHASE_CONTEXT
from intelligence.context.context_snapshot import ContextSnapshot, NULL_CONTEXT_SNAPSHOT
from intelligence.narrative.narrative_context import NarrativeContext, NULL_NARRATIVE_CONTEXT
from intelligence.orderflow.orderflow_engine import OrderflowSnapshot, NULL_ORDERFLOW_SNAPSHOT
from intelligence.confluence.master_confluence import ConfluenceResult, NULL_CONFLUENCE
from intelligence.derivatives.liquidation_engine import LiquidationSnapshot, NULL_LIQUIDATION_SNAPSHOT
from utils.retry import async_retry

logger = logging.getLogger(__name__)

FEATURE_NAMES = [
    "phase_confidence", "phase_type", "context_score", "bias_aligned",
    "manipulation_window", "expansion_window", "btc_divergence",
    "narrative_confidence", "narrative_aligned", "structure_bullish",
    "orderflow_score", "absorption_detected", "cvd_divergence",
    "volume_above_poc", "session_quality", "confluence_score",
    "liq_cascade_potential", "ob_present", "fvg_present", "retest_quality",
]

_PHASE_MAP = {
    "ACCUMULATION": 1.0, "EXPANSION": 0.75,
    "MANIPULATION": 0.5, "DISTRIBUTION": 0.25,
}
_SESSION_MAP = {
    "OVERLAP": 1.0, "NEW_YORK": 0.75, "LONDON": 0.5, "ASIA": 0.25, "OFF_HOURS": 0.0
}
_BIAS_MAP = {"ALIGNED": 1.0, "MOSTLY_ALIGNED": 0.75, "MIXED": 0.5, "OPPOSED": 0.0}
_RETEST_MAP = {"HIGH": 1.0, "MEDIUM": 0.5, "LOW": 0.2, "NONE": 0.0}


def build_feature_vector(
    direction:   str,
    phase:       PhaseContext        = NULL_PHASE_CONTEXT,
    context:     ContextSnapshot     = NULL_CONTEXT_SNAPSHOT,
    narrative:   NarrativeContext    = NULL_NARRATIVE_CONTEXT,
    orderflow:   OrderflowSnapshot   = NULL_ORDERFLOW_SNAPSHOT,
    confluence:  ConfluenceResult    = NULL_CONFLUENCE,
    liq:         LiquidationSnapshot = NULL_LIQUIDATION_SNAPSHOT,
    ob_present:  bool = False,
    fvg_present: bool = False,
    retest_qual: str  = "NONE",
    vol_above_poc: bool = False,
    structure_aligned: bool = False,
) -> list[float]:
    """Builds 20-feature normalized vector."""
    cascade = liq.long_cascade_potential if direction == "LONG" else liq.short_cascade_potential
    narr_aligned = 1.0 if narrative.recommended_bias == direction else 0.0

    return [
        phase.phase_confidence / 100.0,
        _PHASE_MAP.get(phase.phase, 0.0),
        context.context_score / 100.0,
        _BIAS_MAP.get(context.bias_alignment, 0.5),
        float(context.manipulation_window),
        float(context.expansion_window),
        float(context.btc_divergence),
        narrative.narrative_confidence / 100.0,
        narr_aligned,
        float(structure_aligned),
        orderflow.orderflow_score / 100.0,
        float(orderflow.absorption_detected),
        float(orderflow.cvd_divergence),
        float(vol_above_poc),
        _SESSION_MAP.get(context.session_name, 0.0),
        confluence.confluence_score / 100.0,
        min(1.0, cascade / 100.0),
        float(ob_present),
        float(fvg_present),
        _RETEST_MAP.get(retest_qual, 0.0),
    ]


class SetupDNAEngine:
    """Creates and stores setup DNA fingerprints."""

    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory

    async def record_setup(
        self,
        timestamp: datetime,
        timeframe: str,
        direction: str,
        setup_type: str,
        phase: PhaseContext = NULL_PHASE_CONTEXT,
        context: ContextSnapshot = NULL_CONTEXT_SNAPSHOT,
        narrative: NarrativeContext = NULL_NARRATIVE_CONTEXT,
        orderflow: OrderflowSnapshot = NULL_ORDERFLOW_SNAPSHOT,
        confluence: ConfluenceResult = NULL_CONFLUENCE,
        liq: LiquidationSnapshot = NULL_LIQUIDATION_SNAPSHOT,
        ob_present: bool = False,
        fvg_present: bool = False,
        retest_qual: str = "NONE",
        vol_above_poc: bool = False,
        structure_aligned: bool = False,
        entry_price: float = 0.0,
    ) -> Optional[int]:
        """Records setup DNA and returns the DB row ID."""
        ts_ms = int(timestamp.timestamp() * 1000)
        vector = build_feature_vector(
            direction, phase, context, narrative, orderflow,
            confluence, liq, ob_present, fvg_present, retest_qual,
            vol_above_poc, structure_aligned,
        )
        return await self._persist(ts_ms, timeframe, direction, setup_type, vector, entry_price, phase, context)

    @async_retry(retries=3, delay=1.0)
    async def _persist(
        self, ts_ms, timeframe, direction, setup_type,
        vector, entry_price, phase, context
    ) -> Optional[int]:
        from database.models import SolSetupDNA
        async with self.session_factory() as session:
            rec = SolSetupDNA(
                timestamp       = ts_ms,
                timeframe       = timeframe,
                setup_type      = setup_type,
                direction       = direction,
                phase_at_entry  = phase.phase,
                session_at_entry = context.session_name,
                feature_vector  = json.dumps([round(v, 6) for v in vector]),
                feature_names   = json.dumps(FEATURE_NAMES),
                outcome         = "PENDING",
                entry_price     = entry_price,
            )
            session.add(rec)
            await session.commit()
            await session.refresh(rec)
            return rec.id
