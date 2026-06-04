"""
Context Aggregator Engine — Tier 2 Master
==========================================
Runs all Tier 2 sub-engines and produces the final ContextSnapshot.
Persists to sol_context_snapshot.

Scoring model (0-100):
  Bias alignment:    ALIGNED=40pts, MOSTLY_ALIGNED=25pts, MIXED=10pts, OPPOSED=0pts
  Session quality:   OVERLAP=25pts, expansion_window=20pts, OPEN=15pts, manip_window=-10pts
  BTC correlation:   aligned with governing bias=+15pts, divergence=-10pts
  Dominance signal:  ALTSEASON=+15, RISK_ON=+10, NEUTRAL=0, RISK_OFF=-15, BTC_RISING=-5
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import sessionmaker
from sqlalchemy.ext.asyncio import AsyncSession

from intelligence.context.context_snapshot import ContextSnapshot, NULL_CONTEXT_SNAPSHOT
from intelligence.context.multi_timeframe_context import MultiTimeframeContextEngine
from intelligence.context.session_intelligence import SessionIntelligenceEngine
from intelligence.context.btc_correlation import BTCCorrelationEngine
from intelligence.context.dominance_engine import DominanceEngine
from utils.retry import async_retry

logger = logging.getLogger(__name__)


def _grade(score: float) -> str:
    if score >= 90: return "S"
    if score >= 80: return "A"
    if score >= 70: return "B"
    if score >= 55: return "C"
    if score >= 40: return "D"
    return "F"


def _compute_score(data: dict[str, Any]) -> float:
    score = 50.0  # base

    # Bias alignment contribution
    align = data.get("bias_alignment", "MIXED")
    score += {"ALIGNED": 40, "MOSTLY_ALIGNED": 25, "MIXED": 10, "OPPOSED": 0}.get(align, 10)
    score -= 50  # remove base offset so aligned = +40 relative to MIXED

    # Session contribution
    if data.get("expansion_window"):
        score += 20
    if data.get("manipulation_window"):
        score -= 10
    session = data.get("session_name", "OFF_HOURS")
    score += {"OVERLAP": 15, "NEW_YORK": 10, "LONDON": 8, "ASIA": 5, "OFF_HOURS": 0}.get(session, 0)

    # BTC correlation
    if data.get("btc_divergence"):
        score -= 10
    elif abs(data.get("btc_correlation", 0)) > 0.5:
        # BTC aligned with our bias = confidence boost
        gov_bias = data.get("htf_governing_bias", "NEUTRAL")
        corr_positive = data.get("btc_correlation", 0) > 0
        if (gov_bias == "BULLISH" and corr_positive) or (gov_bias == "BEARISH" and not corr_positive):
            score += 15

    # Dominance
    dom_map = {"ALTSEASON": 15, "RISK_ON": 10, "NEUTRAL": 0, "BTC_DOMINANCE_RISING": -5, "RISK_OFF": -15}
    score += dom_map.get(data.get("dominance_signal", "NEUTRAL"), 0)

    return max(0.0, min(100.0, score))


def _alignment_label(data: dict[str, Any]) -> str:
    align = data.get("bias_alignment", "MIXED")
    if align == "ALIGNED":   return "FULLY_ALIGNED"
    if align == "MOSTLY_ALIGNED": return "MOSTLY_ALIGNED"
    if align == "OPPOSED":   return "CONFLICTED"
    return "MIXED"


def _build_narrative(data: dict[str, Any], score: float) -> str:
    gov = data.get("htf_governing_bias", "NEUTRAL")
    sess = data.get("session_name", "")
    align = data.get("bias_alignment", "MIXED")
    dom = data.get("dominance_signal", "NEUTRAL")

    parts = []
    parts.append(f"HTF bias is {gov} ({align} across timeframes).")
    if data.get("manipulation_window"):
        parts.append("Currently in a manipulation window — high stop-hunt risk.")
    elif data.get("expansion_window"):
        parts.append(f"{sess} expansion window active — directional moves expected.")
    if data.get("btc_divergence"):
        parts.append(f"BTC divergence detected ({data.get('btc_divergence_type')}).")
    if dom in ("RISK_OFF", "ALTSEASON"):
        parts.append(f"Dominance: {dom}.")
    return " ".join(parts)


class ContextAggregatorEngine:
    """
    Master Tier 2 aggregator. Runs all sub-engines, produces ContextSnapshot,
    persists to sol_context_snapshot.
    """

    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory
        self.mtf     = MultiTimeframeContextEngine(session_factory)
        self.session_eng = SessionIntelligenceEngine(session_factory)
        self.btc_corr    = BTCCorrelationEngine(session_factory)
        self.dominance   = DominanceEngine(session_factory)

    async def process_latest(
        self,
        timestamp: datetime,
        timeframe: str = "15m",
        **kwargs,
    ) -> ContextSnapshot:
        ts_ms = int(timestamp.timestamp() * 1000)
        try:
            # Run all sub-engines
            mtf_data  = await self.mtf.compute(ts_ms)
            sess_data = self.session_eng.compute(timestamp)
            btc_data  = await self.btc_corr.compute(ts_ms, timeframe)
            dom_data  = await self.dominance.compute(ts_ms)

            # Merge
            data: dict[str, Any] = {}
            data.update(mtf_data)
            data.update(sess_data)
            data.update(btc_data)
            data.update(dom_data)

            score     = _compute_score(data)
            grade     = _grade(score)
            alignment = _alignment_label(data)
            narrative = _build_narrative(data, score)

            ctx = ContextSnapshot(
                daily_bias          = data.get("daily_bias",         "NEUTRAL"),
                h4_bias             = data.get("h4_bias",            "NEUTRAL"),
                h1_bias             = data.get("h1_bias",            "NEUTRAL"),
                m15_bias            = data.get("m15_bias",           "NEUTRAL"),
                m5_bias             = data.get("m5_bias",            "NEUTRAL"),
                htf_governing_bias  = data.get("htf_governing_bias", "NEUTRAL"),
                bias_alignment      = data.get("bias_alignment",     "MIXED"),
                bias_strength       = data.get("bias_strength",      "WEAK"),
                session_name        = data.get("session_name",       "OFF_HOURS"),
                session_phase       = data.get("session_phase",      "MID"),
                session_bias        = data.get("htf_governing_bias", "NEUTRAL"),
                manipulation_window = data.get("manipulation_window", False),
                expansion_window    = data.get("expansion_window",   False),
                session_pattern     = data.get("session_pattern",    "NONE"),
                btc_correlation     = data.get("btc_correlation",    0.0),
                btc_divergence      = data.get("btc_divergence",     False),
                btc_divergence_type = data.get("btc_divergence_type","NONE"),
                btc_lead_lag        = data.get("btc_lead_lag",       0),
                btc_dominance       = data.get("btc_dominance",      0.0),
                btc_d_trend         = data.get("btc_d_trend",        "FLAT"),
                usdt_dominance      = data.get("usdt_dominance",     0.0),
                usdt_d_trend        = data.get("usdt_d_trend",       "FLAT"),
                dominance_signal    = data.get("dominance_signal",   "NEUTRAL"),
                context_score       = round(score, 2),
                context_grade       = grade,
                context_alignment   = alignment,
                context_narrative   = narrative,
            )

            await self._persist(ts_ms, timeframe, ctx)
            logger.info(
                f"[Context] ts={ts_ms} score={score:.1f} ({grade}) "
                f"bias={ctx.htf_governing_bias} session={ctx.session_name}"
            )
            return ctx

        except Exception as exc:
            logger.error(f"[Context] Aggregation failed: {exc}", exc_info=True)
            return NULL_CONTEXT_SNAPSHOT

    @async_retry(retries=3, delay=1.0)
    async def _persist(self, ts_ms: int, timeframe: str, ctx: ContextSnapshot) -> None:
        from database.models import SolContextSnapshot
        async with self.session_factory() as session:
            rec = SolContextSnapshot(timestamp=ts_ms, timeframe=timeframe, **ctx.to_db_dict())
            await session.merge(rec)
            await session.commit()
