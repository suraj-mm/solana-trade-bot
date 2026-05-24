"""
Relative Volume (RVOL) calculation module.
"""
from __future__ import annotations

import logging
import pandas as pd

from project.config.config import RVOL_WINDOW

logger = logging.getLogger(__name__)


def compute_rvol(frame: pd.DataFrame, window: int = RVOL_WINDOW) -> pd.Series:
    """
    Compute Relative Volume (RVOL).

    RVOL measures current volume relative to recent average.
    RVOL = current_volume / sma_volume

    Args:
        frame: DataFrame with column [volume]
        window: Lookback window for SMA (default: 20)

    Returns:
        Series of RVOL values
    """
    if frame.empty:
        logger.warning("RVOL computation on empty DataFrame")
        return pd.Series(dtype="float64")

    if window <= 0:
        logger.error("Invalid RVOL window: %d", window)
        return pd.Series(dtype="float64")

    try:
        volume = frame["volume"].astype("float64")

        # Simple moving average of volume
        avg_volume = volume.rolling(window=window, min_periods=1).mean()

        # Avoid division by zero by replacing zeros with NaN
        avg_volume = avg_volume.replace(0, float("nan"))

        # RVOL = current / average
        rvol = volume / avg_volume

        logger.debug("Computed RVOL(%d) for %d candles", window, len(frame))
        return rvol

    except KeyError as exc:
        logger.error("Missing required column for RVOL: %s", exc)
        return pd.Series(dtype="float64")
    except Exception as exc:
        logger.error("RVOL computation failed: %s", exc, exc_info=True)
        return pd.Series(dtype="float64")
