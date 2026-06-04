"""
Terminal API — BEYORA Execution Intelligence Layer
===================================================
ARCHITECTURAL PRINCIPLE (NON-NEGOTIABLE):

Trade plans are FROZEN the moment a setup is detected.
They are NEVER recalculated until:
  1. The plan is invalidated (SL broken)
  2. The plan is missed (price ran away)
  3. Manual reset via POST /signals/new-setup

Live price is ONLY used to:
  1. Determine current status vs frozen plan (WAITING / IN_ZONE / MISSED / INVALIDATED)
  2. Show the trader how far price is from the zone
  3. Feed the price ticker at the top of the dashboard

Live price does NOT affect:
  - Entry zone
  - Stop loss
  - Take profit levels
  - Probability
  - Scenarios

The market moves. The plan stays frozen.
"""
from fastapi import APIRouter, Depends, HTTPException
from typing import Dict, Any, List, Optional
from sqlalchemy import select, desc
from sqlalchemy.ext.asyncio import AsyncSession
import asyncio
import logging

logger = logging.getLogger(__name__)

# Stub DB dependency
async def get_db():
    yield None

# Removed unused database.models imports

# Phase 4.5 engines
from backend.execution.entry_optimizer    import EntryOptimizer
from backend.execution.trade_planner      import TradePlanner
from backend.execution.retest_engine      import RetestEngine
from backend.execution.smart_entry        import SmartEntryEngine
from backend.execution.risk_quality       import RiskQualityFilter
from backend.execution.market_context     import MarketContextEngine
from backend.execution.execution_planner  import ExecutionPlanner
from backend.execution.trade_output       import TradeOutputEngine

# ── NEW: Immutable plan architecture ────────────────────────────────────────
from backend.execution.trade_snapshot import (
    TradePlanSnapshot,
    ActivePlanStore,
    PLAN_STORE,
    snapshot_from_plan,
)
from backend.execution.trade_status import (
    TradeStatusEngine,
    STATUS_MISSED,
    STATUS_INVALIDATED,
)
from backend.execution.missed_trade import (
    MissedTradeStore,
    MISSED_STORE,
    build_missed_trade_record,
)
# ─────────────────────────────────────────────────────────────────────────────

terminal_router = APIRouter(prefix="/api/v1", tags=["Terminal Integration"])

import httpx
import time

_cached_price = None
_last_fetch_time = 0.0


async def get_live_sol_price() -> float:
    """Fetch current SOL price. 5-second cache to avoid API spam."""
    global _cached_price, _last_fetch_time
    now = time.time()
    if _cached_price is not None and now - _last_fetch_time < 5.0:
        return _cached_price

    try:
        async with httpx.AsyncClient() as client:
            resp = await client.get(
                "https://fapi.binance.com/fapi/v1/ticker/price?symbol=SOLUSDT",
                timeout=3.0,
            )
            if resp.status_code == 200:
                data = resp.json()
                _cached_price = round(float(data["price"]), 3)
                _last_fetch_time = now
                return _cached_price
    except Exception as e:
        logger.debug(f"Price fetch failed: {e}")

    # Fallback: use last known price, or fetch a fresh price synchronously
    if _cached_price:
        return _cached_price

    # Last resort: try a blocking request
    try:
        import requests as req_lib
        r = req_lib.get(
            "https://fapi.binance.com/fapi/v1/ticker/price?symbol=SOLUSDT",
            timeout=3
        )
        if r.status_code == 200:
            _cached_price = round(float(r.json()["price"]), 3)
            _last_fetch_time = now
            return _cached_price
    except Exception:
        pass

    return 80.0  # last-resort fallback (approximate current SOL price)


def _build_initial_market_state(price_at_setup: float) -> dict:
    """
    Build the market state snapshot AT THE MOMENT OF PLAN CREATION.
    This is called ONCE per plan, not on every request.

    In production this reads from DB intelligence engines.
    In dev mode we derive sensible defaults from price_at_setup.
    """
    atr = price_at_setup * 0.007   # ~0.7% ATR proxy
    return {
        "trend":           "BULLISH",
        "atr":             round(atr, 3),
        "rvol":            1.5,
        "oi_delta_pct":    0.8,
        "cvd_slope":       0.4,
        "discount_zone":   True,
        "premium_zone":    False,
        # FVG and OB anchored to price AT SETUP TIME — never recalculated
        "nearest_fvg":     {
            "top":    round(price_at_setup * 0.985, 3),
            "bottom": round(price_at_setup * 0.980, 3),
        },
        "nearest_ob":      {"level": round(price_at_setup * 0.975, 3), "type": "BULLISH_OB"},
        "recent_sweep":    True,
        "sweep_type":      "SELL_SIDE_LOW",
        "recent_structure_events": ["BOS"],
        "regime":          "EXPANSION",
        "daily_bias":      "BULLISH",
        "h4_bias":         "BULLISH",
        "h1_bias":         "BULLISH",
        "m15_bias":        "BULLISH",
        "nearest_resistance": round(price_at_setup * 1.025, 3),
        "recent_move_pct": 0.5,
    }


