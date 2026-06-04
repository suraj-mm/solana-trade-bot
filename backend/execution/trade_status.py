"""
Trade Status Engine — Phase 4.5 (Architectural Fix)
=====================================================
The ONLY component that uses live price.

Takes a FROZEN TradePlanSnapshot + current live price and produces:
  - Current status (WAITING | IN_ZONE | MISSED | INVALIDATED)
  - Action for the trader (WAIT | ENTER NOW | TRADE MISSED | DO NOT TRADE)
  - Distance metrics (how far is price from the zone)

This is deliberately separated from the plan itself so the plan stays frozen.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Optional

from backend.execution.trade_snapshot import TradePlanSnapshot

logger = logging.getLogger(__name__)

# ── Status constants ─────────────────────────────────────────────────────────
STATUS_WAITING       = "WAITING_FOR_RETEST"
STATUS_APPROACHING   = "APPROACHING_ZONE"
STATUS_IN_ZONE       = "PRICE_IN_ZONE"
STATUS_MISSED        = "TRADE_MISSED"
STATUS_INVALIDATED   = "INVALIDATED"
STATUS_ACTIVE        = "TRADE_ACTIVE"

# ── Action constants ─────────────────────────────────────────────────────────
ACTION_WAIT          = "WAIT"
ACTION_MONITOR       = "MONITOR"
ACTION_ENTER         = "ENTER NOW"
ACTION_MISSED        = "TRADE MISSED"
ACTION_DO_NOT_TRADE  = "DO NOT TRADE"

# Configuration
APPROACHING_THRESHOLD_PCT = 0.008   # within 0.8% of zone = "approaching"
MISS_THRESHOLD_PCT        = 0.015   # if price ran >1.5% past zone top → MISSED (for LONG)


@dataclass
class TradeStatus:
    """
    Current status of a frozen plan evaluated against live price.

    Only this object uses live_price. The plan itself is frozen.
    """
    plan: TradePlanSnapshot

    # Status
    status: str
    action: str

    # Live context
    live_price: float
    distance_to_zone: float          # positive = price is ABOVE zone (for LONG = waiting)
    distance_pct: float              # as percentage
    pct_to_entry: str                # e.g. "-1.8% to zone" or "+0.2% (in zone)"

    # Flags
    is_in_zone: bool
    is_missed: bool
    is_invalidated: bool
    should_alert: bool               # True only when in zone (action = ENTER NOW)

    # Action card data for UI
    action_card: dict


@dataclass
class MissedTradeRecord:
    """Persisted record of a trade the system chose not to chase."""
    snapshot_id: str
    direction: str
    zone_low: float
    zone_high: float
    missed_price: float              # price when miss was declared
    price_ran_to: float             # how far price went without us
    missed_at: str
    would_have_been_profitable: bool


class TradeStatusEngine:
    """
    Evaluates the live status of a frozen plan.

    Called on every API request (fast — no heavy calculation).
    The plan is read-only.
    """

    def __init__(self, plan: TradePlanSnapshot, live_price: float):
        self.plan = plan
        self.live_price = live_price

    def evaluate(self) -> TradeStatus:
        plan = self.plan
        p    = self.live_price

        # ── 0. Guard: already dead plan ──────────────────────────────────────
        if not plan.is_active:
            if plan.missed_at:
                return self._build_status(
                    status=STATUS_MISSED,
                    action=ACTION_MISSED,
                    is_in_zone=False,
                    is_missed=True,
                    is_invalidated=False,
                    should_alert=False,
                )
            return self._build_status(
                status=STATUS_INVALIDATED,
                action=ACTION_DO_NOT_TRADE,
                is_in_zone=False,
                is_missed=False,
                is_invalidated=True,
                should_alert=False,
            )

        # ── 1. Hard invalidation check ────────────────────────────────────────
        # If price breaks the hard stop level → plan is dead.
        # GRACE PERIOD: Skip SL check for first 60s — avoids false invalidation
        # from stale cached prices on startup before first live tick arrives.
        plan_age_seconds = (plan.age_minutes or 0) * 60
        sl_grace_active = plan_age_seconds < 60

        if not sl_grace_active:
            if plan.direction == "LONG" and p <= plan.stop_loss:
                plan.invalidate(f"Price {p:.3f} broke stop loss {plan.stop_loss:.3f}")
                return self._build_status(
                    status=STATUS_INVALIDATED,
                    action=ACTION_DO_NOT_TRADE,
                    is_in_zone=False,
                    is_missed=False,
                    is_invalidated=True,
                    should_alert=False,
                )
            if plan.direction == "SHORT" and p >= plan.stop_loss:
                plan.invalidate(f"Price {p:.3f} broke stop loss {plan.stop_loss:.3f}")
                return self._build_status(
                    status=STATUS_INVALIDATED,
                    action=ACTION_DO_NOT_TRADE,
                    is_in_zone=False,
                    is_missed=False,
                    is_invalidated=True,
                    should_alert=False,
                )

        # ── 2. Missed trade check (for LONG) ──────────────────────────────────
        # If price has rallied more than MISS_THRESHOLD above zone_high
        # without ever touching the zone → MISSED (do NOT chase)
        if plan.direction == "LONG":
            miss_level = plan.entry_zone_high * (1 + MISS_THRESHOLD_PCT)
            if p > miss_level and p > plan.price_at_setup:
                plan.mark_missed(
                    f"Price {p:.3f} ran {MISS_THRESHOLD_PCT*100:.1f}%+ above zone "
                    f"({plan.entry_zone_high:.3f}) without retest"
                )
                return self._build_status(
                    status=STATUS_MISSED,
                    action=ACTION_MISSED,
                    is_in_zone=False,
                    is_missed=True,
                    is_invalidated=False,
                    should_alert=False,
                )
        if plan.direction == "SHORT":
            miss_level = plan.entry_zone_low * (1 - MISS_THRESHOLD_PCT)
            if p < miss_level and p < plan.price_at_setup:
                plan.mark_missed(
                    f"Price {p:.3f} dropped {MISS_THRESHOLD_PCT*100:.1f}%+ below zone "
                    f"({plan.entry_zone_low:.3f}) without retest"
                )
                return self._build_status(
                    status=STATUS_MISSED,
                    action=ACTION_MISSED,
                    is_in_zone=False,
                    is_missed=True,
                    is_invalidated=False,
                    should_alert=False,
                )

        # ── 3. In zone check ──────────────────────────────────────────────────
        if plan.entry_zone_low <= p <= plan.entry_zone_high:
            return self._build_status(
                status=STATUS_IN_ZONE,
                action=ACTION_ENTER,
                is_in_zone=True,
                is_missed=False,
                is_invalidated=False,
                should_alert=True,
            )

        # ── 4. Approaching check ──────────────────────────────────────────────
        if plan.direction == "LONG":
            dist_to_zone = p - plan.entry_zone_high   # positive = above zone (good for LONG)
            pct          = dist_to_zone / plan.entry_zone_high
            is_approaching = 0 < pct <= APPROACHING_THRESHOLD_PCT
        else:
            dist_to_zone = plan.entry_zone_low - p
            pct          = dist_to_zone / plan.entry_zone_low
            is_approaching = 0 < pct <= APPROACHING_THRESHOLD_PCT

        if is_approaching:
            return self._build_status(
                status=STATUS_APPROACHING,
                action=ACTION_MONITOR,
                is_in_zone=False,
                is_missed=False,
                is_invalidated=False,
                should_alert=False,
            )

        # ── 5. Default: still waiting ─────────────────────────────────────────
        return self._build_status(
            status=STATUS_WAITING,
            action=ACTION_WAIT,
            is_in_zone=False,
            is_missed=False,
            is_invalidated=False,
            should_alert=False,
        )

    def _build_status(
        self,
        status: str,
        action: str,
        is_in_zone: bool,
        is_missed: bool,
        is_invalidated: bool,
        should_alert: bool,
    ) -> TradeStatus:
        plan = self.plan
        p    = self.live_price

        # Distance to zone midpoint
        zone_mid = plan.zone_midpoint
        dist     = round(p - zone_mid, 3)
        dist_pct = round((dist / zone_mid) * 100, 2) if zone_mid else 0.0

        if is_in_zone:
            pct_label = "IN ZONE"
        elif plan.direction == "LONG":
            pct_label = f"+{abs(dist_pct):.1f}% above zone" if dist > 0 else f"{abs(dist_pct):.1f}% below zone"
        else:
            pct_label = f"+{abs(dist_pct):.1f}% below zone" if dist < 0 else f"{abs(dist_pct):.1f}% above zone"

        # Build action card for UI
        action_card = self._build_action_card(status, action, is_in_zone, dist_pct)

        return TradeStatus(
            plan=plan,
            status=status,
            action=action,
            live_price=p,
            distance_to_zone=dist,
            distance_pct=dist_pct,
            pct_to_entry=pct_label,
            is_in_zone=is_in_zone,
            is_missed=is_missed,
            is_invalidated=is_invalidated,
            should_alert=should_alert,
            action_card=action_card,
        )

    def _build_action_card(
        self,
        status: str,
        action: str,
        is_in_zone: bool,
        dist_pct: float,
    ) -> dict:
        """Builds the UI action card data."""
        plan = self.plan
        p    = self.live_price

        if status == STATUS_IN_ZONE:
            return {
                "status":       "ENTER_NOW",
                "color":        "emerald",
                "headline":     "PRICE IN ZONE — ENTER NOW",
                "subline":      f"Confirm entry {plan.entry_zone_low:.3f} – {plan.entry_zone_high:.3f}",
                "show_enter":   True,
                "show_skip":    True,
                "show_new":     False,
                "entry_low":    plan.entry_zone_low,
                "entry_high":   plan.entry_zone_high,
                "stop_loss":    plan.stop_loss,
                "tp1":          plan.tp1,
                "tp2":          plan.tp2,
            }
        elif status == STATUS_APPROACHING:
            return {
                "status":       "APPROACHING",
                "color":        "cyan",
                "headline":     "APPROACHING ZONE — MONITOR",
                "subline":      f"Price {p:.3f} — {abs(dist_pct):.1f}% from zone",
                "show_enter":   False,
                "show_skip":    False,
                "show_new":     False,
                "entry_low":    plan.entry_zone_low,
                "entry_high":   plan.entry_zone_high,
                "stop_loss":    plan.stop_loss,
                "tp1":          plan.tp1,
                "tp2":          plan.tp2,
            }
        elif status == STATUS_WAITING:
            return {
                "status":       "WAITING",
                "color":        "amber",
                "headline":     "WAITING FOR RETEST",
                "subline":      f"Zone: {plan.entry_zone_low:.3f} – {plan.entry_zone_high:.3f} | Price {abs(dist_pct):.1f}% away",
                "show_enter":   False,
                "show_skip":    False,
                "show_new":     False,
                "entry_low":    plan.entry_zone_low,
                "entry_high":   plan.entry_zone_high,
                "stop_loss":    plan.stop_loss,
                "tp1":          plan.tp1,
                "tp2":          plan.tp2,
            }
        elif status == STATUS_MISSED:
            return {
                "status":       "MISSED",
                "color":        "neutral",
                "headline":     "TRADE MISSED — DO NOT CHASE",
                "subline":      plan.missed_reason or "Zone was not hit. Price ran without retest.",
                "show_enter":   False,
                "show_skip":    False,
                "show_new":     True,
                "entry_low":    plan.entry_zone_low,
                "entry_high":   plan.entry_zone_high,
                "stop_loss":    plan.stop_loss,
                "tp1":          plan.tp1,
                "tp2":          plan.tp2,
            }
        else:  # INVALIDATED
            return {
                "status":       "INVALIDATED",
                "color":        "rose",
                "headline":     "SETUP INVALIDATED — DO NOT TRADE",
                "subline":      plan.invalidation_reason or "Structural invalidation detected.",
                "show_enter":   False,
                "show_skip":    False,
                "show_new":     True,
                "entry_low":    plan.entry_zone_low,
                "entry_high":   plan.entry_zone_high,
                "stop_loss":    plan.stop_loss,
                "tp1":          plan.tp1,
                "tp2":          plan.tp2,
            }
