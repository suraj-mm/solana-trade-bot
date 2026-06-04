"""
LEVEL 17: META LEARNING
BEYORA PHASE X REBUILD

Applies adaptive weight adjustments based on recent system performance.
Monitors which confluence factors have been predictive vs misleading
over the last N closed trades and adjusts confidence accordingly.

Instead of static fixed weights, this level asks:
  "Has OI been a reliable predictor over the last 20 trades?"
  "Has CVD been failing us in the current session?"

This is NOT a full ML retraining pipeline. It is a lightweight
performance attribution tracker that adjusts the confidence output
based on recent factor reliability.
"""
from __future__ import annotations
import logging
from typing import Dict, Any

from sqlalchemy import select, func
from sqlalchemy.orm import sessionmaker
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)

LOOKBACK_TRADES = 20  # recent trades to evaluate factor reliability


class Level17MetaLearning:
    def __init__(self, session_factory):
        self.session_factory = session_factory

    async def adapt(self, target_time, level_16_coach: Dict[str, Any]) -> Dict[str, Any]:
        """
        Computes a meta-learning confidence adjustment based on
        recent performance of each scoring factor.
        """
        try:
            # Load recent trade outcomes to measure factor reliability
            factor_reliability = await self._measure_factor_reliability(target_time)

            # Build an adjusted confidence based on which factors have been working
            base_conf = float(level_16_coach.get("confluence_score", 50))
            oi_reliable  = factor_reliability.get("oi_reliable", True)
            cvd_reliable = factor_reliability.get("cvd_reliable", True)
            vol_reliable = factor_reliability.get("vol_reliable", True)

            # Compute adjustment: each unreliable factor penalises overall confidence
            adjustment = 0.0
            unreliable_factors = []
            if not oi_reliable:
                adjustment -= 5.0
                unreliable_factors.append("OI")
            if not cvd_reliable:
                adjustment -= 5.0
                unreliable_factors.append("CVD")
            if not vol_reliable:
                adjustment -= 5.0
                unreliable_factors.append("VOL_EXPANSION")

            adjusted_confidence = max(0.0, min(100.0, base_conf + adjustment))

            logger.info(
                f"[L17 MetaLearning] BaseConf={base_conf:.1f} Adj={adjustment:.1f} "
                f"AdjConf={adjusted_confidence:.1f} Unreliable={unreliable_factors}"
            )

            return {
                **level_16_coach,
                "meta_adjusted_confidence": adjusted_confidence,
                "meta_factor_adjustment":   adjustment,
                "meta_unreliable_factors":  unreliable_factors,
                "meta_lookback_trades":     LOOKBACK_TRADES,
            }

        except Exception as e:
            logger.error(f"[L17 MetaLearning] Error: {e}", exc_info=True)
            return {
                **level_16_coach,
                "meta_adjusted_confidence": level_16_coach.get("confluence_score", 50),
                "meta_factor_adjustment": 0.0,
                "meta_unreliable_factors": [],
            }

    async def _measure_factor_reliability(self, target_time) -> Dict[str, bool]:
        """
        Queries recent closed trade outcomes from the database and checks
        if each factor (OI, CVD, VOL) was predictive in those trades.
        Returns reliability flags.
        """
        try:
            from database.models import SolFeatureStore
            ts_ms = int(target_time.timestamp() * 1000)

            async with self.session_factory() as session:
                stmt = (
                    select(SolFeatureStore)
                    .where(SolFeatureStore.timestamp < ts_ms)
                    .order_by(SolFeatureStore.timestamp.desc())
                    .limit(LOOKBACK_TRADES)
                )
                res = await session.execute(stmt)
                rows = res.scalars().all()

            if len(rows) < 5:
                # Not enough data — assume all reliable
                return {"oi_reliable": True, "cvd_reliable": True, "vol_reliable": True}

            oi_correct  = 0
            cvd_correct = 0
            vol_correct = 0
            total       = 0

            for r in rows:
                outcome = getattr(r, "trade_outcome", None)
                if outcome not in ("WIN", "LOSS"):
                    continue
                won = (outcome == "WIN")
                total += 1

                oi_trend  = getattr(r, "oi_trend", 0) or 0
                cvd_trend = getattr(r, "cvd_trend", 0) or 0
                rvol      = getattr(r, "rvol", 1.0) or 1.0

                # A factor is "correct" if it pointed in the winning direction
                if (oi_trend > 0) == won:
                    oi_correct += 1
                if (cvd_trend > 0) == won:
                    cvd_correct += 1
                if (rvol > 1.2) == won:
                    vol_correct += 1

            if total == 0:
                return {"oi_reliable": True, "cvd_reliable": True, "vol_reliable": True}

            return {
                "oi_reliable":  (oi_correct  / total) >= 0.55,
                "cvd_reliable": (cvd_correct / total) >= 0.55,
                "vol_reliable": (vol_correct / total) >= 0.55,
            }

        except Exception as e:
            logger.warning(f"[L17 MetaLearning] Could not measure reliability: {e}")
            return {"oi_reliable": True, "cvd_reliable": True, "vol_reliable": True}
