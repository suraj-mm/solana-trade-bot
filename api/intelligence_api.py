"""
Context + Narrative API — Phase 1.2 + Frontier Expansion v2.0
==============================================================
Exposes Tier 2 (Context), Tier 2.5 (Narrative), and Tier 4.5 (Sweep Intelligence).

Endpoints:
  GET /api/v1/context              — Latest multi-TF context snapshot
  GET /api/v1/narrative            — Latest market narrative
  GET /api/v1/confluence           — Latest master confluence score
  GET /api/v1/trade-plans          — Latest frozen trade plans
  GET /api/v1/liquidation          — Latest liquidation levels
  GET /api/v1/engine-health        — All engine health statuses
  GET /api/v1/ai-rank              — Latest AI opportunity rank
  GET /api/v1/sweep-intelligence   — Latest sweep interpretation (Tier 4.5)
"""
from __future__ import annotations

import logging
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database.models import (
    SolContextSnapshot, SolMarketNarrative, SolConfluenceScore,
    SolTradePlan, SolLiquidationEstimate, SolEngineHealth,
    SolAIRank, SolOrderflowSnapshot, SolSweepIntelligence,
)
from api.deps import get_db

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1", tags=["intelligence_phase12"])

TIMEFRAME = "15m"


@router.get("/context")
async def get_context(db: AsyncSession = Depends(get_db)):
    """Latest multi-timeframe context snapshot."""
    row = (await db.execute(
        select(SolContextSnapshot)
        .where(SolContextSnapshot.timeframe == TIMEFRAME)
        .order_by(SolContextSnapshot.timestamp.desc())
        .limit(1)
    )).scalars().first()

    if not row:
        return {"status": "no_data", "context": None}

    return {
        "status": "ok",
        "context": {
            "timestamp":          row.timestamp,
            "daily_bias":         row.daily_bias,
            "h4_bias":            row.h4_bias,
            "h1_bias":            row.h1_bias,
            "m15_bias":           row.m15_bias,
            "htf_governing_bias": row.htf_governing_bias,
            "bias_alignment":     row.bias_alignment,
            "bias_strength":      row.bias_strength,
            "session_name":       row.session_name,
            "session_phase":      row.session_phase,
            "manipulation_window": row.manipulation_window,
            "expansion_window":   row.expansion_window,
            "btc_correlation":    row.btc_correlation,
            "btc_divergence":     row.btc_divergence,
            "btc_divergence_type": row.btc_divergence_type,
            "dominance_signal":   row.dominance_signal,
            "context_score":      row.context_score,
            "context_grade":      row.context_grade,
            "context_narrative":  row.context_narrative,
        }
    }


@router.get("/narrative")
async def get_narrative(db: AsyncSession = Depends(get_db)):
    """Latest market narrative (what/why/next)."""
    row = (await db.execute(
        select(SolMarketNarrative)
        .where(SolMarketNarrative.timeframe == TIMEFRAME)
        .order_by(SolMarketNarrative.timestamp.desc())
        .limit(1)
    )).scalars().first()

    if not row:
        return {"status": "no_data", "narrative": None}

    return {
        "status": "ok",
        "narrative": {
            "timestamp":           row.timestamp,
            "narrative_type":      row.narrative_type,
            "what_is_happening":   row.what_is_happening,
            "why_is_it_happening": row.why_is_it_happening,
            "what_is_likely_next": row.what_is_likely_next,
            "narrative_confidence": row.narrative_confidence,
            "narrative_strength":  row.narrative_strength,
            "recommended_bias":    row.recommended_bias,
            "recommended_action":  row.recommended_action,
            "full_narrative":      row.full_narrative,
        }
    }


@router.get("/confluence")
async def get_confluence(db: AsyncSession = Depends(get_db)):
    """Latest master confluence score."""
    row = (await db.execute(
        select(SolConfluenceScore)
        .where(SolConfluenceScore.timeframe == TIMEFRAME)
        .order_by(SolConfluenceScore.timestamp.desc())
        .limit(1)
    )).scalars().first()

    if not row:
        return {"status": "no_data", "confluence": None}

    return {
        "status": "ok",
        "confluence": {
            "timestamp":         row.timestamp,
            "direction":         row.direction,
            "phase_score":       row.phase_score,
            "context_score":     row.context_score,
            "narrative_score":   row.narrative_score,
            "structure_score":   row.structure_score,
            "liquidity_score":   row.liquidity_score,
            "orderflow_score":   row.orderflow_score,
            "volume_score":      row.volume_score,
            "derivatives_score": row.derivatives_score,
            "smc_score":         row.smc_score,
            "confluence_score":  row.confluence_score,
            "setup_quality":     row.setup_quality,
            "trade_verdict":     row.trade_verdict,
            "verdict_confidence": row.verdict_confidence,
            "verdict_basis":     row.verdict_basis,
            "strongest_tier":    row.strongest_tier,
            "weakest_tier":      row.weakest_tier,
            "blocking_tier":     row.blocking_tier,
        }
    }