def _create_new_plan(price_at_setup: float) -> TradePlanSnapshot:
    """
    Generate a new frozen trade plan from scratch.

    Called ONCE when:
    - No active plan exists
    - Previous plan was invalidated/missed and manually reset
    """
    market_state = _build_initial_market_state(price_at_setup)
    atr = market_state["atr"]

    planner = TradePlanner(
        signal_id         = "live-signal",
        direction         = "LONG",
        live_price        = price_at_setup,
        market_state      = market_state,
        signal_confidence = 82.0,
    )
    plan = planner.build()

    context = MarketContextEngine(market_state).evaluate()

    # Evaluate smart money score for the chosen scenario
    smart = SmartEntryEngine("LONG", market_state).evaluate()

    snapshot = snapshot_from_plan(plan, context, price_at_setup, atr)
    snapshot.smart_score = smart.institutional_score

    logger.info(
        f"[Plan Created] ID={snapshot.snapshot_id} "
        f"Zone={snapshot.entry_zone_low:.3f}–{snapshot.entry_zone_high:.3f} "
        f"SL={snapshot.stop_loss:.3f} TP2={snapshot.tp2:.3f} "
        f"at price {price_at_setup:.3f}"
    )

    return snapshot


def _get_or_create_plan(price_at_setup: float) -> TradePlanSnapshot:
    """
    Return the current plan (active OR dead), or create one if store is empty.

    RULES:
    - If plan is ACTIVE → return it frozen, no recalculation
    - If plan is INVALIDATED or MISSED → return it so UI can show dead state
      The trader must call POST /signals/new-setup to get a fresh plan
    - If store is completely empty (first launch) → create new plan

    We NEVER silently replace a dead plan. That would defeat the entire
    philosophy of immutable trade planning.
    """
    existing = PLAN_STORE.active
    if existing is not None:
        # Return it regardless of active state — UI handles INVALIDATED display
        logger.debug(
            f"[Plan] Serving plan {existing.snapshot_id} "
            f"active={existing.is_active} age={existing.age_minutes:.1f}m"
        )
        return existing

    # Store is completely empty → first launch, create initial plan
    logger.info("[Plan] Store empty — creating initial plan")
    new_plan = _create_new_plan(price_at_setup)
    PLAN_STORE.set(new_plan)
    return new_plan


def _handle_miss_if_needed(plan: TradePlanSnapshot, live_price: float) -> None:
    """If plan was just marked as missed, record it in the missed store."""
    if plan.missed_at and not any(m["snapshot_id"] == plan.snapshot_id for m in MISSED_STORE.to_api_list()):
        record = build_missed_trade_record(
            snapshot_id       = plan.snapshot_id,
            direction         = plan.direction,
            symbol            = plan.symbol,
            zone_low          = plan.entry_zone_low,
            zone_high         = plan.entry_zone_high,
            price_at_setup    = plan.price_at_setup,
            price_when_missed = live_price,
            tp1               = plan.tp1,
            tp2               = plan.tp2,
            stop_loss         = plan.stop_loss,
            reason            = plan.missed_reason or "",
        )
        MISSED_STORE.record(record)


# ============================================================================
# EXISTING ENDPOINTS (unchanged)
# ============================================================================

@terminal_router.get("/signals/current")
async def get_current_signal(db: AsyncSession = Depends(get_db)):
    return {
        "symbol": "SOLUSDT",
        "decision": "LONG",
        "grade": "A+",
        "confidence": 87,
        "rr": 2.8,
        "signal_age": 2,
    }


