"""
AI Ranker — Tier 12
======================
Ranks opportunities on a 0-100 scale using weighted rules.
Architecture: WEIGHTED_RULES (v1) → upgradeable to XGBoost (v2).

CRITICAL RULE: AI ranks opportunities. AI never creates them.
Only setups that have passed ALL upstream gates (Tiers 1-11) reach here.

Scoring weights:
  Confluence Score:   35%  (most important — all tiers combined)
  Statistical Edge:   20%  (historical win rate and expectancy)
  Phase Quality:      15%  (phase confidence × direction alignment)
  Narrative Strength: 10%  (recommended bias alignment)
  Orderflow Signal:   10%  (who is aggressive right now)
  Session Quality:     5%  (expansion window bonus)
  Retest Quality:      5%  (entry precision bonus)
"""
from __future__ import annotations
import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from sqlalchemy.orm import sessionmaker
from sqlalchemy.ext.asyncio import AsyncSession

from intelligence.confluence.master_confluence import ConfluenceResult, NULL_CONFLUENCE
from intelligence.market_phase.phase_context import PhaseContext, NULL_PHASE_CONTEXT
from intelligence.context.context_snapshot import ContextSnapshot, NULL_CONTEXT_SNAPSHOT
from intelligence.narrative.narrative_context import NarrativeContext, NULL_NARRATIVE_CONTEXT
from intelligence.orderflow.orderflow_engine import OrderflowSnapshot, NULL_ORDERFLOW_SNAPSHOT
from intelligence.statistical.similarity_engine import SimilarityResult
from utils.retry import async_retry

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class AIRankResult:
    ai_rank_score:          float = 0.0
    ai_rank_tier:           str   = "F"
    ai_confidence:          float = 0.0
    top_feature_1:          str   = ""
    top_feature_1_value:    float = 0.0
    top_feature_2:          str   = ""
    top_feature_2_value:    float = 0.0
    top_feature_3:          str   = ""
    top_feature_3_value:    float = 0.0
    model_version:          str   = "rule_v1"
    model_type:             str   = "WEIGHTED_RULES"
    calibrated_probability: float = 0.0
    drift_score:            float = 0.0
    ai_verdict:             str   = "AVOID"
    ai_reasoning:           str   = ""

    def to_db_dict(self) -> dict:
        return {
            "ai_rank_score":          self.ai_rank_score,
            "ai_rank_tier":           self.ai_rank_tier,
            "ai_confidence":          self.ai_confidence,
            "top_feature_1":          self.top_feature_1,
            "top_feature_1_value":    self.top_feature_1_value,
            "top_feature_2":          self.top_feature_2,
            "top_feature_2_value":    self.top_feature_2_value,
            "top_feature_3":          self.top_feature_3,
            "top_feature_3_value":    self.top_feature_3_value,
            "model_version":          self.model_version,
            "model_type":             self.model_type,
            "calibrated_probability": self.calibrated_probability,
            "drift_score":            self.drift_score,
            "ai_verdict":             self.ai_verdict,
            "ai_reasoning":           self.ai_reasoning,
        }


NULL_AI_RANK = AIRankResult()


def _grade(score: float) -> str:
    if score >= 90: return "S"
    if score >= 80: return "A"
    if score >= 70: return "B"
    if score >= 55: return "C"
    if score >= 40: return "D"
    return "F"


def _verdict(score: float, conf_grade: str) -> str:
    if score >= 85 and conf_grade in ("S", "A"):  return "STRONG_OPPORTUNITY"
    if score >= 70:                                 return "OPPORTUNITY"
    if score >= 55:                                 return "MARGINAL"
    return "AVOID"


# Orderflow signal → score mapping
_OF_MAP = {"STRONG_BUY": 1.0, "BUY": 0.75, "NEUTRAL": 0.5, "SELL": 0.25, "STRONG_SELL": 0.0}
_STAT_EDGE_MAP = {"STRONG": 1.0, "MODERATE": 0.75, "WEAK": 0.5, "INSUFFICIENT": 0.25}


