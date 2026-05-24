"""
Volume Weighted Average Price (VWAP) calculation module.
"""
from __future__ import annotations

import logging
import pandas as pd

logger = logging.getLogger(__name__)


def compute_vwap(frame: pd.DataFrame) -> pd.Series:
    """
    Compute Volume Weighted Average Price (VWAP).

    VWAP is the average price weighted by trading volume.
    Running calculation: Σ(typical_price * volume) / Σ(volume)

    Where typical_price = (high + low + close) / 3

    Used as a reference for institutional traders and price trends.

    Args:
        frame: DataFrame with columns [high, low, close, volume]

    Returns:
        Series of VWAP values aligned with input
    """
    if frame.empty:
        logger.warning("VWAP computation on empty DataFrame")
        return pd.Series(dtype="float64")

    try:
        # Typical price: (H + L + C) / 3
        typical_price = (frame["high"] + frame["low"] + frame["close"]) / 3.0

        # Cast to float64 for precision
        volume = frame["volume"].astype("float64")

        # Running cumulative: Σ(TP * V) / Σ(V)
        cumsum_volume = volume.cumsum()
        
        # Guard against zero total volume
        cumsum_volume = cumsum_volume.replace(0, float("nan"))
        
        vwap = (typical_price * volume).cumsum() / cumsum_volume

        logger.debug("Computed VWAP for %d candles", len(frame))
        return vwap

    except KeyError as exc:
        logger.error("Missing required column for VWAP: %s", exc)
        return pd.Series(dtype="float64")
    except Exception as exc:
        logger.error("VWAP computation failed: %s", exc, exc_info=True)
        return pd.Series(dtype="float64")
