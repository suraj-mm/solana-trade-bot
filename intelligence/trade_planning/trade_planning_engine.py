"""
Trade Planning Engine — Phase X Rebuild
=======================================
Transforms raw institutional signals into executable, scenario-based Trade Plans.

BEYORA PHASE X REBUILD:
- Signal Generator -> Trade Planner.
- Implements Dynamic Volatility-Aware Stop Placement (ATR + Structure).
- Implements Dynamic Liquidity-Aware Target Placement.
- Volume Profile Integration for Optimal Entry Zones.
- Eliminates rigid RR targets.
"""
import logging
from typing import Dict, Any

from state_manager.redis_snapshot import SharedMarketSnapshot
from intelligence.trade_planning.trade_plan import TradePlan, TradePlanSet, PLAN_AGGRESSIVE, PLAN_BALANCED, PLAN_CONSERVATIVE, ENTRY_LIMIT, ENTRY_MARKET, ENTRY_STOP_LIMIT

logger = logging.getLogger(__name__)

class TradePlanningEngine:
    """
    Builds execution scenarios (Trade Plans) based on quantified structural signals
    and real-time orderbook/volume profile context.
    """

    def __init__(self, snapshot: SharedMarketSnapshot):
        self.snapshot = snapshot

    async def generate_plans(self, signal: Dict[str, Any], timeframe: str = "15m") -> TradePlanSet:
        """
        Takes a validated institutional signal and generates Aggressive, Balanced, 
        and Conservative trade execution plans.
        """
        state = await self.snapshot.get_snapshot(timeframe)
        
        ohlcv = state.get("ohlcv", {})
        orderbook = state.get("orderbook", {})
        
        # 1. Extract context
        atr = float(ohlcv.get("atr_14", 1.0))
        poc = float(ohlcv.get("volume_profile_poc", 0.0))
        vah = float(ohlcv.get("volume_profile_vah", 0.0))
        val = float(ohlcv.get("volume_profile_val", 0.0))
        
        direction = signal.get("direction", "NONE")
        if direction not in ("LONG", "SHORT"):
            return TradePlanSet(direction="NONE")
            
        base_level = float(signal.get("level", 0.0))
        
        # 2. Dynamic Stop Placement (Volatility + Structure)
        # We don't use arbitrary %. We use ATR padding beyond the structural invalidation point.
        stop_padding = atr * 1.5
        if direction == "LONG":
            base_stop = base_level - stop_padding
        else:
            base_stop = base_level + stop_padding

        # 3. Liquidity-Aware Targets (Volume Profile / Naked POCs)
        # Targets are pushed to the next structural liquidity or Volume Node
        if direction == "LONG":
            tp1 = vah if vah > base_level else base_level + (atr * 2)
            tp2 = tp1 + (atr * 3) # Placeholder for next HTF liquidity
        else:
            tp1 = val if val < base_level and val > 0 else base_level - (atr * 2)
            tp2 = tp1 - (atr * 3)

        # 4. Scenario Planning: Build the 3 Plans
        
        # AGGRESSIVE: Enter exactly at the signal level (e.g. FVG / OB top)
        agg_entry = base_level
        agg_plan = TradePlan(
            plan_type=PLAN_AGGRESSIVE,
            direction=direction,
            entry_price=agg_entry,
            entry_type=ENTRY_LIMIT,
            stop_loss=base_stop,
            stop_basis="ATR_BELOW_STRUCTURE",
            tp1=tp1,
            tp1_basis="VALUE_AREA_EDGE",
            tp2=tp2,
            tp2_basis="HTF_LIQUIDITY",
            risk_amount_pct=0.5, # Reduced risk for aggressive entries
            retest_required=False,
            plan_grade="B"
        )
        
        # BALANCED: Enter at POC if it aligns, or midpoint of the zone
        bal_entry = poc if poc > 0 and (
            (direction == "LONG" and poc < agg_entry and poc > base_stop) or 
            (direction == "SHORT" and poc > agg_entry and poc < base_stop)
        ) else (agg_entry + base_stop) / 2
        
        bal_plan = TradePlan(
            plan_type=PLAN_BALANCED,
            direction=direction,
            entry_price=bal_entry,
            entry_type=ENTRY_LIMIT,
            stop_loss=base_stop,
            stop_basis="ATR_BELOW_STRUCTURE",
            tp1=tp1,
            tp1_basis="VALUE_AREA_EDGE",
            tp2=tp2,
            tp2_basis="HTF_LIQUIDITY",
            risk_amount_pct=1.0,
            retest_required=True, # Require a retest of the zone
            plan_grade="A"
        )
        
        # CONSERVATIVE: Wait for confirmation (Stop Limit entry past a local pivot)
        cons_entry = agg_entry + (atr * 0.5) if direction == "LONG" else agg_entry - (atr * 0.5)
        cons_plan = TradePlan(
            plan_type=PLAN_CONSERVATIVE,
            direction=direction,
            entry_price=cons_entry,
            entry_type=ENTRY_STOP_LIMIT,
            stop_loss=base_stop,
            stop_basis="ATR_BELOW_STRUCTURE",
            tp1=tp1,
            tp1_basis="VALUE_AREA_EDGE",
            tp2=tp2,
            tp2_basis="HTF_LIQUIDITY",
            risk_amount_pct=1.5, # Higher size for confirmed momentum
            retest_required=True,
            plan_grade="A+"
        )
        
        logger.info(f"Generated Trade Plans for {direction} at {base_level}")
        
        return TradePlanSet(
            direction=direction,
            aggressive=agg_plan,
            balanced=bal_plan,
            conservative=cons_plan,
            best_plan=PLAN_BALANCED,
            timestamp=int(state.get("timestamp", 0))
        )
