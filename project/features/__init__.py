"""
Features module initialization.

Exports compute functions and implements build_feature_frame to calculate
VWAP, ATR(14), and RVOL features on an OHLCV DataFrame.
"""
from __future__ import annotations

import logging
import pandas as pd

from project.features.vwap import compute_vwap
from project.features.atr import compute_atr
from project.features.rvol import compute_rvol

logger = logging.getLogger(__name__)


def build_feature_frame(frame: pd.DataFrame) -> pd.DataFrame:
    """
    Compute all features from OHLCV DataFrame in one pass.

    Args:
        frame: OHLCV DataFrame with columns [timestamp, open, high, low, close, volume]

    Returns:
        DataFrame with columns: timestamp, vwap, atr_14, rvol
        Returns empty DataFrame if input is empty or calculation fails.
    """
    if frame.empty:
        logger.warning("Feature frame building on empty OHLCV data")
        return pd.DataFrame()

    try:
        required_cols = {"timestamp", "open", "high", "low", "close", "volume"}
        missing = required_cols - set(frame.columns)

        if missing:
            logger.error("Missing columns for feature calculation: %s", missing)
            return pd.DataFrame()

        # Compute all features
        vwap_vals = compute_vwap(frame)
        atr_vals = compute_atr(frame)
        rvol_vals = compute_rvol(frame)

        # Build result DataFrame
        feature_frame = pd.DataFrame(
            {
                "timestamp": frame["timestamp"].astype("int64"),
                "vwap": vwap_vals,
                "atr_14": atr_vals,
                "rvol": rvol_vals,
            }
        )

        logger.info("Built feature frame with %d records", len(feature_frame))
        return feature_frame

    except Exception as exc:
        logger.error("Feature frame building failed: %s", exc, exc_info=True)
        return pd.DataFrame()


__all__ = [
    "compute_vwap",
    "compute_atr",
    "compute_rvol",
    "build_feature_frame",
]
