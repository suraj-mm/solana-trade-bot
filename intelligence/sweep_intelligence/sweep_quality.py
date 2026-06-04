"""
Sweep Quality Scorer — BEYORA Frontier Expansion v2.0
======================================================
Scores the QUALITY of a sweep event 0-100 across 8 dimensions.

Score breakdown (max 100):
  Phase alignment:     0-20
  RVOL:                0-15
  OI confirmation:     0-15
  CVD reaction:        0-15
  Orderflow:           0-10
  Session timing:      0-10
  Funding extremity:   0-10
  Context alignment:   0-5
"""
from __future__ import annotations
import logging
logger = logging.getLogger(__name__)


class SweepQualityScorer:
    """Produces a 0-100 quality score for a sweep event."""

    def score(
        self,
        sweep_type: str,
        rvol: float = 1.0,
        phase_ctx=None,
        orderflow_snap=None,
        context_snap=None,
        oi_change_pct: float = 0.0,
        funding_rate: float = 0.0,
    ) -> tuple[float, dict]:
        """Returns (total_score 0-100, component_breakdown dict)."""
        c: dict[str, float] = {
            "phase_alignment":     0.0,
            "volume_component":    0.0,
            "oi_component":        0.0,
            "cvd_component":       0.0,
            "orderflow_component": 0.0,
            "session_component":   0.0,
            "funding_component":   0.0,
            "context_component":   0.0,
        }

        # ── 1. Phase Alignment (0-20) ─────────────────────────────────────────
        if phase_ctx:
            phase      = getattr(phase_ctx, "phase", "UNKNOWN")
            phase_conf = getattr(phase_ctx, "phase_confidence", 0.0)
            op_bias    = getattr(phase_ctx, "operator_bias", "NEUTRAL")
            manip      = getattr(phase_ctx, "manipulation_detected", False)
            aligned = (
                (sweep_type == "BULLISH_SWEEP" and (
                    phase in ("ACCUMULATION", "RE_ACCUMULATION") or
                    (phase == "EXPANSION" and op_bias == "BULLISH") or manip
                )) or
                (sweep_type == "BEARISH_SWEEP" and (
                    phase in ("DISTRIBUTION", "RE_DISTRIBUTION") or
                    (phase == "EXPANSION" and op_bias == "BEARISH") or manip
                ))
            )
            if aligned:
                c["phase_alignment"] = min(20.0, (phase_conf / 100) * 20.0)

        # ── 2. Volume RVOL (0-15) ─────────────────────────────────────────────
        if rvol >= 3.0:   c["volume_component"] = 15.0
        elif rvol >= 2.0: c["volume_component"] = 12.0
        elif rvol >= 1.5: c["volume_component"] = 8.0
        elif rvol >= 1.1: c["volume_component"] = 4.0

        # ── 3. OI Confirmation (0-15) ─────────────────────────────────────────
        if oi_change_pct > 10.0:   c["oi_component"] = 15.0
        elif oi_change_pct > 5.0:  c["oi_component"] = 10.0
        elif oi_change_pct > 2.0:  c["oi_component"] = 5.0
        elif oi_change_pct < -5.0: c["oi_component"] = 8.0  # liquidations triggered

        # ── 4. CVD Reaction (0-15) ────────────────────────────────────────────
        if orderflow_snap:
            cvd_slope = getattr(orderflow_snap, "cvd_slope", 0.0) or 0.0
            absorb    = getattr(orderflow_snap, "absorption_detected", False)
            if absorb:
                c["cvd_component"] = 15.0
            elif sweep_type == "BULLISH_SWEEP" and cvd_slope > 0:
                c["cvd_component"] = 10.0
            elif sweep_type == "BEARISH_SWEEP" and cvd_slope < 0:
                c["cvd_component"] = 10.0
            elif abs(cvd_slope) < 0.1:
                c["cvd_component"] = 3.0   # neutral — uncertainty

        # ── 5. Orderflow Quality (0-10) ───────────────────────────────────────
        if orderflow_snap:
            of_score   = getattr(orderflow_snap, "orderflow_score", 0.0) or 0.0
            aggressive = getattr(orderflow_snap, "who_is_aggressive", "NEUTRAL") or "NEUTRAL"
            aligned_agg = (
                (sweep_type == "BULLISH_SWEEP" and aggressive == "BUYERS") or
                (sweep_type == "BEARISH_SWEEP" and aggressive == "SELLERS")
            )
            c["orderflow_component"] = min(10.0, of_score / 10) if aligned_agg else min(5.0, of_score / 20)

        # ── 6. Session Timing (0-10) ──────────────────────────────────────────
        if context_snap:
            session   = getattr(context_snap, "session_name", "") or ""
            manip_win = getattr(context_snap, "manipulation_window", False)
            exp_win   = getattr(context_snap, "expansion_window", False)
            if manip_win:                              c["session_component"] = 10.0
            elif exp_win:                              c["session_component"] = 8.0
            elif session in ("LONDON","NEW_YORK","OVERLAP"): c["session_component"] = 6.0
            elif session == "ASIA":                    c["session_component"] = 2.0

        # ── 7. Funding Extremity (0-10) ───────────────────────────────────────
        af = abs(funding_rate)
        if af >= 0.10:   c["funding_component"] = 10.0
        elif af >= 0.05: c["funding_component"] = 7.0
        elif af >= 0.02: c["funding_component"] = 3.0

        # ── 8. Context Alignment (0-5) ────────────────────────────────────────
        if context_snap:
            ctx_score = getattr(context_snap, "context_score", 0.0) or 0.0
            htf_bias  = getattr(context_snap, "htf_governing_bias", "NEUTRAL") or "NEUTRAL"
            bias_aligned = (
                (sweep_type == "BULLISH_SWEEP" and htf_bias == "BULLISH") or
                (sweep_type == "BEARISH_SWEEP" and htf_bias == "BEARISH")
            )
            if bias_aligned:
                c["context_component"] = min(5.0, (ctx_score / 100) * 5.0)

        total = round(min(100.0, max(0.0, sum(c.values()))), 2)
        logger.debug(
            f"[SweepQuality] {sweep_type} total={total:.1f} "
            f"phase={c['phase_alignment']:.1f} vol={c['volume_component']:.1f} "
            f"oi={c['oi_component']:.1f} cvd={c['cvd_component']:.1f}"
        )
        return total, c