@router.get("/trade-plans")
async def get_trade_plans(db: AsyncSession = Depends(get_db)):
    """Latest 3 frozen trade plans (AGGRESSIVE/BALANCED/CONSERVATIVE)."""
    rows = list((await db.execute(
        select(SolTradePlan)
        .where(SolTradePlan.timeframe == TIMEFRAME)
        .order_by(SolTradePlan.timestamp.desc(), SolTradePlan.id.desc())
        .limit(9)  # up to 3 directions × 3 plan types
    )).scalars().all())

    if not rows:
        return {"status": "no_data", "plans": []}

    plans = [
        {
            "id":                row.id,
            "timestamp":         row.timestamp,
            "plan_type":         row.plan_type,
            "direction":         row.direction,
            "entry_price":       row.entry_price,
            "entry_type":        row.entry_type,
            "stop_loss":         row.stop_loss,
            "stop_basis":        row.stop_basis,
            "tp1":               row.tp1,
            "tp1_basis":         row.tp1_basis,
            "tp2":               row.tp2,
            "tp2_basis":         row.tp2_basis,
            "tp3":               row.tp3,
            "tp3_basis":         row.tp3_basis,
            "risk_reward_tp1":   row.risk_reward_tp1,
            "risk_reward_tp2":   row.risk_reward_tp2,
            "risk_reward_tp3":   row.risk_reward_tp3,
            "retest_required":   row.retest_required,
            "retest_level":      row.retest_level,
            "retest_quality":    row.retest_quality,
            "plan_confidence":   row.plan_confidence,
            "plan_grade":        row.plan_grade,
            "invalidation_price": row.invalidation_price,
            "is_locked":         row.is_locked,
            "locked_at":         row.locked_at.isoformat() if row.locked_at else None,
            "plan_status":       row.plan_status,
        }
        for row in rows
    ]
    return {"status": "ok", "plans": plans}


@router.get("/liquidation")
async def get_liquidation(db: AsyncSession = Depends(get_db)):
    """Latest liquidation level estimates."""
    row = (await db.execute(
        select(SolLiquidationEstimate)
        .where(SolLiquidationEstimate.timeframe == TIMEFRAME)
        .order_by(SolLiquidationEstimate.timestamp.desc())
        .limit(1)
    )).scalars().first()

    if not row:
        return {"status": "no_data", "liquidation": None}

    return {
        "status": "ok",
        "liquidation": {
            "timestamp":              row.timestamp,
            "long_liq_level_1":       row.long_liq_level_1,
            "long_liq_level_2":       row.long_liq_level_2,
            "long_liq_level_3":       row.long_liq_level_3,
            "short_liq_level_1":      row.short_liq_level_1,
            "short_liq_level_2":      row.short_liq_level_2,
            "short_liq_level_3":      row.short_liq_level_3,
            "long_liq_risk":          row.long_liq_risk,
            "short_liq_risk":         row.short_liq_risk,
            "nearest_liq_side":       row.nearest_liq_side,
            "nearest_liq_price":      row.nearest_liq_price,
            "nearest_liq_distance":   row.nearest_liq_distance,
            "long_cascade_potential":  row.long_cascade_potential,
            "short_cascade_potential": row.short_cascade_potential,
            "estimated_leverage_avg": row.estimated_leverage_avg,
            "leverage_stress_level":  row.leverage_stress_level,
        }
    }


