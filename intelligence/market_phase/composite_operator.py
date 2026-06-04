"""
Composite Operator Engine — Institutional Intent Estimator
==========================================================
BEYORA Phase 1.1 — Tier 1 Sub-Engine

Synthesizes ALL available evidence into a single institutional verdict:
  ACCUMULATING → bias for LONG setups
  DISTRIBUTING → bias for SHORT setups
  NEUTRAL      → insufficient convergence, require extra confirmation

Inputs consumed:
  - Market Phase (PhaseContext from MarketPhaseEngine)
  - Accumulation Score
  - Distribution Score
  - Manipulation Score + Type
  - Open Interest: delta, classification (NEW_LONGS / LONG_COVERING / etc.)
  - Funding Rate: squeeze risk, extreme positioning
  - CVD: directional orderflow confirmation
  - RVOL: volume confirmation of institutional participation

OI Classification Logic:
  OI ↑ + Price ↑ → NEW_LONGS (institutional buying)
  OI ↑ + Price ↓ → NEW_SHORTS (institutional shorting)
  OI ↓ + Price ↑ → SHORT_COVERING (short squeeze)
  OI ↓ + Price ↓ → LONG_COVERING (longs exiting)
  OI extreme high + Funding extreme + → OVERCROWDED_LONGS
  OI extreme high + Funding extreme - → OVERCROWDED_SHORTS
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any, List, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from database.models import SolFeatureStore, SolCompositeOperator
from intelligence.market_phase.phase_context import (
    PhaseContext, NULL_PHASE_CONTEXT,
    PHASE_ACCUMULATION, PHASE_MANIPULATION, PHASE_EXPANSION,
    PHASE_DISTRIBUTION, PHASE_RE_ACCUMULATION, PHASE_RE_DISTRIBUTION,
    BIAS_ACCUMULATING, BIAS_DISTRIBUTING, BIAS_NEUTRAL,
)
from utils.retry import async_retry

logger = logging.getLogger(__name__)

# ── OI Classification Thresholds ─────────────────────────────────────────────
OI_DELTA_THRESHOLD    = 0.005   # 0.5% change considered significant
FUNDING_EXTREME_HIGH  = 0.0005  # 0.05% per 8h = crowded longs
FUNDING_EXTREME_LOW   = -0.0005 # -0.05% per 8h = crowded shorts
FUNDING_SQUEEZE_RISK  = 0.0008  # 0.08% — squeeze imminent


class CompositeOperatorEngine:
    """
    Final institutional intent synthesis.

    Combines phase + OI + funding + CVD + volume into a single bias.
    The composite bias is the governing filter for trade direction:
    - ACCUMULATING → only LONG setups are fully scored
    - DISTRIBUTING → only SHORT setups are fully scored
    - NEUTRAL      → both directions require max confirmation

    Uses a weighted voting system:
      Phase:         30% weight (highest — the master context)
      OI delta:      25% weight (new money = institutional)
      CVD:           20% weight (orderflow direction)
      Funding:       15% weight (crowding / squeeze risk)
      Volume:        10% weight (confirmation)
    """

    WEIGHTS = {
        "phase":   0.30,
        "oi":      0.25,
        "cvd":     0.20,
        "funding": 0.15,
        "volume":  0.10,
    }

    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory

    async def process_latest(
        self,
        timestamp: datetime,
        timeframe: str = "15m",
        phase_ctx: Optional[PhaseContext] = None,
        accumulation_score: float = 0.0,
        distribution_score: float = 0.0,
        manipulation_score: float = 0.0,
    ) -> None:
        """
        Compute composite operator bias.

        Args:
            timestamp:          Bar timestamp.
            timeframe:          15m primary.
            phase_ctx:          PhaseContext from MarketPhaseEngine (may be None).
            accumulation_score: From AccumulationEngine.
            distribution_score: From DistributionEngine.
            manipulation_score: From ManipulationEngine.
        """
        ts_ms = int(timestamp.timestamp() * 1000)
        ctx   = phase_ctx or NULL_PHASE_CONTEXT

        async with self.session_factory() as session:
            fs = await self._fetch_features(session, ts_ms)

        # ── Extract FS Metrics ────────────────────────────────────────────
        cvd          = fs.cvd          if fs and fs.cvd          is not None else 0.0
        rvol         = fs.rvol         if fs and hasattr(fs, "rvol") and fs.rvol else 1.0
        oi_delta     = fs.oi_delta     if fs and fs.oi_delta     is not None else 0.0
        oi_delta_pct = fs.oi_delta_pct if fs and hasattr(fs, "oi_delta_pct") and fs.oi_delta_pct is not None else 0.0
        funding_rate = fs.funding_rate if fs and fs.funding_rate is not None else 0.0

        # ── OI Classification ─────────────────────────────────────────────
        oi_class = self._classify_oi(oi_delta_pct, funding_rate, ctx)

        # ── Funding Signal ────────────────────────────────────────────────
        funding_signal = self._classify_funding(funding_rate)

        # ── Weighted Voting ───────────────────────────────────────────────
        bull_vote = 0.0
        bear_vote = 0.0

        # Phase vote (highest weight)
        if ctx.phase in (PHASE_ACCUMULATION, PHASE_RE_ACCUMULATION):
            bull_vote += self.WEIGHTS["phase"]
        elif ctx.phase in (PHASE_DISTRIBUTION, PHASE_RE_DISTRIBUTION):
            bear_vote += self.WEIGHTS["phase"]
        elif ctx.phase == PHASE_MANIPULATION:
            if ctx.manipulation_type == "BULLISH":
                bull_vote += self.WEIGHTS["phase"]
            elif ctx.manipulation_type == "BEARISH":
                bear_vote += self.WEIGHTS["phase"]
        elif ctx.phase == PHASE_EXPANSION:
            if ctx.operator_bias == BIAS_ACCUMULATING:
                bull_vote += self.WEIGHTS["phase"] * 0.7
            else:
                bear_vote += self.WEIGHTS["phase"] * 0.7

        # OI vote
        if oi_class in ("NEW_LONGS", "SHORT_COVERING"):
            bull_vote += self.WEIGHTS["oi"]
        elif oi_class in ("NEW_SHORTS", "LONG_COVERING"):
            bear_vote += self.WEIGHTS["oi"]
        elif oi_class == "OVERCROWDED_LONGS":
            bear_vote += self.WEIGHTS["oi"] * 0.5   # Crowded = contrarian bearish
        elif oi_class == "OVERCROWDED_SHORTS":
            bull_vote += self.WEIGHTS["oi"] * 0.5

        # CVD vote
        if cvd > 0:
            bull_vote += self.WEIGHTS["cvd"]
        elif cvd < 0:
            bear_vote += self.WEIGHTS["cvd"]

        # Funding vote
        if funding_signal == "BEARISH_PRESSURE":
            bear_vote += self.WEIGHTS["funding"]
        elif funding_signal == "BULLISH_PRESSURE":
            bull_vote += self.WEIGHTS["funding"]
        elif funding_signal == "EXTREME_LONGS":
            bear_vote += self.WEIGHTS["funding"]   # Extreme positive funding → shorts may squeeze longs
        elif funding_signal == "EXTREME_SHORTS":
            bull_vote += self.WEIGHTS["funding"]

        # Volume vote
        vol_conf = rvol > 1.2
        if vol_conf:
            # Volume confirms the direction of the dominant vote
            if bull_vote > bear_vote:
                bull_vote += self.WEIGHTS["volume"]
            else:
                bear_vote += self.WEIGHTS["volume"]

        # ── Bias Decision ─────────────────────────────────────────────────
        total_vote = bull_vote + bear_vote
        if total_vote == 0:
            composite_bias = BIAS_NEUTRAL
            confidence     = 0.0
        elif bull_vote > bear_vote * 1.3:    # Bull must win by 30% margin
            composite_bias = BIAS_ACCUMULATING
            confidence     = min((bull_vote / max(total_vote, 1e-6)) * 100, 100.0)
        elif bear_vote > bull_vote * 1.3:
            composite_bias = BIAS_DISTRIBUTING
            confidence     = min((bear_vote / max(total_vote, 1e-6)) * 100, 100.0)
        else:
            composite_bias = BIAS_NEUTRAL
            confidence     = 0.0

        # CVD alignment
        cvd_align = (
            "ALIGNED_BULL" if cvd > 0.5 else
            "ALIGNED_BEAR" if cvd < -0.5 else
            "FLAT"
        )

        await self._persist({
            "timestamp":           ts_ms,
            "timeframe":           timeframe,
            "composite_bias":      composite_bias,
            "bias_confidence":     round(confidence, 2),
            "dominant_timeframe":  timeframe,
            "oi_classification":   oi_class,
            "oi_delta":            round(oi_delta, 2),
            "oi_delta_pct":        round(oi_delta_pct, 4),
            "funding_signal":      funding_signal,
            "funding_rate":        round(funding_rate, 6),
            "volume_confirmation": vol_conf,
            "rvol":                round(rvol, 3),
            "cvd_alignment":       cvd_align,
            "phase_input":         ctx.phase,
            "accumulation_score_in":  accumulation_score,
            "distribution_score_in":  distribution_score,
            "manipulation_score_in":  manipulation_score,
        })

        logger.info(
            f"[CompositeOp] {timeframe} ts={ts_ms} "
            f"Bias={composite_bias} ({confidence:.1f}%) "
            f"OI={oi_class} | Funding={funding_signal} | CVD={cvd_align}"
        )

    # ── Classification Helpers ────────────────────────────────────────────

    def _classify_oi(
        self, oi_delta_pct: float, funding_rate: float, ctx: PhaseContext
    ) -> str:
        """
        Classify OI movement:
          OI ↑ + Price context ↑ → NEW_LONGS
          OI ↑ + Price context ↓ → NEW_SHORTS
          OI ↓ + Price context ↑ → SHORT_COVERING
          OI ↓ + Price context ↓ → LONG_COVERING
          Extreme positioning → OVERCROWDED_*
        """
        # Extreme positioning
        if oi_delta_pct > 0.05 and funding_rate > FUNDING_EXTREME_HIGH:
            return "OVERCROWDED_LONGS"
        if oi_delta_pct > 0.05 and funding_rate < FUNDING_EXTREME_LOW:
            return "OVERCROWDED_SHORTS"

        # Use phase context to determine price direction
        bullish_phase = ctx.phase in (PHASE_ACCUMULATION, PHASE_RE_ACCUMULATION, PHASE_EXPANSION) or (
            ctx.phase == PHASE_MANIPULATION and ctx.manipulation_type == "BULLISH"
        )
        bearish_phase = ctx.phase in (PHASE_DISTRIBUTION, PHASE_RE_DISTRIBUTION) or (
            ctx.phase == PHASE_MANIPULATION and ctx.manipulation_type == "BEARISH"
        )

        if abs(oi_delta_pct) < OI_DELTA_THRESHOLD:
            return "NEUTRAL"

        if oi_delta_pct > 0:
            return "NEW_LONGS" if bullish_phase else "NEW_SHORTS"
        else:  # OI decreasing
            return "SHORT_COVERING" if bullish_phase else "LONG_COVERING"

    def _classify_funding(self, funding_rate: float) -> str:
        if funding_rate > FUNDING_SQUEEZE_RISK:
            return "EXTREME_LONGS"
        if funding_rate < -FUNDING_SQUEEZE_RISK:
            return "EXTREME_SHORTS"
        if funding_rate > FUNDING_EXTREME_HIGH:
            return "BULLISH_PRESSURE"
        if funding_rate < FUNDING_EXTREME_LOW:
            return "BEARISH_PRESSURE"
        return "NEUTRAL"

    # ── DB ────────────────────────────────────────────────────────────────

    async def _fetch_features(
        self, session: AsyncSession, ts_ms: int
    ) -> Optional[SolFeatureStore]:
        stmt = (
            select(SolFeatureStore)
            .where(SolFeatureStore.timestamp <= ts_ms)
            .order_by(SolFeatureStore.timestamp.desc())
            .limit(1)
        )
        result = await session.execute(stmt)
        return result.scalars().first()

    @async_retry(retries=3, delay=1.0)
    async def _persist(self, data: dict[str, Any]) -> None:
        async with self.session_factory() as session:
            record = SolCompositeOperator(**{k: v for k, v in data.items()})
            record.created_at = datetime.utcnow()
            await session.merge(record)
            await session.commit()