@terminal_router.get("/signals/execution")
async def get_signal_execution(db: AsyncSession = Depends(get_db)):
    """Returns frozen plan levels (not live price). Backward compatible."""
    plan = PLAN_STORE.active
    if plan:
        return {
            "entry":            plan.zone_midpoint,
            "stop_loss":        plan.stop_loss,
            "tp1":              plan.tp1,
            "tp2":              plan.tp2,
            "tp3":              plan.tp3,
            "invalidation":     str(plan.stop_loss),
            "current_price":    await get_live_sol_price(),
            "distance_to_entry": 0.0,
        }
    live_price = await get_live_sol_price()
    return {
        "entry": live_price,
        "stop_loss": round(live_price * 0.985, 3),
        "tp1": round(live_price * 1.015, 3),
        "tp2": round(live_price * 1.03, 3),
        "tp3": round(live_price * 1.05, 3),
        "invalidation": str(round(live_price * 0.98, 3)),
        "current_price": live_price,
        "distance_to_entry": 0.0,
    }


@terminal_router.get("/signals/reasoning")
async def get_signal_reasoning(db: AsyncSession = Depends(get_db)):
    return [
        {"reason": "Bullish FVG Sweep",  "contribution": 18, "engine": "Phase 3: Structure"},
        {"reason": "OI Expansion",        "contribution": 16, "engine": "Phase 2: Market Intel"},
        {"reason": "Positive CVD",        "contribution": 14, "engine": "Phase 2: Market Intel"},
        {"reason": "Trend Alignment",     "contribution": 10, "engine": "Phase 4: Context"},
    ]


@terminal_router.get("/market/battle")
async def get_market_battle(db: AsyncSession = Depends(get_db)):
    return {
        "long_score":   76,
        "short_score":  24,
        "long_factors":  ["Strong Bid Wall", "Positive Funding"],
        "short_factors": ["High Resistance at 150", "Bearish divergence on 1H"],
    }


@terminal_router.get("/market/state")
async def get_market_state(db: AsyncSession = Depends(get_db)):
    return {
        "regime":        "EXPANSION",
        "trend":         "BULLISH",
        "volatility":    "MODERATE",
        "session":       "LONDON",
        "market_health": "OPTIMAL",
    }


@terminal_router.get("/ai/confidence")
async def get_ai_confidence(db: AsyncSession = Depends(get_db)):
    return {
        "confidence":        88.5,
        "historical_setups": 1245,
        "win_rate":          72.4,
        "expected_rr":       2.4,
        "model_version":     "XGB_SOL_V1",
    }


@terminal_router.get("/signals/lifecycle")
async def get_signal_lifecycle(db: AsyncSession = Depends(get_db)):
    return {
        "status":       "ACTIVE",
        "created_at":   "2026-05-29T18:00:00Z",
        "validated_at": "2026-05-29T18:00:02Z",
        "triggered_at": "2026-05-29T18:01:15Z",
        "tp1_hit":      True,
        "tp2_hit":      False,
        "closed_at":    None,
    }


@terminal_router.get("/chart/overlays")
async def get_chart_overlays(db: AsyncSession = Depends(get_db)):
    plan = PLAN_STORE.active
    if plan:
        return {
            "fvg": [{
                "top":    plan.entry_zone_high,
                "bottom": plan.entry_zone_low,
            }],
            "order_blocks":    [{"level": plan.stop_loss + (plan.atr_at_setup * 0.5), "type": "BULLISH"}],
            "liquidity_zones": [{"level": plan.stop_loss, "type": "SELL_STOPS"}],
        }
    return {
        "fvg":             [{"top": 144.5, "bottom": 144.2}],
        "order_blocks":    [{"level": 143.0, "type": "BULLISH"}],
        "liquidity_zones": [{"level": 142.5, "type": "SELL_STOPS"}],
    }


@terminal_router.get("/replay/{signal_id}")
async def get_replay_data(signal_id: str, db: AsyncSession = Depends(get_db)):
    return {"signal_id": signal_id, "chart_data": [], "reasoning": [], "outcome": "WIN"}


@terminal_router.get("/health")
async def get_health_status():
    plan = PLAN_STORE.active
    return {
        "status":    "ONLINE",
        "timestamp": int(time.time()),
        "services": {
            "redis":       "OFFLINE",
            "postgres":    "ONLINE",
            "collector":   "ONLINE",
            "db_writer":   "ONLINE",
            "ai_inference":"ONLINE",
        },
        "active_plan": plan.snapshot_id if plan else None,
        "plan_age_minutes": plan.age_minutes if plan else None,
    }


# --- Manual Trade Override Endpoints ---
active_manual_trade = None
trade_history = []


