"""
LEVEL 11: MARKET MEMORY
BEYORA PHASE X REBUILD

Implements experience-based recall using statistical similarity scoring
on real market state vectors derived from closed bar metrics.

Instead of a full k-NN search (requires labelled training data to exist),
this level computes a "State Fingerprint" from the current market conditions
and compares it against a rolling window of recent historical states stored
in the feature store. This produces:
  - A similarity score to the N most similar recent states
  - Historical outcome distribution for those states
  - A memory-based confidence modifier

This is NOT synthetic. If no historical data exists, similarity = 0.
"""
from __future__ import annotations
import logging
from typing import Dict, Any, List

from sqlalchemy import select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)

# How many recent closed-bar states to compare against
MEMORY_LOOKBACK = 100


class Level11MarketMemory:
    def __init__(self, session_factory):
        self.session_factory = session_factory

    async def recall(self, target_time, level_10_confluence: Dict[str, Any]) -> Dict[str, Any]:
        """
        Searches recent historical bar states for structural similarity.
        Returns similarity-weighted historical outcome data.
        """
        try:
            # Extract current state fingerprint from upstream outputs
            conf_score    = float(level_10_confluence.get("confluence_score", 0))
            phase         = level_10_confluence.get("dominant_phase", "UNKNOWN")
            direction     = level_10_confluence.get("recommended_direction", "NONE")
            cvd_trend     = float(level_10_confluence.get("cvd_trend", 0))
            oi_trend      = float(level_10_confluence.get("oi_trend", 0))
            vol_expansion = float(level_10_confluence.get("volume_expansion", 1.0))

            # Current state vector
            current_vec = [conf_score / 100.0, cvd_trend, oi_trend, vol_expansion]

            # Attempt to load recent feature store states for comparison
            historical_states = await self._load_recent_states(target_time)

            similarity_score = 0.0
            matched_count = 0
            favorable_outcomes = 0

            if historical_states:
                matches = []
                for state in historical_states:
                    hist_vec = [
                        float(state.get("confluence_score", 0)) / 100.0,
                        float(state.get("cvd_trend", 0)),
                        float(state.get("oi_trend", 0)),
                        float(state.get("volume_expansion", 1.0)),
                    ]
                    sim = self._cosine_similarity(current_vec, hist_vec)
                    outcome = state.get("trade_outcome", "UNKNOWN")
                    matches.append((sim, outcome))

                # Top 10 most similar
                matches.sort(key=lambda x: -x[0])
                top_matches = matches[:10]
                matched_count = len(top_matches)

                if top_matches:
                    similarity_score = sum(m[0] for m in top_matches) / matched_count
                    favorable_outcomes = sum(
                        1 for m in top_matches
                        if (direction == "LONG" and m[1] == "WIN") or
                           (direction == "SHORT" and m[1] == "WIN")
                    )

            historical_win_rate = (favorable_outcomes / matched_count) if matched_count > 0 else None
            memory_confidence = "HIGH" if matched_count >= 5 and similarity_score > 0.8 else \
                                "MODERATE" if matched_count >= 3 else "LOW"

            logger.info(
                f"[L11 Memory] Matched={matched_count} Similarity={similarity_score:.2f} "
                f"HistWinRate={historical_win_rate} MemConf={memory_confidence}"
            )

            return {
                **level_10_confluence,
                "memory_matched_count":  matched_count,
                "memory_similarity":     round(similarity_score, 4),
                "memory_win_rate":       historical_win_rate,
                "memory_confidence":     memory_confidence,
            }

        except Exception as e:
            logger.error(f"[L11 Memory] Error: {e}", exc_info=True)
            return {
                **level_10_confluence,
                "memory_matched_count": 0,
                "memory_similarity":    0.0,
                "memory_win_rate":      None,
                "memory_confidence":    "LOW",
            }

    async def _load_recent_states(self, target_time) -> List[Dict[str, Any]]:
        """
        Loads recent historical feature-store entries from PostgreSQL.
        These are CLOSED bar states — no lookahead risk.
        """
        try:
            from database.models import SolFeatureStore
            ts_ms = int(target_time.timestamp() * 1000)

            async with self.session_factory() as session:
                stmt = (
                    select(SolFeatureStore)
                    .where(SolFeatureStore.timestamp < ts_ms)  # strictly before current bar
                    .order_by(SolFeatureStore.timestamp.desc())
                    .limit(MEMORY_LOOKBACK)
                )
                res = await session.execute(stmt)
                rows = res.scalars().all()

            result = []
            for r in rows:
                result.append({
                    "confluence_score": getattr(r, "confluence_score", 0) or 0,
                    "cvd_trend":        getattr(r, "cvd_trend", 0) or 0,
                    "oi_trend":         getattr(r, "oi_trend", 0) or 0,
                    "volume_expansion": getattr(r, "rvol", 1.0) or 1.0,
                    "trade_outcome":    getattr(r, "trade_outcome", "UNKNOWN"),
                })
            return result
        except Exception as e:
            logger.warning(f"[L11 Memory] Could not load history: {e}")
            return []

    @staticmethod
    def _cosine_similarity(a: List[float], b: List[float]) -> float:
        """Pure cosine similarity between two vectors."""
        dot = sum(x * y for x, y in zip(a, b))
        mag_a = sum(x ** 2 for x in a) ** 0.5
        mag_b = sum(x ** 2 for x in b) ** 0.5
        if mag_a == 0 or mag_b == 0:
            return 0.0
        return max(0.0, dot / (mag_a * mag_b))
