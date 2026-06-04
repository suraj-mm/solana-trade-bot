"""
Sweep Classifier — BEYORA Frontier Expansion v2.0
==================================================
Classifies a sweep as WEAK / MODERATE / STRONG / ELITE / ENGINEERED.

TRADER THINKING:
  Not all sweeps are equal.
  A sweep on low volume in a ranging market = noise.
  A sweep on 3x RVOL during London manipulation window = institutional.

Classification uses 5 dimensions:
  1. Volume signature (RVOL)
  2. Phase alignment
  3. Session timing
  4. OI + Funding confirmation
  5. Narrative alignment

CONSUMES (existing intelligence):
  SolFeatureStore → rvol
  PhaseContext    → phase, manipulation_detected
  ContextSnapshot → session_name, expansion_window, manipulation_window
  NarrativeContext → narrative_type, recommended_bias
"""
from __future__ import annotations

import logging
from typing import Optional

logger = logging.getLogger(__name__)

# Thresholds
RVOL_ELITE     = 2.5
RVOL_STRONG    = 1.8
RVOL_MODERATE  = 1.2
RVOL_WEAK      = 0.8


class SweepClassifier:
    """
    Classifies a sweep event using multi-dimensional context.
    Returns: (sweep_class: str, class_score: float)
    """

    def classify(
        self,
        sweep_type: str,          # BULLISH_SWEEP | BEARISH_SWEEP
        rvol: float,
        phase_ctx,                # PhaseContext (or None)
        context_snap,             # ContextSnapshot (or None)
        narrative_ctx,            # NarrativeContext (or None)
        oi_trend: str = "FLAT",   # RISING | FALLING | FLAT
        funding_rate: float = 0.0,
    ) -> tuple[str, float]:
        """
        Returns (sweep_class, class_score 0-100).
        """
        score = 0.0

        # ── 1. Volume signature ───────────────────────────────────────────────
        if rvol >= RVOL_ELITE:
            score += 30
        elif rvol >= RVOL_STRONG:
            score += 22
        elif rvol >= RVOL_MODERATE:
            score += 14
        elif rvol >= RVOL_WEAK:
            score += 6
        # rvol < 0.8 → 0 pts

        # ── 2. Phase alignment ───────────────────────────────────────────────
        if phase_ctx:
            phase = getattr(phase_ctx, "phase", "UNKNOWN")
            manip = getattr(phase_ctx, "manipulation_detected", False)

            if manip:
                score += 20  # Confirmed manipulation = ENGINEERED candidate
            elif sweep_type == "BULLISH_SWEEP":
                if phase in ("ACCUMULATION", "RE_ACCUMULATION"):
                    score += 18   # Spring / Shakeout in accumulation = textbook
                elif phase == "EXPANSION" and getattr(phase_ctx, "operator_bias", "") == "BULLISH":
                    score += 12   # SSL sweep in expansion = continuation
                elif phase == "MANIPULATION":
                    score += 15
            elif sweep_type == "BEARISH_SWEEP":
                if phase in ("DISTRIBUTION", "RE_DISTRIBUTION"):
                    score += 18   # Upthrust in distribution = textbook
                elif phase == "EXPANSION" and getattr(phase_ctx, "operator_bias", "") == "BEARISH":
                    score += 12
                elif phase == "MANIPULATION":
                    score += 15

        # ── 3. Session timing ────────────────────────────────────────────────
        if context_snap:
            session = getattr(context_snap, "session_name", "")
            manip_win = getattr(context_snap, "manipulation_window", False)
            exp_win   = getattr(context_snap, "expansion_window", False)

            if manip_win:
                score += 18  # London/NY open manipulation window
            elif exp_win:
                score += 12  # Expansion window = institutional activity
            elif session in ("LONDON", "NEW_YORK"):
                score += 8
            elif session == "OVERLAP":
                score += 6

        # ── 4. Narrative alignment ───────────────────────────────────────────
        if narrative_ctx:
            n_type = getattr(narrative_ctx, "narrative_type", "")
            n_bias = getattr(narrative_ctx, "recommended_bias", "NEUTRAL")

            narrative_aligned = (
                (sweep_type == "BULLISH_SWEEP" and n_bias == "LONG") or
                (sweep_type == "BEARISH_SWEEP" and n_bias == "SHORT")
            )
            if narrative_aligned:
                if n_type in ("ACCUMULATION_NARRATIVE", "MANIPULATION_BULLISH",
                              "MANIPULATION_BEARISH", "DISTRIBUTION_NARRATIVE"):
                    score += 12
                else:
                    score += 6

        # ── 5. OI + Funding confirmation ─────────────────────────────────────
        if oi_trend == "RISING":
            score += 6
        if abs(funding_rate) > 0.05:      # extreme funding (>0.05%)
            score += 4

        score = min(score, 100.0)

        # ── Map score to class ───────────────────────────────────────────────
        sweep_class = _score_to_class(score, manip_detected=(
            getattr(phase_ctx, "manipulation_detected", False) if phase_ctx else False
        ))

        logger.debug(
            f"[SweepClassifier] type={sweep_type} rvol={rvol:.2f} "
            f"score={score:.1f} → class={sweep_class}"
        )
        return sweep_class, score


def _score_to_class(score: float, manip_detected: bool) -> str:
    """Map numeric score to class label."""
    if manip_detected and score >= 70:
        return "ENGINEERED"
    if score >= 80:
        return "ELITE"
    if score >= 60:
        return "STRONG"
    if score >= 40:
        return "MODERATE"
    return "WEAK"