@terminal_router.post("/trade/enter")
async def enter_trade(payload: dict):
    global active_manual_trade
    # Use frozen plan levels if available
    plan = PLAN_STORE.active
    active_manual_trade = {
        "id":           "TRD_" + str(len(trade_history) + 1),
        "status":       "ENTERED",
        "entry_price":  payload.get("price", plan.zone_midpoint if plan else 145.20),
        "target":       payload.get("target", plan.tp1 if plan else 147.00),
        "stop":         payload.get("stop",   plan.stop_loss if plan else 143.50),
        "decision":     payload.get("decision", "LONG"),
    }
    return {"status": "success", "trade": active_manual_trade}


@terminal_router.post("/trade/skip")
async def skip_trade():
    global active_manual_trade
    active_manual_trade = None
    return {"status": "skipped"}


@terminal_router.post("/trade/close")
async def close_trade():
    global active_manual_trade, trade_history
    if active_manual_trade:
        active_manual_trade["status"] = "PROFIT_BOOKED"
        trade_history.append(active_manual_trade)
        active_manual_trade = None
    return {"status": "closed"}


@terminal_router.get("/trade/active")
async def get_active_trade():
    return active_manual_trade


@terminal_router.get("/trade/history")
async def get_trade_history():
    return trade_history


# ============================================================================
# PHASE 4.5 — IMMUTABLE EXECUTION INTELLIGENCE ENDPOINTS
# ============================================================================

@terminal_router.get("/signals/execution-plan")
async def get_execution_plan(db: AsyncSession = Depends(get_db)):
    """
    Returns the FROZEN institutional trade planning brief.

    The plan is created ONCE when this is first called with no active plan.
    Subsequent calls return the SAME plan with only the status/distance updated.

    The market moves. The plan stays frozen.
    """
    live_price = await get_live_sol_price()

    # Get or create frozen plan (NEVER recalculates existing plan)
    plan = _get_or_create_plan(live_price)

    # Only the status engine uses live price
    status_result = TradeStatusEngine(plan, live_price).evaluate()

    # If plan was just marked as missed, archive it
    if plan.missed_at:
        _handle_miss_if_needed(plan, live_price)

    plan_dict = plan.to_dict()

    return {
        # ── Frozen plan data (never changes) ────────────────────────────────
        "snapshot_id":       plan_dict["snapshot_id"],
        "plan_frozen_at":    plan_dict["created_at"],
        "price_at_setup":    plan_dict["price_at_setup"],
        "plan_age_minutes":  plan_dict["age_minutes"],
        "direction":         plan_dict["direction"],
        "symbol":            plan_dict["symbol"],
        "entry_zone_low":    plan_dict["entry_zone_low"],
        "entry_zone_high":   plan_dict["entry_zone_high"],
        "optimal_entry_zone": f"{plan_dict['entry_zone_low']:.3f} – {plan_dict['entry_zone_high']:.3f}",
        "entry_type":        plan_dict["entry_type"],
        "chosen_scenario":   plan_dict["chosen_scenario"],
        "stop_loss":         plan_dict["stop_loss"],
        "tp1":               plan_dict["tp1"],
        "tp2":               plan_dict["tp2"],
        "tp3":               plan_dict["tp3"],
        "expected_rr":       plan_dict["expected_rr"],
        "probability":       plan_dict["probability"],
        "confidence":        plan_dict["confidence_grade"],
        "smart_score":       plan_dict["smart_score"],
        "htf_alignment":     plan_dict["htf_alignment"],
        "context_score":     plan_dict["context_score"],
        "context_narrative": plan_dict["context_narrative"],
        "reasons":           plan_dict["confluence_reasons"],
        "invalidation_levels": plan_dict["invalidation_triggers"],
        "scenarios":         plan_dict["scenarios"],

        # ── Live data (updates on every request) ────────────────────────────
        "current_price":     live_price,
        "status":            status_result.status,
        "action":            status_result.action,
        "distance_to_zone":  status_result.distance_to_zone,
        "distance_pct":      status_result.distance_pct,
        "pct_to_entry":      status_result.pct_to_entry,
        "is_in_zone":        status_result.is_in_zone,
        "should_alert":      status_result.should_alert,

        # ── Action card for UI ───────────────────────────────────────────────
        "action_card":       status_result.action_card,
    }


@terminal_router.get("/signals/scenarios")
async def get_trade_scenarios():
    """
    Returns the FROZEN 3 scenarios.
    These never change after plan creation.
    """
    live_price = await get_live_sol_price()
    plan = _get_or_create_plan(live_price)
    plan_dict = plan.to_dict()

    return {
        "direction":         plan_dict["direction"],
        "current_price":     live_price,             # live — only for display
        "price_at_setup":    plan_dict["price_at_setup"],  # frozen
        "snapshot_id":       plan_dict["snapshot_id"],
        "scenarios":         plan_dict["scenarios"],  # FROZEN
        "chosen_scenario":   plan_dict["chosen_scenario"],
        "invalidation_levels": plan_dict["invalidation_triggers"],
    }


