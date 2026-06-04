"""
Sweep Psychology Engine — BEYORA Frontier Expansion v2.0
=========================================================
Identifies TRAPPED PARTICIPANTS after a sweep event.

Professional traders know that trapped participants are FUEL.
The more trapped retail is, the more fuel there is for continuation.

Participant Types:
  TRAPPED_LONGS  — bought the BSL breakout → trapped when price returned below
  TRAPPED_SHORTS — sold the SSL breakdown → trapped when price returned above
  LATE_BUYERS    — FOMO buyers who chased after the move
  LATE_SELLERS   — FOMO sellers who chased the breakdown
  NONE           — no clear trapped participants

Psychological Pressure Score (0-100):
  High = many trapped participants = more fuel for continuation
  Low  = few trapped participants = weak continuation fuel

CONSUMES:
  SolOhlcv            → candle sequence for trap detection
  SolFeatureStore     → rvol, volume
  OrderflowSnapshot   → who_is_trapped, cvd
  acceptance_state    → from SweepAcceptanceEngine
"""
from __future__ import annotations

import logging
from typing import Optional

logger = logging.getLogger(__name__)


class SweepPsychologyEngine:
    """
    Identifies who is trapped and how severe the trap is.
    Returns (trap_type, trap_severity, psychological_pressure, trapped_side, fomo_detected)
    """

    def analyze(
        self,
        sweep_type: str,           # BULLISH_SWEEP | BEARISH_SWEEP
        acceptance_state: str,     # ACCEPTED | REJECTED | PARTIAL
        acceptance_score: float,   # 0-100
        rvol: float = 1.0,
        orderflow_snap=None,
        sweep_class: str = "WEAK",
        pre_sweep_trend: str = "NEUTRAL",  # trend before sweep: BULLISH|BEARISH|NEUTRAL
    ) -> tuple[str, str, float, str, bool]:
        """
        Returns:
          (trap_type, trap_severity, psychological_pressure, trapped_side, fomo_detected)
        """
        trap_type    = "NONE"
        trap_severity = "NONE"
        pressure      = 0.0
        trapped_side  = "NONE"
        fomo_detected = False

        # ── Determine who got trapped based on sweep type + acceptance ────────
        if sweep_type == "BULLISH_SWEEP" and acceptance_state == "REJECTED":
            # Price swept below support (SSL) then rejected → longs who bought breakout trapped
            # Actually: SSL sweep rejected = price went below and came back above
            # The ones trapped are SHORTS who sold the breakdown
            trap_type    = "TRAPPED_SHORTS"
            trapped_side = "SHORT"
        elif sweep_type == "BEARISH_SWEEP" and acceptance_state == "REJECTED":
            # Price swept above resistance (BSL) then rejected → 
            # The ones trapped are LONGS who bought the breakout
            trap_type    = "TRAPPED_LONGS"
            trapped_side = "LONG"
        elif sweep_type == "BULLISH_SWEEP" and acceptance_state == "ACCEPTED":
            # SSL swept and price accepted above = shorts are now trapped
            trap_type    = "TRAPPED_SHORTS"
            trapped_side = "SHORT"
        elif sweep_type == "BEARISH_SWEEP" and acceptance_state == "ACCEPTED":
            # BSL swept and price accepted below = longs are trapped
            trap_type    = "TRAPPED_LONGS"
            trapped_side = "LONG"
        else:
            trap_type    = "NONE"
            trapped_side = "NONE"

        if trap_type == "NONE":
            return trap_type, trap_severity, 0.0, trapped_side, False

        # ── Calculate psychological pressure ───────────────────────────────────
        # Base from acceptance score
        pressure = (acceptance_score / 100) * 40.0

        # Volume amplifies trap (high volume = more people got trapped)
        if rvol >= 3.0:
            pressure += 30.0
        elif rvol >= 2.0:
            pressure += 20.0
        elif rvol >= 1.5:
            pressure += 12.0
        elif rvol >= 1.0:
            pressure += 6.0

        # Sweep class amplifies
        class_bonus = {
            "ENGINEERED": 20.0,
            "ELITE":      15.0,
            "STRONG":     10.0,
            "MODERATE":   5.0,
            "WEAK":       0.0,
        }.get(sweep_class, 0.0)
        pressure += class_bonus

        # Orderflow confirmation
        if orderflow_snap:
            of_trapped = getattr(orderflow_snap, 'who_is_trapped', 'NONE') or 'NONE'
            # If orderflow already confirmed trapped side = strong confirmation
            if (trapped_side == 'LONG' and of_trapped == 'TRAPPED_LONGS') or \
               (trapped_side == 'SHORT' and of_trapped == 'TRAPPED_SHORTS'):
                pressure += 15.0
                fomo_detected = True

        # Pre-sweep trend aligned = more FOMO
        fomo_conditions = [
            (sweep_type == "BULLISH_SWEEP" and pre_sweep_trend == "BEARISH"),  # Longs chased up
            (sweep_type == "BEARISH_SWEEP" and pre_sweep_trend == "BULLISH"),  # Shorts chased down
        ]
        if any(fomo_conditions):
            fomo_detected = True
            pressure += 10.0
            if trap_type == "TRAPPED_LONGS":
                trap_type = "LATE_BUYERS"
            elif trap_type == "TRAPPED_SHORTS":
                trap_type = "LATE_SELLERS"

        # Cap pressure
        pressure = round(min(100.0, max(0.0, pressure)), 2)

        # ── Severity ──────────────────────────────────────────────────────────
        if pressure >= 75:
            trap_severity = "SEVERE"
        elif pressure >= 50:
            trap_severity = "MODERATE"
        elif pressure >= 25:
            trap_severity = "MILD"
        else:
            trap_severity = "NONE"
            trap_type     = "NONE"

        logger.debug(
            f"[SweepPsychology] sweep={sweep_type} trap={trap_type} "
            f"severity={trap_severity} pressure={pressure:.1f} fomo={fomo_detected}"
        )
        return trap_type, trap_severity, pressure, trapped_side, fomo_detected
