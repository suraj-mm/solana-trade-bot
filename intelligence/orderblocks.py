"""
Order Block Engine.

BEYORA PHASE X REBUILD:
Replaces retail 'last candle before move' logic with quantified institutional evidence.
Validates Order Blocks using:
- Volumetric Displacement
- Volume Expansion
- Absorption Signatures (Delta Divergence)
- CVD (Cumulative Volume Delta) Confirmation
- Open Interest Participation

Fetches state directly from Redis SharedMarketSnapshot.
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any, Dict

from state_manager.redis_snapshot import SharedMarketSnapshot

logger = logging.getLogger(__name__)


class OrderBlockEngine:
    """
    Detects highly validated institutional Order Blocks using flow metrics.
    """

    def __init__(self, snapshot: SharedMarketSnapshot) -> None:
        """
        Initialize OrderBlockEngine with Redis state layer.
        """
        self.snapshot = snapshot

    async def process_latest(self, timeframe: str = "15m") -> Dict[str, Any]:
        """
        Evaluate the active market state for institutional Order Block creation.
        """
        state = await self.snapshot.get_snapshot(timeframe)
        
        ohlcv = state.get("ohlcv", {})
        cvd = state.get("cvd", {})
        oi = state.get("oi", {})
        orderbook = state.get("orderbook", {})
        
        # If state is empty, we cannot compute
        if not ohlcv or not cvd or not oi:
            return {"status": "AWAITING_STATE"}
            
        try:
            # We need a swing sequence. Let's assume c2 is the origin, c1 is displacement, c0 is current.
            c2_close = float(ohlcv.get("c2_close", 0))
            c2_open = float(ohlcv.get("c2_open", 0))
            c2_high = float(ohlcv.get("c2_high", 0))
            c2_low = float(ohlcv.get("c2_low", 0))
            
            c1_close = float(ohlcv.get("c1_close", 0))
            c1_open = float(ohlcv.get("c1_open", 0))
            
            c1_vol = float(ohlcv.get("c1_volume", 0))
            avg_vol = float(ohlcv.get("avg_volume_20", 1))
            
            c2_cvd_delta = float(cvd.get("c2_delta", 0))
            c1_cvd_delta = float(cvd.get("c1_delta", 0))
            
            c1_oi_delta = float(oi.get("c1_delta", 0))
            atr = float(ohlcv.get("atr_14", 1))
        except (ValueError, TypeError):
            logger.warning("Invalid numerical state in Redis Snapshot.")
            return {"status": "ERROR"}

        # 1. Base Structure Check (Displacement)
        ob_type = None
        block_level = 0.0
        
        is_origin_down = c2_close < c2_open
        is_origin_up = c2_close > c2_open
        
        bullish_displacement = c1_close - c2_low
        bearish_displacement = c2_high - c1_close
        
        if is_origin_down and c1_close > c2_high and bullish_displacement > atr:
            ob_type = "BULLISH_OB"
            block_level = c2_high
        elif is_origin_up and c1_close < c2_low and bearish_displacement > atr:
            ob_type = "BEARISH_OB"
            block_level = c2_low

        if not ob_type:
            return {"status": "NO_OB"}
            
        # 2. Volume Expansion during displacement
        vol_expansion = c1_vol / avg_vol
        if vol_expansion < 1.2:
            return {"status": "REJECTED_LOW_VOLUME"}
            
        # 3. Absorption Check at Origin (Delta Divergence)
        # For a bullish OB, the origin down candle (c2) should show positive or less negative delta than expected
        # indicating limit buyers absorbing market selling.
        absorption = False
        if ob_type == "BULLISH_OB" and c2_cvd_delta > -100: # Heuristic for absorption
            absorption = True
        elif ob_type == "BEARISH_OB" and c2_cvd_delta < 100:
            absorption = True
            
        if not absorption:
            return {"status": "REJECTED_NO_ABSORPTION"}
            
        # 4. Delta Confirmation during displacement
        if ob_type == "BULLISH_OB" and c1_cvd_delta <= 0:
            return {"status": "REJECTED_CVD_DIVERGENCE"}
        if ob_type == "BEARISH_OB" and c1_cvd_delta >= 0:
            return {"status": "REJECTED_CVD_DIVERGENCE"}
            
        # 5. Open Interest Participation
        if c1_oi_delta <= 0:
            return {"status": "REJECTED_OI_DECREASE"}
            
        logger.info(f"INSTITUTIONAL {ob_type} VERIFIED. Level: {block_level}, VolX: {vol_expansion:.2f}")
        
        return {
            "status": "VALIDATED",
            "ob_type": ob_type,
            "block_level": block_level,
            "volume_expansion": vol_expansion,
            "cvd_delta": c1_cvd_delta,
            "oi_delta": c1_oi_delta,
            "absorption_detected": True
        }