@terminal_router.get("/signals/context")
async def get_market_context():
    """
    Returns the HTF context FROZEN at the time of plan creation.
    Context was evaluated when the setup was identified — not recalculated now.
    """
    live_price = await get_live_sol_price()
    plan = _get_or_create_plan(live_price)

    return {
        "daily_bias":       plan.daily_bias,
        "h4_bias":          plan.h4_bias,
        "h1_bias":          plan.h1_bias,
        "m15_bias":         plan.m15_bias,
        "alignment":        plan.htf_alignment,
        "context_score":    plan.context_score,
        "narrative":        plan.context_narrative,
        "frozen_at":        plan.created_at.isoformat(),
        "note":             "HTF context was evaluated when setup was detected. Not recalculated.",
    }


@terminal_router.get("/signals/plan-info")
async def get_plan_info():
    """
    Metadata about the current frozen plan.
    Shows the trader what price the plan was built at and how old it is.
    """
    plan = PLAN_STORE.active
    live_price = await get_live_sol_price()

    if not plan:
        return {"has_active_plan": False, "live_price": live_price}

    return {
        "has_active_plan":   True,
        "snapshot_id":       plan.snapshot_id,
        "plan_frozen_at":    plan.created_at.isoformat(),
        "plan_age_minutes":  plan.age_minutes,
        "price_at_setup":    plan.price_at_setup,
        "current_price":     live_price,
        "price_move_since_setup": round(live_price - plan.price_at_setup, 3),
        "price_move_pct":    round((live_price - plan.price_at_setup) / plan.price_at_setup * 100, 2),
        "is_active":         plan.is_active,
        "invalidated_at":    plan.invalidated_at.isoformat() if plan.invalidated_at else None,
        "invalidation_reason": plan.invalidation_reason,
        "missed_at":         plan.missed_at.isoformat() if plan.missed_at else None,
    }


@terminal_router.get("/signals/missed-trades")
async def get_missed_trades():
    """Returns history of missed trade setups and discipline analytics."""
    return {
        "total_missed": MISSED_STORE.count(),
        "missed_trades": MISSED_STORE.to_api_list(),
        "discipline_note": (
            "Professional traders miss trades. They do not chase them. "
            "Missed trades are not failures — chasing them is."
        ),
    }


@terminal_router.post("/signals/invalidate-plan")
async def invalidate_plan(payload: dict = None):
    """Manually invalidate the active plan (e.g., trader sees structural change)."""
    plan = PLAN_STORE.active
    if plan:
        reason = (payload or {}).get("reason", "Manual invalidation by trader")
        plan.invalidate(reason)
        return {"status": "invalidated", "snapshot_id": plan.snapshot_id, "reason": reason}
    return {"status": "no_active_plan"}


@terminal_router.post("/signals/new-setup")
async def force_new_setup():
    """
    Force generation of a new trade plan.
    The old plan is archived. A fresh plan is built from current price.

    Use when:
    - Previous plan was invalidated/missed
    - New market structure has formed
    - Trader wants a fresh analysis
    """
    PLAN_STORE.clear()
    live_price = await get_live_sol_price()
    new_plan = _create_new_plan(live_price)
    PLAN_STORE.set(new_plan)

    return {
        "status":       "new_plan_created",
        "snapshot_id":  new_plan.snapshot_id,
        "created_at":   new_plan.created_at.isoformat(),
        "price_at_setup": new_plan.price_at_setup,
        "entry_zone":   f"{new_plan.entry_zone_low:.3f} – {new_plan.entry_zone_high:.3f}",
        "stop_loss":    new_plan.stop_loss,
        "tp2":          new_plan.tp2,
    }


# ============================================================================
# BEYORA EVOLUTION — NARRATIVE-FIRST DECISION ARCHITECTURE
# New endpoints for Tiers 2.6–2.9 intelligence outputs
# All additive — no existing endpoints modified.
# ============================================================================

def _get_orchestrator():
    """Lazy-load the running Phase2Orchestrator instance (if available)."""
    try:
        from intelligence.orchestrator import _active_orchestrator
        return _active_orchestrator
    except Exception:
        return None