class AIRanker:
    """
    Tier 12: Weighted rule-based opportunity ranker.
    Architecture is hot-swappable to XGBoost when enough training data exists.
    """

    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory

    async def rank(
        self,
        timestamp: datetime,
        timeframe: str = "15m",
        direction: str = "LONG",
        confluence:   ConfluenceResult = NULL_CONFLUENCE,
        phase:        PhaseContext     = NULL_PHASE_CONTEXT,
        context:      ContextSnapshot  = NULL_CONTEXT_SNAPSHOT,
        narrative:    NarrativeContext = NULL_NARRATIVE_CONTEXT,
        orderflow:    OrderflowSnapshot = NULL_ORDERFLOW_SNAPSHOT,
        similarity:   Optional[SimilarityResult] = None,
        retest_quality: str = "NONE",
        sweep_snap=None,   # SweepIntelligenceSnapshot (Tier 4.5 — optional)
        **kwargs,
    ) -> AIRankResult:
        ts_ms = int(timestamp.timestamp() * 1000)
        try:
            # ── Component scores (each 0-100) ──────────────────────────────
            conf_score = confluence.confluence_score  # 0-100

            # Statistical edge → 0-100
            if similarity and similarity.is_reliable:
                stat_score = min(100.0, similarity.win_rate * 100 + similarity.expectancy * 20)
            elif similarity:
                stat_score = 40.0  # partial credit
            else:
                stat_score = 30.0  # no data

            # Phase quality → 0-100
            phase_mult  = phase.score_multiplier(direction)
            phase_score = min(100.0, phase.phase_confidence * phase_mult)

            # Narrative alignment → 0-100
            narr_mult   = narrative.narrative_multiplier(direction)
            narr_score  = min(100.0, narrative.narrative_confidence * narr_mult)

            # Orderflow → 0-100
            of_key = orderflow.orderflow_signal if direction == "LONG" else (
                "STRONG_BUY" if orderflow.orderflow_signal == "STRONG_SELL" else
                "BUY"        if orderflow.orderflow_signal == "SELL" else
                "NEUTRAL"    if orderflow.orderflow_signal == "NEUTRAL" else
                "SELL"       if orderflow.orderflow_signal == "BUY" else "STRONG_SELL"
            )
            of_score = _OF_MAP.get(of_key, 0.5) * 100

            # Session quality → 0-100
            sess_score = {
                "OVERLAP": 100, "NEW_YORK": 80, "LONDON": 65, "ASIA": 40, "OFF_HOURS": 20
            }.get(context.session_name, 40)
            if context.expansion_window: sess_score = min(100, sess_score + 15)

            # Retest quality → 0-100
            ret_score = {"HIGH": 100, "MEDIUM": 60, "LOW": 30, "NONE": 15}.get(retest_quality, 15)

            # Sweep Intelligence → 0-100 (Tier 4.5 advisory feature)
            sweep_ai_score = 50.0   # neutral default
            if sweep_snap is not None:
                q_score  = getattr(sweep_snap, 'sweep_quality_score', 0.0) or 0.0
                accept   = getattr(sweep_snap, 'acceptance_state', 'UNKNOWN') or 'UNKNOWN'
                fail_p   = getattr(sweep_snap, 'failure_probability', 0.5) or 0.5
                intent   = getattr(sweep_snap, 'sweep_intent', 'UNKNOWN') or 'UNKNOWN'
                sweep_type = getattr(sweep_snap, 'sweep_type', 'NONE') or 'NONE'

                # Base from quality
                sweep_ai_score = q_score

                # Acceptance bonus/penalty
                if accept == 'ACCEPTED':        sweep_ai_score = min(100, sweep_ai_score + 15)
                elif accept == 'REJECTED':      sweep_ai_score = max(0,   sweep_ai_score - 10)

                # Intent aligned bonus
                intent_aligned = (
                    (direction == 'LONG'  and sweep_type == 'BULLISH_SWEEP') or
                    (direction == 'SHORT' and sweep_type == 'BEARISH_SWEEP')
                )
                if intent_aligned and intent not in ('UNKNOWN',):
                    sweep_ai_score = min(100, sweep_ai_score + 10)

                # Counter-thesis penalty
                sweep_ai_score = sweep_ai_score * (1.0 - fail_p * 0.5)
                sweep_ai_score = round(max(0.0, min(100.0, sweep_ai_score)), 2)

            # ── Weighted composite ─────────────────────────────────────────
            # Weights sum to 1.00. Sweep takes 5% from confluence (30%) and stat (20%)
            # When sweep_snap is None, sweep_ai_score=50 (neutral, minimal impact)
            components = [
                ("confluence_score",     conf_score,      0.33),
                ("statistical_edge",     stat_score,      0.20),
                ("phase_quality",        phase_score,     0.15),
                ("narrative_alignment",  narr_score,      0.10),
                ("orderflow_signal",     of_score,        0.10),
                ("sweep_intelligence",   sweep_ai_score,  0.07),
                ("session_quality",      sess_score,      0.03),
                ("retest_quality",       ret_score,       0.02),
            ]
            ai_score = sum(v * w for _, v, w in components)
            ai_score = min(100.0, max(0.0, ai_score))

            # Top 3 features by contribution
            contributions = [(n, v * w) for n, v, w in components]
            contributions.sort(key=lambda x: -x[1])

            grade   = _grade(ai_score)
            verdict = _verdict(ai_score, grade)

            # Calibrated probability (Platt scaling approximation)
            # P(win) ≈ sigmoid(ai_score/20 - 2.5)
            import math
            z = ai_score / 20.0 - 2.5
            calib_prob = round(1.0 / (1.0 + math.exp(-z)), 4)

            reasoning = (
                f"AI rank {ai_score:.1f}/100 ({grade}). "
                f"Confluence={conf_score:.0f} Phase={phase_score:.0f} "
                f"Narrative={narr_score:.0f} OF={of_score:.0f} "
                f"Sweep={sweep_ai_score:.0f}. "
                f"Stat edge: {similarity.statistical_edge if similarity else 'N/A'}. "
                f"Verdict: {verdict}."
            )

            result = AIRankResult(
                ai_rank_score          = round(ai_score, 2),
                ai_rank_tier           = grade,
                ai_confidence          = round(conf_score, 2),
                top_feature_1          = contributions[0][0],
                top_feature_1_value    = round(contributions[0][1], 2),
                top_feature_2          = contributions[1][0],
                top_feature_2_value    = round(contributions[1][1], 2),
                top_feature_3          = contributions[2][0],
                top_feature_3_value    = round(contributions[2][1], 2),
                model_version          = "rule_v1",
                model_type             = "WEIGHTED_RULES",
                calibrated_probability = calib_prob,
                drift_score            = 0.0,
                ai_verdict             = verdict,
                ai_reasoning           = reasoning,
            )
            await self._persist(ts_ms, timeframe, direction, result)
            logger.info(f"[AIRanker] {direction} score={ai_score:.1f} ({grade}) verdict={verdict}")
            return result

        except Exception as exc:
            logger.error(f"[AIRanker] Failed: {exc}", exc_info=True)
            return NULL_AI_RANK

    @async_retry(retries=3, delay=1.0)
    async def _persist(self, ts_ms, timeframe, direction, result: AIRankResult) -> None:
        from database.models import SolAIRank
        async with self.session_factory() as session:
            rec = SolAIRank(
                timestamp=ts_ms, timeframe=timeframe, direction=direction,
                **result.to_db_dict(),
            )
            await session.merge(rec)
            await session.commit()
