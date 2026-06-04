"""
Participant Engine — Tier 2.6
==============================
BEYORA EVOLUTION: Narrative-First Decision Architecture

Core Question: Who is trapped?

Markets move because participants become trapped. This engine classifies
which side of the market is holding losing positions and is therefore
vulnerable to being forced out — creating the directional fuel.

Inputs:
  - Funding rate (who is paying / who is overleveraged)
  - Open Interest (is money flowing in or out?)
  - Liquidation estimates (who is at risk?)
  - CVD (who has been aggressively buying/selling?)
  - Structure (is price above or below recent range?)
  - Liquidity sweeps (who got stop-hunted?)
  - Price velocity (how fast is price moving? — fast moves trap more)

Output:
  ParticipantSnapshot with:
    - participant_state: LONGS_TRAPPED | SHORTS_TRAPPED | BOTH_TRAPPED | NOBODY_TRAPPED
    - trap_strength_score: 0–100

This becomes a PRIMARY input into trade direction decisions.
No execution engine may determine direction — only this engine can.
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
    SolFeatureStore, SolOhlcv, SolFunding,
    SolLiquidityPool, SolLiquidationEstimate, SolParticipantState,
)
from utils.retry import async_retry

logger = logging.getLogger(__name__)

LOOKBACK = 20    # bars for recent range
FUNDING_EXTREME = 0.0005  # 0.05% — extreme funding threshold


@dataclass(frozen=True)
class ParticipantSnapshot:
    """Immutable participant state produced by ParticipantEngine."""

    # Primary classification
    participant_state:   str   = "NOBODY_TRAPPED"  # LONGS_TRAPPED | SHORTS_TRAPPED | BOTH_TRAPPED | NOBODY_TRAPPED
    trap_strength_score: float = 0.0               # 0–100

    # Sub-signals (audit trail)
    funding_signal:      str   = "NEUTRAL"    # LONG_HEAVY | SHORT_HEAVY | NEUTRAL
    oi_signal:           str   = "NEUTRAL"    # EXPANDING | CONTRACTING | NEUTRAL
    liquidation_signal:  str   = "LOW_RISK"   # LONG_RISK | SHORT_RISK | LOW_RISK
    cvd_signal:          str   = "BALANCED"   # BUY_DOMINATED | SELL_DOMINATED | BALANCED
    sweep_signal:        str   = "NONE"       # BSL_SWEPT | SSL_SWEPT | NONE
    velocity_signal:     str   = "SLOW"       # FAST_UP | FAST_DOWN | SLOW

    # Narrative
    participant_summary: str   = "No participant trap detected."

    def is_longs_trapped(self) -> bool:
        return self.participant_state in ("LONGS_TRAPPED", "BOTH_TRAPPED")

    def is_shorts_trapped(self) -> bool:
        return self.participant_state in ("SHORTS_TRAPPED", "BOTH_TRAPPED")

    def to_db_dict(self) -> dict:
        return {
            "participant_state":   self.participant_state,
            "trap_strength_score": self.trap_strength_score,
            "funding_signal":      self.funding_signal,
            "oi_signal":           self.oi_signal,
            "liquidation_signal":  self.liquidation_signal,
            "cvd_signal":          self.cvd_signal,
            "sweep_signal":        self.sweep_signal,
            "velocity_signal":     self.velocity_signal,
            "participant_summary": self.participant_summary,
        }


NULL_PARTICIPANT_SNAPSHOT = ParticipantSnapshot()


class ParticipantEngine:
    """
    Tier 2.6: Identifies which market participants are trapped.

    Trap = participants holding positions against the structural flow,
    vulnerable to forced exits (stop-outs, liquidations, margin calls).
    """

    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory

    async def process_latest(
        self,
        timestamp: datetime,
        timeframe: str = "15m",
        narrative_ctx=None,
        phase_ctx=None,
        **kwargs,
    ) -> ParticipantSnapshot:
        ts_ms = int(timestamp.timestamp() * 1000)
        try:
            async with self.session_factory() as session:
                # ── Fetch OHLCV (price structure + velocity) ─────────────────
                ohlcv_rows = list((await session.execute(
                    select(SolOhlcv)
                    .where(SolOhlcv.timeframe == timeframe, SolOhlcv.timestamp <= ts_ms)
                    .order_by(SolOhlcv.timestamp.desc())
                    .limit(LOOKBACK)
                )).scalars().all())
                ohlcv_rows.reverse()

                # ── Fetch feature store (CVD, OI, funding) ───────────────────
                fs_rows = list((await session.execute(
                    select(SolFeatureStore)
                    .where(SolFeatureStore.timestamp <= ts_ms)
                    .order_by(SolFeatureStore.timestamp.desc())
                    .limit(LOOKBACK)
                )).scalars().all())
                fs_rows.reverse()

                # ── Fetch latest funding ──────────────────────────────────────
                funding_row = (await session.execute(
                    select(SolFunding)
                    .where(SolFunding.timestamp <= ts_ms)
                    .order_by(SolFunding.timestamp.desc())
                    .limit(1)
                )).scalars().first()

                # ── Fetch recent liquidity sweeps ─────────────────────────────
                liq_pool = (await session.execute(
                    select(SolLiquidityPool)
                    .where(
                        SolLiquidityPool.timeframe == timeframe,
                        SolLiquidityPool.swept == True,
                        SolLiquidityPool.timestamp >= ts_ms - 4 * 3600 * 1000,  # last 4h
                    )
                    .order_by(SolLiquidityPool.timestamp.desc())
                    .limit(3)
                )).scalars().all()

            if len(ohlcv_rows) < 5:
                return NULL_PARTICIPANT_SNAPSHOT

            closes = [r.close for r in ohlcv_rows]
            highs  = [r.high  for r in ohlcv_rows]
            lows   = [r.low   for r in ohlcv_rows]

            # ── 1. FUNDING SIGNAL ─────────────────────────────────────────────
            funding_rate = funding_row.funding_rate if funding_row else 0.0
            if funding_rate > FUNDING_EXTREME:
                funding_signal = "LONG_HEAVY"    # longs paying too much → vulnerable
            elif funding_rate < -FUNDING_EXTREME:
                funding_signal = "SHORT_HEAVY"   # shorts paying too much → vulnerable
            else:
                funding_signal = "NEUTRAL"

            # ── 2. OI SIGNAL ──────────────────────────────────────────────────
            oi_vals = [r.open_interest for r in fs_rows if r.open_interest]
            if len(oi_vals) >= 5:
                oi_change = (oi_vals[-1] - oi_vals[-5]) / (abs(oi_vals[-5]) + 1e-6)
                if oi_change > 0.02:
                    oi_signal = "EXPANDING"     # new money coming in
                elif oi_change < -0.02:
                    oi_signal = "CONTRACTING"   # positions being closed
                else:
                    oi_signal = "NEUTRAL"
            else:
                oi_signal = "NEUTRAL"

            # ── 3. LIQUIDATION SIGNAL ─────────────────────────────────────────
            # Proxy: price velocity + distance from recent range
            recent_high = max(highs[-10:]) if len(highs) >= 10 else highs[-1]
            recent_low  = min(lows[-10:])  if len(lows) >= 10  else lows[-1]
            current     = closes[-1]
            rng         = recent_high - recent_low if recent_high != recent_low else 1.0

            pct_from_low  = (current - recent_low)  / rng  # 0 = at low, 1 = at high
            pct_from_high = (recent_high - current)  / rng

            if pct_from_low < 0.15:    # price near recent lows → longs at risk
                liquidation_signal = "LONG_RISK"
            elif pct_from_high < 0.15: # price near recent highs → shorts at risk
                liquidation_signal = "SHORT_RISK"
            else:
                liquidation_signal = "LOW_RISK"

            # ── 4. CVD SIGNAL ─────────────────────────────────────────────────
            cvd_vals = [r.cvd for r in fs_rows if r.cvd is not None]
            if len(cvd_vals) >= 5:
                cvd_slope = cvd_vals[-1] - cvd_vals[-5]
                if cvd_slope > 0:
                    cvd_signal = "BUY_DOMINATED"
                elif cvd_slope < 0:
                    cvd_signal = "SELL_DOMINATED"
                else:
                    cvd_signal = "BALANCED"
            else:
                cvd_signal = "BALANCED"

            # ── 5. SWEEP SIGNAL ───────────────────────────────────────────────
            sweep_signal = "NONE"
            if liq_pool:
                # Most recent sweep type
                pool = liq_pool[0]
                if hasattr(pool, "pool_type"):
                    if "BSL" in (pool.pool_type or "") or "EQH" in (pool.pool_type or ""):
                        sweep_signal = "BSL_SWEPT"   # buy-side swept → bearish setup
                    elif "SSL" in (pool.pool_type or "") or "EQL" in (pool.pool_type or ""):
                        sweep_signal = "SSL_SWEPT"   # sell-side swept → bullish setup

            # ── 6. VELOCITY SIGNAL ────────────────────────────────────────────
            if len(closes) >= 5:
                move_pct = abs(closes[-1] - closes[-5]) / (closes[-5] + 1e-6) * 100
                price_dir = closes[-1] - closes[-5]
                if move_pct > 1.5:
                    velocity_signal = "FAST_UP" if price_dir > 0 else "FAST_DOWN"
                else:
                    velocity_signal = "SLOW"
            else:
                velocity_signal = "SLOW"

            # ── COMPOSITE TRAP CLASSIFICATION ────────────────────────────────
            long_trap_score  = 0.0
            short_trap_score = 0.0

            # Funding weight (25 pts)
            if funding_signal == "LONG_HEAVY":  long_trap_score  += 25
            if funding_signal == "SHORT_HEAVY": short_trap_score += 25

            # Liquidation weight (25 pts)
            if liquidation_signal == "LONG_RISK":  long_trap_score  += 25
            if liquidation_signal == "SHORT_RISK": short_trap_score += 25

            # CVD weight (20 pts) — divergence with price = trap
            if cvd_signal == "SELL_DOMINATED" and velocity_signal == "FAST_UP":
                long_trap_score += 20   # Price up but selling = longs trapped at top
            if cvd_signal == "BUY_DOMINATED" and velocity_signal == "FAST_DOWN":
                short_trap_score += 20  # Price down but buying = shorts trapped

            # Sweep weight (15 pts)
            if sweep_signal == "BSL_SWEPT": short_trap_score += 15  # stops run above
            if sweep_signal == "SSL_SWEPT": long_trap_score  += 15  # stops run below

            # OI weight (15 pts)
            if oi_signal == "CONTRACTING" and velocity_signal in ("FAST_UP", "FAST_DOWN"):
                # Contracting OI with fast move = losing side covering
                if velocity_signal == "FAST_DOWN":
                    long_trap_score  += 15
                else:
                    short_trap_score += 15

            # Determine state
            both_threshold = 30
            if long_trap_score >= both_threshold and short_trap_score >= both_threshold:
                participant_state = "BOTH_TRAPPED"
                trap_strength     = round((long_trap_score + short_trap_score) / 2, 1)
            elif long_trap_score >= both_threshold:
                participant_state = "LONGS_TRAPPED"
                trap_strength     = round(long_trap_score, 1)
            elif short_trap_score >= both_threshold:
                participant_state = "SHORTS_TRAPPED"
                trap_strength     = round(short_trap_score, 1)
            else:
                participant_state = "NOBODY_TRAPPED"
                trap_strength     = round(max(long_trap_score, short_trap_score), 1)

            trap_strength = min(100.0, trap_strength)

            # ── Build summary ─────────────────────────────────────────────────
            summary_parts = []
            if funding_signal != "NEUTRAL":
                summary_parts.append(f"Funding is {funding_signal.lower().replace('_', ' ')}")
            if liquidation_signal != "LOW_RISK":
                summary_parts.append(f"Liquidation risk is {liquidation_signal.lower().replace('_', ' ')}")
            if sweep_signal != "NONE":
                summary_parts.append(f"Recent {sweep_signal.lower().replace('_', ' ')}")
            if not summary_parts:
                summary_parts = ["Market participants are balanced, no clear trap detected"]
            participant_summary = ". ".join(summary_parts) + f". State: {participant_state} (strength {trap_strength:.0f}/100)."

            snap = ParticipantSnapshot(
                participant_state   = participant_state,
                trap_strength_score = trap_strength,
                funding_signal      = funding_signal,
                oi_signal           = oi_signal,
                liquidation_signal  = liquidation_signal,
                cvd_signal          = cvd_signal,
                sweep_signal        = sweep_signal,
                velocity_signal     = velocity_signal,
                participant_summary = participant_summary,
            )

            await self._persist(ts_ms, timeframe, snap)
            logger.info(
                f"[Participant] state={participant_state} strength={trap_strength:.0f} "
                f"funding={funding_signal} liq={liquidation_signal} sweep={sweep_signal}"
            )
            return snap

        except Exception as exc:
            logger.error(f"[ParticipantEngine] Failed: {exc}", exc_info=True)
            return NULL_PARTICIPANT_SNAPSHOT

    @async_retry(retries=3, delay=1.0)
    async def _persist(self, ts_ms: int, timeframe: str, snap: ParticipantSnapshot) -> None:
        from datetime import datetime, timezone
        async with self.session_factory() as session:
            rec = SolParticipantState(
                timestamp           = ts_ms,
                timeframe           = timeframe,
                created_at          = datetime.now(timezone.utc),
                **snap.to_db_dict(),
            )
            await session.merge(rec)
            await session.commit()
