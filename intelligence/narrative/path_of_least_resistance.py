"""
Path of Least Resistance Engine — Tier 2.7
============================================
BEYORA EVOLUTION: Narrative-First Decision Architecture

Core Question: Which direction is easier for price?

This engine estimates the directional pressure on price BEFORE any setup
is evaluated. If the path of least resistance strongly opposes a setup,
the setup is rejected upstream.

Professional Logic:
  A trade going WITH the path of least resistance has:
    - Liquidity pulling price in that direction
    - Orderflow aligned
    - Structure broken in that direction
    - OI/Funding supporting continuation

  A trade AGAINST the path needs extraordinary confluence to be valid.

Inputs:
  - Narrative state (trending up/down/accumulating/distributing)
  - Liquidity pools (where is price drawn?)
  - Orderflow snapshot (who is aggressive?)
  - Structure (BOS, trend state)
  - Open Interest
  - Funding
  - Volume Profile (above/below POC?)

Output:
  PathSnapshot with:
    - upside_probability:    0–100
    - downside_probability:  0–100 (sums to 100)
    - directional_pressure:  -100 (full down) to +100 (full up)
    - easier_direction:      UP | DOWN | NEUTRAL
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.ext.asyncio import AsyncSession

from database.models import (
    SolFeatureStore, SolOhlcv, SolLiquidityPool,
    SolTrendState, SolPathState,
)
from intelligence.narrative.narrative_context import (
    NarrativeContext, NULL_NARRATIVE_CONTEXT,
    NS_TRENDING_UP, NS_TRENDING_DOWN, NS_ACCUMULATING, NS_DISTRIBUTING,
)
from intelligence.narrative.participant_engine import (
    ParticipantSnapshot, NULL_PARTICIPANT_SNAPSHOT,
)
from utils.retry import async_retry

logger = logging.getLogger(__name__)

LOOKBACK = 20


@dataclass(frozen=True)
class PathSnapshot:
    """Immutable path of least resistance assessment."""

    upside_probability:   float = 50.0   # 0–100
    downside_probability: float = 50.0   # 0–100 (upside + downside = 100)

    # Composite directional pressure
    # +100 = strongly upside, -100 = strongly downside, 0 = neutral
    directional_pressure: float = 0.0

    # Component biases (audit trail)
    liquidity_bias:  str = "BALANCED"   # ABOVE_PRICE | BELOW_PRICE | BALANCED
    structure_bias:  str = "NEUTRAL"    # BULLISH | BEARISH | NEUTRAL
    orderflow_bias:  str = "NEUTRAL"    # BUY | SELL | NEUTRAL
    oi_bias:         str = "NEUTRAL"    # LONG_HEAVY | SHORT_HEAVY | NEUTRAL
    funding_bias:    str = "NEUTRAL"    # POSITIVE | NEGATIVE | NEUTRAL
    volume_bias:     str = "AT_POC"     # ABOVE_POC | BELOW_POC | AT_POC

    # Verdict
    easier_direction: str   = "NEUTRAL"  # UP | DOWN | NEUTRAL
    path_confidence:  float = 0.0        # 0–100

    # Narrative
    path_summary: str = "No directional pressure detected."

    def opposes_direction(self, direction: str, threshold: float = 40.0) -> bool:
        """True when the path strongly opposes the given trade direction."""
        if direction == "LONG"  and self.directional_pressure < -threshold: return True
        if direction == "SHORT" and self.directional_pressure > threshold:   return True
        return False

    def to_db_dict(self) -> dict:
        return {
            "upside_probability":   self.upside_probability,
            "downside_probability": self.downside_probability,
            "directional_pressure": self.directional_pressure,
            "liquidity_bias":       self.liquidity_bias,
            "structure_bias":       self.structure_bias,
            "orderflow_bias":       self.orderflow_bias,
            "oi_bias":              self.oi_bias,
            "funding_bias":         self.funding_bias,
            "volume_bias":          self.volume_bias,
            "easier_direction":     self.easier_direction,
            "path_confidence":      self.path_confidence,
            "path_summary":         self.path_summary,
        }


NULL_PATH_SNAPSHOT = PathSnapshot()


class PathOfLeastResistanceEngine:
    """
    Tier 2.7: Estimates which direction price will move most easily.

    Uses a weighted scoring system across 6 market dimensions.
    Each dimension contributes ±pts toward upside or downside pressure.
    """

    # Component weights (must sum to 100)
    WEIGHTS = {
        "narrative":   25,  # Strongest single signal — the market story
        "participant": 20,  # Who is being forced out?
        "structure":   20,  # Where has structure broken?
        "liquidity":   15,  # Where is price drawn to?
        "orderflow":   10,  # Who is aggressive right now?
        "funding":     10,  # Who is paying — who is overleveraged?
    }

    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory

    async def process_latest(
        self,
        timestamp: datetime,
        timeframe: str = "15m",
        narrative_ctx: Optional[NarrativeContext] = None,
        participant_snap: Optional[ParticipantSnapshot] = None,
        orderflow_snap=None,
        **kwargs,
    ) -> PathSnapshot:
        ts_ms = int(timestamp.timestamp() * 1000)
        narr  = narrative_ctx    or NULL_NARRATIVE_CONTEXT
        part  = participant_snap or NULL_PARTICIPANT_SNAPSHOT

        try:
            async with self.session_factory() as session:
                # Fetch OHLCV
                ohlcv_rows = list((await session.execute(
                    select(SolOhlcv)
                    .where(SolOhlcv.timeframe == timeframe, SolOhlcv.timestamp <= ts_ms)
                    .order_by(SolOhlcv.timestamp.desc())
                    .limit(LOOKBACK)
                )).scalars().all())
                ohlcv_rows.reverse()

                # Fetch feature store
                fs_rows = list((await session.execute(
                    select(SolFeatureStore)
                    .where(SolFeatureStore.timestamp <= ts_ms)
                    .order_by(SolFeatureStore.timestamp.desc())
                    .limit(LOOKBACK)
                )).scalars().all())

                # Fetch trend state
                trend = (await session.execute(
                    select(SolTrendState)
                    .where(SolTrendState.timeframe == timeframe,
                           SolTrendState.timestamp <= ts_ms)
                    .order_by(SolTrendState.timestamp.desc())
                    .limit(1)
                )).scalars().first()

                # Fetch liquidity pools
                current_price = ohlcv_rows[-1].close if ohlcv_rows else 0.0
                if current_price > 0:
                    above_pools = list((await session.execute(
                        select(SolLiquidityPool)
                        .where(
                            SolLiquidityPool.timeframe == timeframe,
                            SolLiquidityPool.swept == False,
                            SolLiquidityPool.price_level > current_price,
                        )
                        .order_by(SolLiquidityPool.price_level.asc())
                        .limit(3)
                    )).scalars().all())

                    below_pools = list((await session.execute(
                        select(SolLiquidityPool)
                        .where(
                            SolLiquidityPool.timeframe == timeframe,
                            SolLiquidityPool.swept == False,
                            SolLiquidityPool.price_level < current_price,
                        )
                        .order_by(SolLiquidityPool.price_level.desc())
                        .limit(3)
                    )).scalars().all())
                else:
                    above_pools = below_pools = []

            # ── SCORE each dimension: positive = upside, negative = downside ─

            pressure_score = 0.0   # raw weighted sum

            # 1. NARRATIVE (±25 pts)
            w = self.WEIGHTS["narrative"]
            if narr.narrative_state == NS_TRENDING_UP:
                pressure_score += w
            elif narr.narrative_state == NS_TRENDING_DOWN:
                pressure_score -= w
            elif narr.narrative_state == NS_ACCUMULATING:
                pressure_score += w * 0.4   # slight upside bias
            elif narr.narrative_state == NS_DISTRIBUTING:
                pressure_score -= w * 0.4   # slight downside bias

            # 2. PARTICIPANT (±20 pts)
            w = self.WEIGHTS["participant"]
            if part.participant_state == "LONGS_TRAPPED":
                # Trapped longs → forced selling → downside pressure
                pressure_score -= w * (part.trap_strength_score / 100)
            elif part.participant_state == "SHORTS_TRAPPED":
                # Trapped shorts → short squeeze → upside pressure
                pressure_score += w * (part.trap_strength_score / 100)
            elif part.participant_state == "BOTH_TRAPPED":
                # Both trapped = volatile but no clear direction
                pass  # neutral

            # 3. STRUCTURE (±20 pts)
            w = self.WEIGHTS["structure"]
            structure_bias = "NEUTRAL"
            if trend and hasattr(trend, "trend_state"):
                ts = trend.trend_state or ""
                if "STRONG_BULL" in ts or "BULLISH" in ts:
                    pressure_score += w
                    structure_bias = "BULLISH"
                elif "STRONG_BEAR" in ts or "BEARISH" in ts:
                    pressure_score -= w
                    structure_bias = "BEARISH"

            # 4. LIQUIDITY (±15 pts)
            w = self.WEIGHTS["liquidity"]
            liquidity_bias = "BALANCED"
            if above_pools and below_pools:
                # Nearest pool determines pull
                nearest_above = above_pools[0].price_level if above_pools else float('inf')
                nearest_below = below_pools[0].price_level if below_pools else 0.0
                dist_up   = nearest_above - current_price
                dist_down = current_price - nearest_below
                if dist_up < dist_down * 0.7:
                    pressure_score += w     # more liquid pools above = upside pull
                    liquidity_bias  = "ABOVE_PRICE"
                elif dist_down < dist_up * 0.7:
                    pressure_score -= w
                    liquidity_bias  = "BELOW_PRICE"
            elif above_pools and not below_pools:
                pressure_score += w
                liquidity_bias  = "ABOVE_PRICE"
            elif below_pools and not above_pools:
                pressure_score -= w
                liquidity_bias  = "BELOW_PRICE"

            # 5. ORDERFLOW (±10 pts)
            w = self.WEIGHTS["orderflow"]
            orderflow_bias = "NEUTRAL"
            if orderflow_snap and hasattr(orderflow_snap, "orderflow_signal"):
                sig = orderflow_snap.orderflow_signal
                if sig in ("STRONG_BUY", "BUY"):
                    pressure_score += w if sig == "STRONG_BUY" else w * 0.6
                    orderflow_bias  = "BUY"
                elif sig in ("STRONG_SELL", "SELL"):
                    pressure_score -= w if sig == "STRONG_SELL" else w * 0.6
                    orderflow_bias  = "SELL"

            # 6. FUNDING (±10 pts)
            w = self.WEIGHTS["funding"]
            funding_bias = "NEUTRAL"
            funding_rate = 0.0
            if fs_rows:
                funding_rate = fs_rows[0].funding or 0.0
            if funding_rate > 0.0003:
                # Positive funding → longs paying shorts → downside when reversal comes
                pressure_score -= w * 0.5
                funding_bias    = "POSITIVE"
            elif funding_rate < -0.0003:
                pressure_score += w * 0.5
                funding_bias    = "NEGATIVE"

            # ── Clamp and convert to probabilities ────────────────────────────
            pressure_score = max(-100.0, min(100.0, pressure_score))

            # Convert pressure (-100 to +100) → probabilities summing to 100
            upside_prob   = round(50.0 + pressure_score * 0.5, 1)
            downside_prob = round(100.0 - upside_prob, 1)
            upside_prob   = max(5.0, min(95.0, upside_prob))
            downside_prob = max(5.0, min(95.0, downside_prob))
            downside_prob = round(100.0 - upside_prob, 1)

            # Easier direction
            if pressure_score > 15:
                easier_direction = "UP"
            elif pressure_score < -15:
                easier_direction = "DOWN"
            else:
                easier_direction = "NEUTRAL"

            path_confidence = min(100.0, abs(pressure_score))

            summary = (
                f"Path of least resistance is {easier_direction}. "
                f"Upside: {upside_prob:.0f}% | Downside: {downside_prob:.0f}%. "
                f"Pressure: {pressure_score:+.0f}/100. "
                f"Drivers: Narrative={narr.narrative_state}, "
                f"Participants={part.participant_state}, "
                f"Structure={structure_bias}, Liquidity={liquidity_bias}."
            )

            # Volume bias (informational from feature store)
            volume_bias = "AT_POC"  # default — would need VP data for full calc

            snap = PathSnapshot(
                upside_probability   = upside_prob,
                downside_probability = downside_prob,
                directional_pressure = round(pressure_score, 1),
                liquidity_bias       = liquidity_bias,
                structure_bias       = structure_bias,
                orderflow_bias       = orderflow_bias,
                oi_bias              = "NEUTRAL",   # derived from participant
                funding_bias         = funding_bias,
                volume_bias          = volume_bias,
                easier_direction     = easier_direction,
                path_confidence      = round(path_confidence, 1),
                path_summary         = summary,
            )

            await self._persist(ts_ms, timeframe, snap)
            logger.info(
                f"[Path] direction={easier_direction} pressure={pressure_score:+.0f} "
                f"up={upside_prob:.0f}% down={downside_prob:.0f}%"
            )
            return snap

        except Exception as exc:
            logger.error(f"[PathEngine] Failed: {exc}", exc_info=True)
            return NULL_PATH_SNAPSHOT

    @async_retry(retries=3, delay=1.0)
    async def _persist(self, ts_ms: int, timeframe: str, snap: PathSnapshot) -> None:
        async with self.session_factory() as session:
            rec = SolPathState(
                timestamp  = ts_ms,
                timeframe  = timeframe,
                created_at = datetime.now(timezone.utc),
                **snap.to_db_dict(),
            )
            await session.merge(rec)
            await session.commit()