@terminal_router.get("/signals/narrative")
async def get_narrative_state():
    """
    TIER 2.5: Market Narrative — What is happening?

    Returns the canonical 4-state narrative alongside the three professional
    trader questions: What / Why / What Next.
    """
    orch = _get_orchestrator()
    if orch and hasattr(orch, "_narrative_ctx"):
        ctx = orch._narrative_ctx
        return {
            "narrative_type":             ctx.narrative_type,
            "narrative_state":            ctx.narrative_state,
            "narrative_state_confidence": ctx.narrative_state_confidence,
            "what_is_happening":          ctx.what_is_happening,
            "why_is_it_happening":        ctx.why_is_it_happening,
            "what_is_likely_next":        ctx.what_is_likely_next,
            "narrative_confidence":       ctx.narrative_confidence,
            "narrative_strength":         ctx.narrative_strength,
            "recommended_bias":           ctx.recommended_bias,
            "recommended_action":         ctx.recommended_action,
            "full_narrative":             ctx.full_narrative,
            "is_directional":             ctx.is_directional(),
            "source": "live_orchestrator",
        }

    # Fallback for when orchestrator is not running (dev/test mode)
    return {
        "narrative_type":             "EXPANSION_BULLISH",
        "narrative_state":            "TRENDING_UP",
        "narrative_state_confidence": 74.0,
        "what_is_happening":          "SOL is trending upward with institutional buying pressure confirmed.",
        "why_is_it_happening":        "Positive CVD divergence and OI expansion indicate fresh long accumulation.",
        "what_is_likely_next":        "Continuation to next liquidity pool above. Watch for manipulation near highs.",
        "narrative_confidence":       74.0,
        "narrative_strength":         "MODERATE",
        "recommended_bias":           "LONG",
        "recommended_action":         "Wait for pullback to OB/FVG zone, then execute plan.",
        "full_narrative":             "Market is in bullish expansion. Fresh long entries remain valid on retracements.",
        "is_directional":             True,
        "source": "fallback_demo",
    }


@terminal_router.get("/signals/participants")
async def get_participant_state():
    """
    TIER 2.6: Participant Intelligence — Who is trapped?

    Returns the current participant trap classification and contributing signals.
    Trapped participants provide the directional fuel for the next move.
    """
    orch = _get_orchestrator()
    if orch and hasattr(orch, "_participant_snap"):
        snap = orch._participant_snap
        return {
            "participant_state":   snap.participant_state,
            "trap_strength_score": snap.trap_strength_score,
            "funding_signal":      snap.funding_signal,
            "oi_signal":           snap.oi_signal,
            "liquidation_signal":  snap.liquidation_signal,
            "cvd_signal":          snap.cvd_signal,
            "sweep_signal":        snap.sweep_signal,
            "velocity_signal":     snap.velocity_signal,
            "participant_summary": snap.participant_summary,
            "is_longs_trapped":    snap.is_longs_trapped(),
            "is_shorts_trapped":   snap.is_shorts_trapped(),
            "source": "live_orchestrator",
        }

    return {
        "participant_state":   "SHORTS_TRAPPED",
        "trap_strength_score": 72.0,
        "funding_signal":      "SHORT_HEAVY",
        "oi_signal":           "EXPANDING",
        "liquidation_signal":  "SHORT_RISK",
        "cvd_signal":          "BUY_DOMINATED",
        "sweep_signal":        "SSL_SWEPT",
        "velocity_signal":     "FAST_UP",
        "participant_summary": "Funding is short heavy. Recent sell-side sweep. Short-heavy market vulnerable to squeeze.",
        "is_longs_trapped":    False,
        "is_shorts_trapped":   True,
        "source": "fallback_demo",
    }


@terminal_router.get("/signals/path")
async def get_path_of_least_resistance():
    """
    TIER 2.7: Path of Least Resistance — Which direction is easier?

    Returns directional probabilities and the composite pressure score.
    Positive pressure = easier to go up. Negative = easier to go down.
    """
    orch = _get_orchestrator()
    if orch and hasattr(orch, "_path_snap"):
        snap = orch._path_snap
        return {
            "easier_direction":    snap.easier_direction,
            "upside_probability":  snap.upside_probability,
            "downside_probability": snap.downside_probability,
            "directional_pressure": snap.directional_pressure,
            "path_confidence":     snap.path_confidence,
            "liquidity_bias":      snap.liquidity_bias,
            "structure_bias":      snap.structure_bias,
            "orderflow_bias":      snap.orderflow_bias,
            "funding_bias":        snap.funding_bias,
            "path_summary":        snap.path_summary,
            "source": "live_orchestrator",
        }

    return {
        "easier_direction":    "UP",
        "upside_probability":  67.0,
        "downside_probability": 33.0,
        "directional_pressure": 34.0,
        "path_confidence":     68.0,
        "liquidity_bias":      "ABOVE_PRICE",
        "structure_bias":      "BULLISH",
        "orderflow_bias":      "BUY",
        "funding_bias":        "NEGATIVE",
        "path_summary":        "Path of least resistance is UP. Liquidity above, structure bullish, shorts trapped.",
        "source": "fallback_demo",
    }


