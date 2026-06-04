"""
Signal Context Engine.

Aggregates all market intelligence layers (Phase 1-3.2) into a unified context snapshot.
Acts as the single source of truth for the Trade Candidate and Scoring engines.
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from database.models import (
    SolSignalContext, SolFeatureStore, SolTrendState, SolSession,
    SolStructureConfluence, SolLiquiditySweep, SolFVG, SolOrderblock, SolOhlcv
)
from intelligence.validators import validate_signal_context_record
from utils.retry import async_retry

logger = logging.getLogger(__name__)


class SignalContextEngine:
    """
    Constructs a unified, normalized market context at every minute boundary.
    """

    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory

    async def process_latest(self, timestamp: datetime, timeframe: str = "1m", phase_ctx=None, **kwargs) -> None:
        """
        Gathers latest states from all downstream engines and merges them into `sol_signal_context`.
        """
        ts_ms = int(timestamp.timestamp() * 1000)

        async with self.session_factory() as session:
            # 1. Ensure we have a candle for this timestamp
            stmt_candle = select(SolOhlcv).where(SolOhlcv.timeframe == timeframe, SolOhlcv.timestamp == ts_ms).limit(1)
            candle = (await session.execute(stmt_candle)).scalars().first()
            if not candle:
                return

            # 2. Gather Phase 2 context
            stmt_fs = select(SolFeatureStore).where(SolFeatureStore.timestamp == ts_ms).limit(1)
            fs = (await session.execute(stmt_fs)).scalars().first()
            
            stmt_session = select(SolSession).where(SolSession.timestamp == ts_ms).limit(1)
            sess = (await session.execute(stmt_session)).scalars().first()

            # 3. Gather Phase 3.2 Context
            stmt_trend = select(SolTrendState).where(SolTrendState.timeframe == timeframe, SolTrendState.timestamp == ts_ms).limit(1)
            trend = (await session.execute(stmt_trend)).scalars().first()

            stmt_conf = select(SolStructureConfluence).where(SolStructureConfluence.timeframe == timeframe, SolStructureConfluence.timestamp == ts_ms).limit(1)
            conf = (await session.execute(stmt_conf)).scalars().first()

            # 4. Gather most recent structural markers (within last 30 minutes)
            lookback = ts_ms - (30 * 60 * 1000)
            
            stmt_sweep = select(SolLiquiditySweep).where(SolLiquiditySweep.timeframe == timeframe, SolLiquiditySweep.timestamp >= lookback).order_by(SolLiquiditySweep.timestamp.desc()).limit(1)
            recent_sweep = (await session.execute(stmt_sweep)).scalars().first()

            stmt_fvg = select(SolFVG).where(SolFVG.timeframe == timeframe, SolFVG.timestamp >= lookback, SolFVG.mitigation_state != "FULLY_MITIGATED").order_by(SolFVG.timestamp.desc()).limit(1)
            recent_fvg = (await session.execute(stmt_fvg)).scalars().first()

            stmt_ob = select(SolOrderblock).where(SolOrderblock.timeframe == timeframe, SolOrderblock.timestamp >= lookback, SolOrderblock.mitigation_state.in_(["FRESH", "PARTIAL"])).order_by(SolOrderblock.timestamp.desc()).limit(1)
            recent_ob = (await session.execute(stmt_ob)).scalars().first()

            # Normalize values
            market_regime = fs.market_regime if fs else "UNKNOWN"
            cvd_alignment = False
            oi_strength = 0.0
            vwap_relationship = "UNKNOWN"

            if fs:
                cvd = fs.cvd or 0.0
                if trend and trend.trend_state in ("STRONG_BULLISH", "WEAK_BULLISH"):
                    cvd_alignment = cvd > 0
                elif trend and trend.trend_state in ("STRONG_BEARISH", "WEAK_BEARISH"):
                    cvd_alignment = cvd < 0
                
                # Normalize OI delta to a 0-1 scale relative to historical extremes (stubbed here)
                oi_delta = fs.oi_delta or 0.0
                oi_strength = min(abs(oi_delta) / 1000000.0, 1.0) # arbitrary scaling factor for example

                if candle.close > (fs.vwap or float('inf')):
                    vwap_relationship = "ABOVE_VWAP"
                elif candle.close < (fs.vwap or 0.0):
                    vwap_relationship = "BELOW_VWAP"

            liquidity_ctx = recent_sweep.sweep_type if recent_sweep else "NONE"
            fvg_quality = 1.0 if (recent_fvg and recent_fvg.quality_score == "HIGH") else (0.5 if recent_fvg else 0.0)
            ob_ctx = recent_ob.ob_type if recent_ob else "NONE"

            # ── Phase 1.1: Inject PhaseContext into signal context ──────────
            from intelligence.market_phase.phase_context import PhaseContext, NULL_PHASE_CONTEXT
            ctx = phase_ctx if isinstance(phase_ctx, PhaseContext) else NULL_PHASE_CONTEXT

            record_data = {
                "timestamp": ts_ms,
                "timeframe": timeframe,
                "trend_state": trend.trend_state if trend else "UNKNOWN",
                "market_regime": market_regime,
                "session_name": sess.session_name if sess else "UNKNOWN",
                "oi_strength": oi_strength,
                "cvd_alignment": cvd_alignment,
                "fvg_quality": fvg_quality,
                "liquidity_context": liquidity_ctx,
                "orderblock_context": ob_ctx,
                "vwap_relationship": vwap_relationship,
                "context_confidence": conf.confidence_score if conf else 0.0,
                # Phase 1.1 fields
                "market_phase":          ctx.phase,
                "phase_confidence":      ctx.phase_confidence,
                "phase_strength":        ctx.phase_strength,
                "sub_phase":             ctx.sub_phase,
                "accumulation_score":    ctx.accumulation_score,
                "distribution_score":    ctx.distribution_score,
                "manipulation_detected": ctx.manipulation_detected,
                "manipulation_type":     ctx.manipulation_type,
                "composite_bias":        ctx.operator_bias,
                "expansion_probability": ctx.expansion_probability,
                "phase_narrative":       ctx.narrative,
            }

            validate_signal_context_record(record_data)
            await self._persist_record(record_data)

    @async_retry(retries=3, delay=1.0)
    async def _persist_record(self, data: dict[str, Any]) -> None:
        async with self.session_factory() as session:
            record = SolSignalContext(
                timestamp=data["timestamp"],
                timeframe=data["timeframe"],
                trend_state=data["trend_state"],
                market_regime=data["market_regime"],
                session_name=data["session_name"],
                oi_strength=data["oi_strength"],
                cvd_alignment=data["cvd_alignment"],
                fvg_quality=data["fvg_quality"],
                liquidity_context=data["liquidity_context"],
                orderblock_context=data["orderblock_context"],
                vwap_relationship=data["vwap_relationship"],
                context_confidence=data["context_confidence"],
                created_at=datetime.utcnow()
            )
            # Phase 1.1 fields (nullable — backward compatible)
            if data.get("market_phase") and hasattr(record, "market_phase"):
                record.market_phase          = data.get("market_phase")
                record.phase_confidence      = data.get("phase_confidence")
                record.phase_strength        = data.get("phase_strength")
                record.sub_phase             = data.get("sub_phase")
                record.accumulation_score    = data.get("accumulation_score")
                record.distribution_score    = data.get("distribution_score")
                record.manipulation_detected = data.get("manipulation_detected")
                record.manipulation_type     = data.get("manipulation_type")
                record.composite_bias        = data.get("composite_bias")
                record.expansion_probability = data.get("expansion_probability")
                record.phase_narrative       = data.get("phase_narrative")
            await session.merge(record)
            await session.commit()