@router.get("/engine-health")
async def get_engine_health(db: AsyncSession = Depends(get_db)):
    """All engine health statuses."""
    rows = list((await db.execute(
        select(SolEngineHealth)
        .order_by(SolEngineHealth.tier.asc(), SolEngineHealth.engine_name.asc())
    )).scalars().all())

    engines = [
        {
            "engine_name":        row.engine_name,
            "tier":               row.tier,
            "health_status":      row.health_status,
            "last_heartbeat":     row.last_heartbeat.isoformat() if row.last_heartbeat else None,
            "bars_processed":     row.bars_processed,
            "error_count":        row.error_count,
            "consecutive_errors": row.consecutive_errors,
            "avg_processing_ms":  row.avg_processing_ms,
            "last_error":         row.last_error,
        }
        for row in rows
    ]
    overall = "HEALTHY" if all(e["health_status"] == "HEALTHY" for e in engines) else (
        "DEAD" if any(e["health_status"] == "DEAD" for e in engines) else "DEGRADED"
    )
    return {"status": "ok", "overall_health": overall, "engines": engines}


@router.get("/ai-rank")
async def get_ai_rank(db: AsyncSession = Depends(get_db)):
    """Latest AI opportunity rank."""
    row = (await db.execute(
        select(SolAIRank)
        .where(SolAIRank.timeframe == TIMEFRAME)
        .order_by(SolAIRank.timestamp.desc())
        .limit(1)
    )).scalars().first()

    if not row:
        return {"status": "no_data", "ai_rank": None}

    return {
        "status": "ok",
        "ai_rank": {
            "timestamp":              row.timestamp,
            "direction":              row.direction,
            "ai_rank_score":          row.ai_rank_score,
            "ai_rank_tier":           row.ai_rank_tier,
            "ai_confidence":          row.ai_confidence,
            "top_feature_1":          row.top_feature_1,
            "top_feature_1_value":    row.top_feature_1_value,
            "top_feature_2":          row.top_feature_2,
            "top_feature_2_value":    row.top_feature_2_value,
            "top_feature_3":          row.top_feature_3,
            "top_feature_3_value":    row.top_feature_3_value,
            "model_type":             row.model_type,
            "calibrated_probability": row.calibrated_probability,
            "ai_verdict":             row.ai_verdict,
            "ai_reasoning":           row.ai_reasoning,
        }
    }


@router.get("/orderflow")
async def get_orderflow(db: AsyncSession = Depends(get_db)):
    """Latest orderflow snapshot."""
    row = (await db.execute(
        select(SolOrderflowSnapshot)
        .where(SolOrderflowSnapshot.timeframe == TIMEFRAME)
        .order_by(SolOrderflowSnapshot.timestamp.desc())
        .limit(1)
    )).scalars().first()

    if not row:
        return {"status": "no_data", "orderflow": None}

    return {
        "status": "ok",
        "orderflow": {
            "timestamp":          row.timestamp,
            "cvd":                row.cvd,
            "cvd_slope":          row.cvd_slope,
            "cvd_divergence":     row.cvd_divergence,
            "delta":              row.delta,
            "delta_pct":          row.delta_pct,
            "who_is_aggressive":  row.who_is_aggressive,
            "who_is_trapped":     row.who_is_trapped,
            "absorption_detected": row.absorption_detected,
            "iceberg_detected":   row.iceberg_detected,
            "orderflow_signal":   row.orderflow_signal,
            "orderflow_score":    row.orderflow_score,
        }
    }


@router.get("/sweep-intelligence")
async def get_sweep_intelligence(db: AsyncSession = Depends(get_db)):
    """Latest Tier 4.5 sweep intelligence interpretation."""
    row = (await db.execute(
        select(SolSweepIntelligence)
        .where(SolSweepIntelligence.timeframe == TIMEFRAME)
        .order_by(SolSweepIntelligence.timestamp.desc())
        .limit(1)
    )).scalars().first()

    if not row:
        return {"status": "no_data", "sweep_intelligence": None}

    return {
        "status": "ok",
        "sweep_intelligence": {
            "timestamp":              row.timestamp,
            "timeframe":              row.timeframe,
            "sweep_type":             row.sweep_type,
            "sweep_class":            row.sweep_class,
            "sweep_intent":           row.sweep_intent,
            "intent_confidence":      row.intent_confidence,
            "acceptance_state":       row.acceptance_state,
            "acceptance_score":       row.acceptance_score,
            "sweep_quality_score":    row.sweep_quality_score,
            "trap_type":              row.trap_type,
            "trap_severity":          row.trap_severity,
            "psychological_pressure": row.psychological_pressure,
            "counter_thesis":         row.counter_thesis,
            "failure_probability":    row.failure_probability,
            "confidence_reduction":   row.confidence_reduction,
            "decision_impact":        row.decision_impact,
            "sweep_confidence":       row.sweep_confidence,
            "narrative_summary":      row.narrative_summary,
        }
    }