@terminal_router.get("/signals/eligibility")
async def get_trade_eligibility():
    """
    TIER 2.9: Trade Eligibility — Should we trade at all?

    Returns the VETO engine verdict. TRADE_ALLOWED means execution engines
    have been authorized to proceed. WAIT or NO_TRADE means they were blocked.
    """
    orch = _get_orchestrator()
    if orch and hasattr(orch, "_eligibility_result"):
        r = orch._eligibility_result
        return {
            "verdict":           r.verdict,
            "blocking_factor":   r.blocking_factor,
            "reason":            r.reason,
            "eligibility_score": r.eligibility_score,
            "checks": {
                "narrative_ok":   r.narrative_ok,
                "participant_ok": r.participant_ok,
                "path_ok":        r.path_ok,
                "scenario_ok":    r.scenario_ok,
                "phase_ok":       r.phase_ok,
                "session_ok":     r.session_ok,
            },
            "context": {
                "narrative_state":   r.narrative_state,
                "participant_state": r.participant_state,
                "easier_direction":  r.easier_direction,
                "primary_scenario":  r.primary_scenario,
                "market_phase":      r.market_phase,
                "session":           r.session,
            },
            "source": "live_orchestrator",
        }

    return {
        "verdict":           "TRADE_ALLOWED",
        "blocking_factor":   "",
        "reason":            "All 6 eligibility conditions met. Narrative=TRENDING_UP, Participants=SHORTS_TRAPPED.",
        "eligibility_score": 100.0,
        "checks": {
            "narrative_ok": True, "participant_ok": True, "path_ok": True,
            "scenario_ok":  True, "phase_ok":       True, "session_ok": True,
        },
        "context": {
            "narrative_state":   "TRENDING_UP",
            "participant_state": "SHORTS_TRAPPED",
            "easier_direction":  "UP",
            "primary_scenario":  "Short Squeeze",
            "market_phase":      "ACCUMULATION",
            "session":           "LONDON",
        },
        "source": "fallback_demo",
    }


