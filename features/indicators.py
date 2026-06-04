"""
Technical indicator calculations for market analysis.

Computes VWAP, ATR, and RVOL features from OHLCV data.
Designed for efficient batch processing of historical candles.

All indicators follow standard technical analysis formulas:
- VWAP: Volume-weighted typical price running average
- ATR(14): Average True Range for volatility
- RVOL: Relative Volume vs 20-candle moving average
"""
from __future__ import annotations

import logging

import pandas as pd

from config import ATR_PERIOD, RVOL_WINDOW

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

    Example:
        vwap = compute_vwap(df)
        df['vwap'] = vwap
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
        vwap = (typical_price * volume).cumsum() / volume.cumsum()

        logger.debug("Computed VWAP for %d candles", len(frame))
        return vwap

    except KeyError as exc:
        logger.error("Missing required column for VWAP: %s", exc)
        return pd.Series(dtype="float64")
    except Exception as exc:
        logger.error("VWAP computation failed: %s", exc, exc_info=True)
        return pd.Series(dtype="float64")


def compute_atr(frame: pd.DataFrame, period: int = ATR_PERIOD) -> pd.Series:
    """
    Compute Average True Range (ATR).

    ATR measures market volatility using true range over a period.
    True Range = max(high - low, |high - prev_close|, |low - prev_close|)

    Common period: 14 candles

    High ATR = high volatility
    Low ATR = low volatility

    Args:
        frame: DataFrame with columns [high, low, close]
        period: Lookback period (default: 14)

    Returns:
        Series of ATR values

    Example:
        atr = compute_atr(df, period=14)
        df['atr_14'] = atr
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
        atr = true_range.rolling(window=period, min_periods=1).mean()

        logger.debug("Computed ATR(%d) for %d candles", period, len(frame))
        return atr

    except KeyError as exc:
        logger.error("Missing required column for ATR: %s", exc)
        return pd.Series(dtype="float64")
    except Exception as exc:
        logger.error("ATR computation failed: %s", exc, exc_info=True)
        return pd.Series(dtype="float64")


def compute_rvol(frame: pd.DataFrame, window: int = RVOL_WINDOW) -> pd.Series:
    """
    Compute Relative Volume (RVOL).

    RVOL measures current volume relative to recent average.
    RVOL = current_volume / sma_volume

    RVOL > 1.0 = above-average volume (potential breakout)
    RVOL < 1.0 = below-average volume (low conviction)

    Common window: 20 candles

    Args:
        frame: DataFrame with column [volume]
        window: Lookback window for SMA (default: 20)

    Returns:
        Series of RVOL values

    Example:
        rvol = compute_rvol(df, window=20)
        df['rvol'] = rvol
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

        # Avoid division by zero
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



def compute_adx(frame: pd.DataFrame, period: int = 14) -> pd.Series:
    """
    Compute Average Directional Index (ADX).
    ADX measures trend strength (not direction) on a scale of 0 to 100.
    """
    if frame.empty:
        logger.warning("ADX computation on empty DataFrame")
        return pd.Series(dtype="float64")

    if period <= 0:
        logger.error("Invalid ADX period: %d", period)
        return pd.Series(dtype="float64")

    try:
        high = frame["high"]
        low = frame["low"]
        close = frame["close"]

        # TR (True Range)
        tr1 = high - low
        tr2 = (high - close.shift(1)).abs()
        tr3 = (low - close.shift(1)).abs()
        tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)

        # Directional Movement (+DM and -DM)
        up_move = high - high.shift(1)
        down_move = low.shift(1) - low

        plus_dm = pd.Series(0.0, index=frame.index)
        plus_dm.loc[(up_move > down_move) & (up_move > 0)] = up_move

        minus_dm = pd.Series(0.0, index=frame.index)
        minus_dm.loc[(down_move > up_move) & (down_move > 0)] = down_move

        # Smoothed True Range and DM (Wilder's Smoothing)
        tr_smooth = tr.copy()
        plus_dm_smooth = plus_dm.copy()
        minus_dm_smooth = minus_dm.copy()

        # First value is simple sum
        tr_smooth.iloc[period-1] = tr.iloc[0:period].sum()
        plus_dm_smooth.iloc[period-1] = plus_dm.iloc[0:period].sum()
        minus_dm_smooth.iloc[period-1] = minus_dm.iloc[0:period].sum()

        # Wilder's smoothing formula: Smoothed = Prev - (Prev/N) + Current
        for i in range(period, len(frame)):
            tr_smooth.iloc[i] = tr_smooth.iloc[i-1] - (tr_smooth.iloc[i-1] / period) + tr.iloc[i]
            plus_dm_smooth.iloc[i] = plus_dm_smooth.iloc[i-1] - (plus_dm_smooth.iloc[i-1] / period) + plus_dm.iloc[i]
            minus_dm_smooth.iloc[i] = minus_dm_smooth.iloc[i-1] - (minus_dm_smooth.iloc[i-1] / period) + minus_dm.iloc[i]

        # Invalidate values before period
        tr_smooth.iloc[0:period-1] = float("nan")
        plus_dm_smooth.iloc[0:period-1] = float("nan")
        minus_dm_smooth.iloc[0:period-1] = float("nan")

        plus_di = 100 * (plus_dm_smooth / tr_smooth)
        minus_di = 100 * (minus_dm_smooth / tr_smooth)

        dx = 100 * ((plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, float("nan")))

        # ADX is the smoothed DX using Wilder's smoothing
        adx = pd.Series(0.0, index=frame.index)
        if len(dx) >= 2 * period - 1:
            adx.iloc[2*period-2] = dx.iloc[period-1:2*period-1].mean()
            for i in range(2 * period - 1, len(dx)):
                adx.iloc[i] = (adx.iloc[i-1] * (period - 1) + dx.iloc[i]) / period

        logger.debug("Computed ADX(%d) for %d candles", period, len(frame))
        return adx.fillna(0.0)

    except KeyError as exc:
        logger.error("Missing required column for ADX: %s", exc)
        return pd.Series(0.0, index=frame.index)
    except Exception as exc:
        logger.error("ADX computation failed: %s", exc, exc_info=True)
        return pd.Series(0.0, index=frame.index)


def build_feature_frame(frame: pd.DataFrame) -> pd.DataFrame:
    """
    Compute all features from OHLCV DataFrame in one pass.

    Orchestrates VWAP, ATR, and RVOL calculations with proper error handling.

    Args:
        frame: OHLCV DataFrame with required columns

    Returns:
        DataFrame with columns: timestamp, vwap, atr_14, rvol
        Returns empty DataFrame if input is empty or computation fails

    Example:
        df_ohlcv = fetch_ohlcv_dataframe("1h")
        features = build_feature_frame(df_ohlcv)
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

