"""
Average True Range (ATR) calculation module.
"""
from __future__ import annotations

import logging
import pandas as pd

from project.config.config import ATR_PERIOD

logger = logging.getLogger(__name__)


def compute_atr(frame: pd.DataFrame, period: int = ATR_PERIOD) -> pd.Series:
    """
    Compute Average True Range (ATR).

    ATR measures market volatility using true range over a period.
    True Range = max(high - low, |high - prev_close|, |low - prev_close|)

    Common period: 14 candles

    Args:
        frame: DataFrame with columns [high, low, close]
        period: Lookback period (default: 14)

    Returns:
        Series of ATR values
    """
    if frame.empty:
        logger.warning("ATR computation on empty DataFrame")
        return pd.Series(dtype="float64")

    if period <= 0:
        logger.error("Invalid ATR period: %d", period)
        return pd.Series(dtype="float64")

    try:
        # True Range components
        high_low = frame["high"] - frame["low"]
        high_close = (frame["high"] - frame["close"].shift(1)).abs()
        low_close = (frame["low"] - frame["close"].shift(1)).abs()

        # True Range = max of the three
        true_range = pd.concat([high_low, high_close, low_close], axis=1).max(axis=1)

        # ATR = SMA of true range
        # Note: we use min_periods=1 to generate values even if lookback is not fully filled yet
        atr = true_range.rolling(window=period, min_periods=1).mean()

        logger.debug("Computed ATR(%d) for %d candles", period, len(frame))
        return atr

    except KeyError as exc:
        logger.error("Missing required column for ATR: %s", exc)
        return pd.Series(dtype="float64")
    except Exception as exc:
        logger.error("ATR computation failed: %s", exc, exc_info=True)
        return pd.Series(dtype="float64")
