"""
Sweep Counter-Thesis Engine — BEYORA Frontier Expansion v2.0
=============================================================
SELF-CRITIC layer for sweep intelligence.

Every sweep must be ATTACKED before being acted on.
A professional trader always asks:
  - Why might this sweep FAIL?
  - What evidence CONTRADICTS this setup?
  - What conditions would INVALIDATE this trade?

Outputs (advisory — never hard-blocks unless failure_probability > 0.85):
  counter_thesis:          str   — plain English reason it might fail
  failure_probability:     float — 0-1 probability of sweep trade failing
  confidence_reduction:    float — points to subtract from confluence score
  invalidation_conditions: str   — what would confirm the trade is wrong

CONSUMES (existing, unmodified):
  PhaseContext, ContextSnapshot, NarrativeContext, OrderflowSnapshot
  + sweep_quality_score, acceptance_state from upstream sub-engines
"""
from __future__ import annotations
import logging
logger = logging.getLogger(__name__)


class SweepCounterThesisEngine:
    """Attacks the sweep assumption to produce counter-thesis and failure probability."""

    def critique(
        self,
        sweep_type: str,
        sweep_class: str,
        sweep_intent: str,
        acceptance_state: str,
        sweep_quality_score: float,
        phase_ctx=None,
        context_snap=None,
        narrative_ctx=None,
        orderflow_snap=None,
    ) -> tuple[str, float, float, str]:
        """
        Returns:
          (counter_thesis, failure_probability, confidence_reduction, invalidation_conditions)
        """
        failure_factors: list[str]         = []
        invalidation_conditions: list[str] = []
        failure_probability = 0.1   # base: every trade has some failure risk
        confidence_reduction = 0.0

        # ── 1. Phase conflicts ────────────────────────────────────────────────
        if phase_ctx:
            phase      = getattr(phase_ctx, "phase", "UNKNOWN")
            phase_conf = getattr(phase_ctx, "phase_confidence", 0.0)
            exp_prob   = getattr(phase_ctx, "expansion_probability", 0.5)

            if phase_conf < 40:
                failure_probability  += 0.15
                confidence_reduction += 5.0
                failure_factors.append(
                    f"Phase confidence only {phase_conf:.0f}% — classification uncertain"
                )

            phase_contradicts = (
                (sweep_type == "BULLISH_SWEEP" and phase == "DISTRIBUTION") or
                (sweep_type == "BEARISH_SWEEP" and phase == "ACCUMULATION")
            )
            if phase_contradicts:
                failure_probability  += 0.25
                confidence_reduction += 8.0
                failure_factors.append(
                    f"Phase ({phase}) contradicts sweep direction"
                )
                invalidation_conditions.append(
                    "Close beyond sweep level with phase confirmation required"
                )

            if exp_prob < 0.35:
                failure_probability  += 0.10
                confidence_reduction += 3.0
                failure_factors.append(
                    f"Expansion probability only {exp_prob:.0%} — may stay range-bound"
                )

        # ── 2. Context conflicts ──────────────────────────────────────────────
        if context_snap:
            bias_alignment = getattr(context_snap, "bias_alignment", "NEUTRAL") or "NEUTRAL"
            ctx_score      = getattr(context_snap, "context_score", 0.0) or 0.0
            htf_bias       = getattr(context_snap, "htf_governing_bias", "NEUTRAL") or "NEUTRAL"

            htf_contradicts = (
                (sweep_type == "BULLISH_SWEEP" and htf_bias == "BEARISH") or
                (sweep_type == "BEARISH_SWEEP" and htf_bias == "BULLISH")
            )
            if htf_contradicts:
                failure_probability  += 0.20
                confidence_reduction += 6.0
                failure_factors.append(
                    f"HTF governing bias is {htf_bias} — sweep is against the trend"
                )
                invalidation_conditions.append("HTF bias must flip before trading sweep direction")

            if bias_alignment == "OPPOSED":
                failure_probability  += 0.15
                confidence_reduction += 5.0
                failure_factors.append("Timeframe bias is OPPOSED — no multi-TF alignment")

            if ctx_score < 30:
                failure_probability  += 0.10
                confidence_reduction += 3.0
                failure_factors.append(
                    f"Context quality only {ctx_score:.0f}/100 — unfavorable environment"
                )

        # ── 3. Narrative conflicts ────────────────────────────────────────────
        if narrative_ctx:
            n_bias = getattr(narrative_ctx, "recommended_bias", "NEUTRAL") or "NEUTRAL"
            n_type = getattr(narrative_ctx, "narrative_type", "") or ""

            narrative_contradicts = (
                (sweep_type == "BULLISH_SWEEP" and n_bias == "SHORT") or
                (sweep_type == "BEARISH_SWEEP" and n_bias == "LONG")
            )
            if narrative_contradicts:
                failure_probability  += 0.20
                confidence_reduction += 7.0
                failure_factors.append(
                    f"Market narrative ({n_type}) recommends {n_bias} — contradicts sweep"
                )
                invalidation_conditions.append("Narrative must shift before acting on sweep")

        # ── 4. Orderflow conflicts ────────────────────────────────────────────
        if orderflow_snap:
            cvd_diverge = getattr(orderflow_snap, "cvd_divergence", False)
            if cvd_diverge:
                failure_probability  += 0.10
                confidence_reduction += 4.0
                failure_factors.append(
                    "CVD divergence detected — hidden flow may contradict sweep direction"
                )
                invalidation_conditions.append("CVD must align with sweep direction")

        # ── 5. Sweep quality too low ──────────────────────────────────────────
        if sweep_quality_score < 40:
            failure_probability  += 0.20
            confidence_reduction += 6.0
            failure_factors.append(
                f"Sweep quality only {sweep_quality_score:.0f}/100 — insufficient confirmation"
            )

        # ── 6. Weak classification ────────────────────────────────────────────
        if sweep_class == "WEAK":
            failure_probability  += 0.15
            confidence_reduction += 4.0
            failure_factors.append("Sweep classified as WEAK — low institutional participation")

        # ── 7. Acceptance unconfirmed ─────────────────────────────────────────
        if acceptance_state in ("UNKNOWN", "PARTIAL"):
            failure_probability += 0.08
            failure_factors.append(
                f"Acceptance state is {acceptance_state} — sweep may still reverse"
            )
            invalidation_conditions.append("Wait for full acceptance confirmation (3+ bars)")

        # ── Build output ──────────────────────────────────────────────────────
        failure_probability  = round(min(0.95, max(0.05, failure_probability)), 3)
        confidence_reduction = round(min(15.0, max(0.0, confidence_reduction)), 2)

        if not failure_factors:
            counter_thesis = "No significant counter-thesis identified. Setup appears clean."
        else:
            counter_thesis = " | ".join(failure_factors[:3])

        if not invalidation_conditions:
            invalidation_str = "Monitor: sweep level hold, volume, and close confirmation."
        else:
            invalidation_str = " | ".join(invalidation_conditions[:2])

        # Hard block signal for extreme cases
        if failure_probability > 0.85:
            counter_thesis = "[HARD BLOCK] " + counter_thesis

        logger.debug(
            f"[SweepCounterThesis] {sweep_type} failure_prob={failure_probability:.2f} "
            f"conf_reduction={confidence_reduction:.1f}"
        )
        return counter_thesis, failure_probability, confidence_reduction, invalidation_str
