"""
FVG (Fair Value Gap) Engine.

BEYORA PHASE X REBUILD:
Replaces retail 3-candle imbalance logic with quantified institutional evidence.
Validates FVG using:
- Imbalance
- Volume Expansion
- CVD (Cumulative Volume Delta) Confirmation
- Open Interest Participation
- Liquidity / Volatility Context

Fetches state directly from Redis SharedMarketSnapshot.
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any, Dict

from state_manager.redis_snapshot import SharedMarketSnapshot

logger = logging.getLogger(__name__)


class FVGEngine:
    """
    Detects highly validated Fair Value Gaps using institutional flow metrics.
    """

    def __init__(self, snapshot: SharedMarketSnapshot) -> None:
        """
        Initialize FVGEngine with Redis state layer.
        """
        self.snapshot = snapshot
        
    async def process_latest(self, timeframe: str = "15m") -> Dict[str, Any]:
        """
        Evaluate the active market state for institutional FVG creation.
        """
        state = await self.snapshot.get_snapshot(timeframe)
        
        ohlcv = state.get("ohlcv", {})
        cvd = state.get("cvd", {})
        oi = state.get("oi", {})
        
        # If state is empty, we cannot compute
        if not ohlcv or not cvd or not oi:
            return {"status": "AWAITING_STATE"}
            
        # Parse state
        try:
            # Current candle (c0), previous (c1), prior (c2)
            c0_high = float(ohlcv.get("c0_high", 0))
            c0_low = float(ohlcv.get("c0_low", 0))
            c2_high = float(ohlcv.get("c2_high", 0))
            c2_low = float(ohlcv.get("c2_low", 0))
            
            c1_vol = float(ohlcv.get("c1_volume", 0))
            avg_vol = float(ohlcv.get("avg_volume_20", 1)) # avoid div 0
            
            c1_cvd_delta = float(cvd.get("c1_delta", 0))
            c1_oi_delta = float(oi.get("c1_delta", 0))
            
            atr = float(ohlcv.get("atr_14", 1))
        except (ValueError, TypeError):
            logger.warning("Invalid numerical state in Redis Snapshot.")
            return {"status": "ERROR"}

        # 1. Retail Imbalance Check
        fvg_type = None
        gap_size = 0.0
        
        if c0_high < c2_low:
            fvg_type = "BULLISH_FVG"
            gap_size = c2_low - c0_high
        elif c0_low > c2_high:
            fvg_type = "BEARISH_FVG"
            gap_size = c0_low - c2_high
            
        if not fvg_type or gap_size <= 0:
            return {"status": "NO_GAP"}
            
        # 2. Volume Expansion
        vol_expansion = c1_vol / avg_vol
        if vol_expansion < 1.5:
            return {"status": "REJECTED_LOW_VOLUME"}
            
        # 3. CVD Confirmation
        cvd_confirmed = False
        if fvg_type == "BULLISH_FVG" and c1_cvd_delta > 0:
            cvd_confirmed = True
        elif fvg_type == "BEARISH_FVG" and c1_cvd_delta < 0:
            cvd_confirmed = True
            
        if not cvd_confirmed:
            return {"status": "REJECTED_CVD_DIVERGENCE"}
            
        # 4. Open Interest Participation
        # FVG must be created by new aggressive positioning, not just short covering / long liquidation
        if c1_oi_delta <= 0:
            return {"status": "REJECTED_OI_DECREASE"}
            
        # 5. Volatility Context
        if gap_size < (atr * 0.25):
            return {"status": "REJECTED_LOW_VOLATILITY"}
            
        logger.info(f"INSTITUTIONAL {fvg_type} VERIFIED. Gap: {gap_size}, VolX: {vol_expansion:.2f}")
        
        return {
            "status": "VALIDATED",
            "fvg_type": fvg_type,
            "gap_size": gap_size,
            "volume_expansion": vol_expansion,
            "cvd_delta": c1_cvd_delta,
            "oi_delta": c1_oi_delta
        }