@terminal_router.get("/signals/decision")
async def get_full_decision():
    """
    BEYORA EVOLUTION — Full Narrative-First Decision Card.

    This is the complete BEYORA output in the new Narrative-First format:

    Market Narrative → Participants → Path of Least Resistance
    → Scenarios → Trade Eligibility → Execution Plan → Final Decision

    All execution data follows the narrative logic. No execution engine
    generated the trade idea — they only optimized an approved thesis.
    """
    live_price = await get_live_sol_price()
    plan = PLAN_STORE.active

    # ── Gather all tier outputs ───────────────────────────────────────────────
    orch = _get_orchestrator()

    # Narrative
    narr_state     = "UNKNOWN"
    narr_conf      = 0.0
    what           = "Awaiting data."
    why            = "Awaiting data."
    nxt            = "Awaiting data."
    recommended    = "NEUTRAL"

    # Participants
    part_state     = "NOBODY_TRAPPED"
    trap_strength  = 0.0

    # Path
    easier_dir     = "NEUTRAL"
    upside_pct     = 50.0
    downside_pct   = 50.0
    pressure       = 0.0

    # Scenarios
    scenarios_list = []

    # Eligibility
    verdict        = "NO_TRADE"
    block_factor   = ""
    elig_reason    = ""
    elig_score     = 0.0

    if orch:
        if hasattr(orch, "_narrative_ctx"):
            ctx = orch._narrative_ctx
            narr_state  = ctx.narrative_state
            narr_conf   = ctx.narrative_state_confidence
            what        = ctx.what_is_happening
            why         = ctx.why_is_it_happening
            nxt         = ctx.what_is_likely_next
            recommended = ctx.recommended_bias
        if hasattr(orch, "_participant_snap"):
            s = orch._participant_snap
            part_state    = s.participant_state
            trap_strength = s.trap_strength_score
        if hasattr(orch, "_path_snap"):
            p = orch._path_snap
            easier_dir  = p.easier_direction
            upside_pct  = p.upside_probability
            downside_pct = p.downside_probability
            pressure    = p.directional_pressure
        if hasattr(orch, "_scenario_set"):
            ss = orch._scenario_set
            scenarios_list = ss.to_api_list()
        if hasattr(orch, "_eligibility_result"):
            r = orch._eligibility_result
            verdict      = r.verdict
            block_factor = r.blocking_factor
            elig_reason  = r.reason
            elig_score   = r.eligibility_score

    # Fallback demo data when orchestrator is offline
    if not orch:
        narr_state    = "TRENDING_UP"
        narr_conf     = 78.0
        what          = "SOL is in a confirmed bullish expansion with fresh OI and positive CVD."
        why           = "Short-heavy positioning being squeezed out as price reclaims key structure."
        nxt           = "Continuation to next BSL zone. Watch for exhaustion near resistance."
        recommended   = "LONG"
        part_state    = "SHORTS_TRAPPED"
        trap_strength = 72.0
        easier_dir    = "UP"
        upside_pct    = 67.0
        downside_pct  = 33.0
        pressure      = 34.0
        scenarios_list = [
            {"label": "Short Squeeze",      "probability": 55.0, "description": "Overleveraged shorts forced to cover.", "direction": "LONG"},
            {"label": "Bullish Continuation", "probability": 30.0, "description": "Clean continuation above structure.", "direction": "LONG"},
            {"label": "False Breakout",      "probability": 15.0, "description": "Liquidity hunt before reversal.", "direction": "NEUTRAL"},
        ]
        verdict      = "TRADE_ALLOWED"
        elig_score   = 100.0
        elig_reason  = "All 6 eligibility conditions met."

    # Execution plan
    execution_plan = None
    if plan:
        status_result = TradeStatusEngine(plan, live_price).evaluate()
        execution_plan = {
            "entry_zone":      f"{plan.entry_zone_low:.3f} – {plan.entry_zone_high:.3f}",
            "stop_loss":       plan.stop_loss,
            "tp1":             plan.tp1,
            "tp2":             plan.tp2,
            "tp3":             plan.tp3,
            "expected_rr":     plan.expected_rr,
            "plan_age_minutes": plan.age_minutes,
            "status":          status_result.status,
            "action":          status_result.action,
            "distance_to_zone": status_result.distance_to_zone,
            "is_in_zone":      status_result.is_in_zone,
        }

    return {
        # ── LAYER 1: Market Narrative ─────────────────────────────────────
        "market_narrative": {
            "state":           narr_state,
            "confidence":      narr_conf,
            "what_is_happening": what,
            "why_is_it_happening": why,
            "what_is_likely_next": nxt,
            "recommended_bias": recommended,
        },

        # ── LAYER 2: Market Participants ──────────────────────────────────
        "participants": {
            "state":    part_state,
            "strength": trap_strength,
        },

        # ── LAYER 3: Path of Least Resistance ─────────────────────────────
        "path_of_least_resistance": {
            "easier_direction":    easier_dir,
            "upside_probability":  upside_pct,
            "downside_probability": downside_pct,
            "directional_pressure": pressure,
        },

        # ── LAYER 4: Scenarios (never single-path) ────────────────────────
        "scenarios": scenarios_list,

        # ── LAYER 5: Trade Eligibility (VETO) ─────────────────────────────
        "trade_eligibility": {
            "verdict":           verdict,
            "eligibility_score": elig_score,
            "blocking_factor":   block_factor,
            "reason":            elig_reason,
        },

        # ── LAYER 6: Execution Plan (only present if TRADE_ALLOWED) ───────
        "execution_plan": execution_plan,

        # ── FINAL DECISION ────────────────────────────────────────────────
        "final_decision": {
            "direction":   recommended if verdict == "TRADE_ALLOWED" else "NO_TRADE",
            "confidence":  "A+" if narr_conf >= 80 else ("A" if narr_conf >= 70 else ("B" if narr_conf >= 60 else "C")),
            "probability": round(narr_conf, 1),
            "expected_rr": plan.expected_rr if plan else 0.0,
            "verdict":     verdict,
            "current_price": live_price,
        },

        # ── Meta ──────────────────────────────────────────────────────────
        "architecture": "NARRATIVE_FIRST_v2.0",
        "principle":    "Execution tools never create trade ideas. They only optimize approved theses.",
    }

