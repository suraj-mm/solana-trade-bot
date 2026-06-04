"""
Sweep Intent Classifier — BEYORA Frontier Expansion v2.0
=========================================================
Answers: WHY did this sweep occur?

Professional traders never act on a sweep without understanding
the intent behind it. The intent determines the expected outcome.

Intent Types:
  LIQUIDITY_COLLECTION  — Institutions swept stops to fill orders
  STOP_HUNT             — Classic manipulation to trap retail
  POSITION_BUILD        — Smart money using sweep to build position
  SHORT_SQUEEZE         — Longs absorbing short stops
  LONG_SQUEEZE          — Shorts absorbing long stops
  BREAKOUT_FUEL         — Sweep before expansion continuation
  MANIPULATION          — Confirmed by PhaseContext.manipulation_detected
  UNKNOWN               — Insufficient evidence

CONSUMES (existing, unmodified):
  PhaseContext        → phase, manipulation_detected, manipulation_type
  OrderflowSnapshot   → cvd, absorption_detected, who_is_aggressive
  ContextSnapshot     → session_name, manipulation_window
  oi_change_pct       → from OI engine
  funding_rate        → from Funding engine
"""
from __future__ import annotations

import logging
from typing import Optional

logger = logging.getLogger(__name__)


class SweepIntentClassifier:
    """
    Classifies the institutional intent behind a sweep event.
    Returns (intent: str, confidence: float 0-100, reasoning: str)
    """

    def classify(
        self,
        sweep_type: str,           # BULLISH_SWEEP | BEARISH_SWEEP
        acceptance_state: str,     # ACCEPTED | REJECTED | PARTIAL
        phase_ctx=None,
        orderflow_snap=None,
        context_snap=None,
        oi_change_pct: float = 0.0,
        funding_rate: float = 0.0,
    ) -> tuple[str, float, str]:
        """Returns (intent_label, confidence 0-100, reasoning_text)."""
        scores: dict[str, float] = {
            "LIQUIDITY_COLLECTION": 0.0,
            "STOP_HUNT":            0.0,
            "POSITION_BUILD":       0.0,
            "SHORT_SQUEEZE":        0.0,
            "LONG_SQUEEZE":         0.0,
            "BREAKOUT_FUEL":        0.0,
            "MANIPULATION":         0.0,
        }
        reasons: list[str] = []

        # ── 1. Manipulation confirmed by Phase ────────────────────────────────
        if phase_ctx:
            if getattr(phase_ctx, "manipulation_detected", False):
                scores["MANIPULATION"] += 45
                manip_type = getattr(phase_ctx, "manipulation_type", "")
                reasons.append(f"Phase confirmed manipulation ({manip_type})")

            phase   = getattr(phase_ctx, "phase", "UNKNOWN")
            op_bias = getattr(phase_ctx, "operator_bias", "NEUTRAL")

            # Accumulation + bullish sweep = Spring (liquidity collection)
            if phase == "ACCUMULATION" and sweep_type == "BULLISH_SWEEP":
                scores["LIQUIDITY_COLLECTION"] += 35
                scores["STOP_HUNT"]            += 20
                reasons.append("Accumulation phase Spring pattern")

            # Distribution + bearish sweep = Upthrust
            elif phase == "DISTRIBUTION" and sweep_type == "BEARISH_SWEEP":
                scores["LIQUIDITY_COLLECTION"] += 35
                scores["STOP_HUNT"]            += 20
                reasons.append("Distribution phase Upthrust pattern")

            # Expansion phase = breakout fuel
            elif phase == "EXPANSION":
                if (op_bias == "BULLISH" and sweep_type == "BULLISH_SWEEP") or \
                   (op_bias == "BEARISH" and sweep_type == "BEARISH_SWEEP"):
                    scores["BREAKOUT_FUEL"] += 40
                    reasons.append(f"Expansion {op_bias} sweep = breakout fuel")

            # Re-accumulation Spring
            elif phase == "RE_ACCUMULATION" and sweep_type == "BULLISH_SWEEP":
                scores["LIQUIDITY_COLLECTION"] += 30
                scores["POSITION_BUILD"]       += 20
                reasons.append("Re-accumulation Spring")

            # Re-distribution Upthrust
            elif phase == "RE_DISTRIBUTION" and sweep_type == "BEARISH_SWEEP":
                scores["LIQUIDITY_COLLECTION"] += 30
                scores["POSITION_BUILD"]       += 20
                reasons.append("Re-distribution Upthrust")

        # ── 2. Orderflow context ──────────────────────────────────────────────
        if orderflow_snap:
            cvd            = getattr(orderflow_snap, "cvd", 0.0) or 0.0
            cvd_divergence = getattr(orderflow_snap, "cvd_divergence", False)
            absorption     = getattr(orderflow_snap, "absorption_detected", False)

            if absorption:
                scores["POSITION_BUILD"]       += 30
                scores["LIQUIDITY_COLLECTION"] += 15
                reasons.append("Absorption detected — institutional position building")

            if sweep_type == "BULLISH_SWEEP" and cvd < -100 and not cvd_divergence:
                scores["STOP_HUNT"] += 20
                reasons.append("Negative CVD on bullish sweep = stop hunt, no absorption")
            elif sweep_type == "BULLISH_SWEEP" and absorption and cvd > 0:
                scores["POSITION_BUILD"] += 25
                scores["SHORT_SQUEEZE"]  += 15
                reasons.append("Positive CVD + absorption = position build / short squeeze")

            if sweep_type == "BEARISH_SWEEP" and cvd > 100 and not cvd_divergence:
                scores["STOP_HUNT"] += 20
                reasons.append("Positive CVD on bearish sweep = stop hunt")
            elif sweep_type == "BEARISH_SWEEP" and absorption and cvd < 0:
                scores["POSITION_BUILD"] += 25
                scores["LONG_SQUEEZE"]   += 15
                reasons.append("Negative CVD + absorption = position build / long squeeze")

        # ── 3. OI confirmation ────────────────────────────────────────────────
        if oi_change_pct > 5.0:
            scores["POSITION_BUILD"]       += 20
            scores["LIQUIDITY_COLLECTION"] += 10
            reasons.append(f"OI rising +{oi_change_pct:.1f}% = new positions opening")
        elif oi_change_pct < -5.0:
            scores["STOP_HUNT"] += 15
            reasons.append(f"OI falling {oi_change_pct:.1f}% = liquidations = stop hunt")

        # ── 4. Funding extremes (squeeze detection) ───────────────────────────
        if funding_rate < -0.05:
            if sweep_type == "BULLISH_SWEEP":
                scores["SHORT_SQUEEZE"] += 30
                reasons.append(f"Funding {funding_rate:.3f}% extremely negative = short squeeze fuel")
        elif funding_rate > 0.05:
            if sweep_type == "BEARISH_SWEEP":
                scores["LONG_SQUEEZE"] += 30
                reasons.append(f"Funding {funding_rate:.3f}% extremely positive = long squeeze fuel")

        # ── 5. Session timing ─────────────────────────────────────────────────
        if context_snap:
            manip_window = getattr(context_snap, "manipulation_window", False)
            session_name = getattr(context_snap, "session_name", "")
            if manip_window:
                scores["STOP_HUNT"]    += 20
                scores["MANIPULATION"] += 10
                reasons.append(f"Active manipulation window ({session_name})")

        # ── 6. Acceptance modifier ────────────────────────────────────────────
        if acceptance_state == "REJECTED":
            scores["STOP_HUNT"]    += 15
            scores["POSITION_BUILD"] = max(0, scores["POSITION_BUILD"] - 20)
            reasons.append("Price rejected sweep level = stop hunt signature")
        elif acceptance_state == "ACCEPTED":
            scores["POSITION_BUILD"] += 15
            scores["BREAKOUT_FUEL"]  += 10
            scores["STOP_HUNT"]       = max(0, scores["STOP_HUNT"] - 20)
            reasons.append("Price accepted beyond sweep = position build / breakout")

        # ── Pick winner ───────────────────────────────────────────────────────
        if not any(v > 0 for v in scores.values()):
            return "UNKNOWN", 0.0, "Insufficient evidence for intent classification."

        winner = max(scores, key=lambda k: scores[k])
        total  = sum(scores.values())
        conf   = round((scores[winner] / total) * 100, 1) if total > 0 else 0.0
        conf   = min(conf, 95.0)

        reasoning = " | ".join(reasons) if reasons else f"Best-fit: {winner}"
        logger.debug(
            f"[SweepIntent] type={sweep_type} intent={winner} "
            f"conf={conf:.1f}% scores={dict((k,round(v,1)) for k,v in scores.items())}"
        )
        return winner, conf, reasoning
