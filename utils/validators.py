"""
Data validation utilities for market data integrity.

Validates OHLCV candles for missing data, duplicate detection, timestamp alignment,
and logical price constraints. All validators follow fail-fast patterns suitable
for high-frequency streaming pipelines.
"""
from __future__ import annotations

import logging
from typing import Any

import pandas as pd

from config import TIMESTAMP_TOLERANCE_MS

logger = logging.getLogger(__name__)


class ValidationError(Exception):
    """Raised when data fails validation checks."""

    pass


def validate_ohlcv_record(record: dict[str, Any]) -> bool:
    """
    Validate a single OHLCV candle for logical consistency.

    Checks:
    - All required fields are present
    - Price fields are positive
    - High >= Open, Close, Low
    - Low <= Open, Close, High
    - Volume is positive
    - Trade count is non-negative

    Args:
        record: OHLCV record dictionary

    Returns:
        True if record passes all checks

    Raises:
        ValidationError: If any check fails
    """
    required_fields = {
        "timestamp",
        "timeframe",
        "open",
        "high",
        "low",
        "close",
        "volume",
        "trade_count",
        "quote_asset_volume",
        "taker_buy_base",
        "taker_buy_quote",
    }

    if not isinstance(record, dict):
        raise ValidationError("Record must be a dictionary")

    missing = required_fields - set(record.keys())
    if missing:
        raise ValidationError(f"Missing required fields: {missing}")

    o, h, l, c, v = record["open"], record["high"], record["low"], record["close"], record["volume"]

    # Price validation
    for price_field, price_value in [("open", o), ("high", h), ("low", l), ("close", c)]:
        if price_value <= 0:
            raise ValidationError(f"{price_field} must be positive, got {price_value}")

    # High-low consistency
    if h < l:
        raise ValidationError(f"High {h} < Low {l}")

    if h < o or h < c:
        raise ValidationError(f"High {h} must be >= Open {o} and Close {c}")

    if l > o or l > c:
        raise ValidationError(f"Low {l} must be <= Open {o} and Close {c}")

    # Volume validation
    if v < 0:
        raise ValidationError(f"Volume {v} cannot be negative")

    if record["trade_count"] < 0:
        raise ValidationError(f"Trade count {record['trade_count']} cannot be negative")

    return True


def detect_missing_candles(
    df: pd.DataFrame,
    timeframe: str,
) -> list[int]:
    """
    Detect missing candles in a DataFrame by checking timestamp continuity.

    Args:
        df: DataFrame with timestamp column (milliseconds since epoch)
        timeframe: Kline interval (e.g., '1m', '5m', '1h')

    Returns:
        List of timestamps where candles should exist but don't

    Raises:
        ValidationError: If timeframe is not recognized
    """
    if df.empty:
        return []

    timeframe_ms = _timeframe_to_milliseconds(timeframe)
    df_sorted = df.sort_values("timestamp").reset_index(drop=True)

    missing_timestamps: list[int] = []
    for i in range(len(df_sorted) - 1):
        current_ts = df_sorted.iloc[i]["timestamp"]
        next_ts = df_sorted.iloc[i + 1]["timestamp"]
        expected_ts = current_ts + timeframe_ms

        if next_ts > expected_ts:
            gap_ts = expected_ts
            while gap_ts < next_ts:
                missing_timestamps.append(gap_ts)
                gap_ts += timeframe_ms

    return missing_timestamps


def detect_duplicate_candles(df: pd.DataFrame, timeframe: str) -> list[dict[str, Any]]:
    """
    Detect duplicate candles in a DataFrame.

    A duplicate is defined as two candles with:
    - Same timestamp
    - Same timeframe
    - But different OHLCV values (data corruption indicator)

    Args:
        df: DataFrame with market data

    Returns:
        List of duplicate candle records

    Raises:
        ValidationError: If DataFrame lacks required columns
    """
    required = {"timestamp", "timeframe", "open", "high", "low", "close", "volume"}
    if not required.issubset(set(df.columns)):
        raise ValidationError(f"DataFrame missing required columns: {required - set(df.columns)}")

    if df.empty:
        return []

    # Group by (timestamp, timeframe) and find groups with > 1 row
    grouped = df.groupby(["timestamp", "timeframe"])
    duplicates: list[dict[str, Any]] = []

    for (ts, tf), group in grouped:
        if len(group) > 1:
            # Check if all rows are identical
            first_row = group.iloc[0]
            for idx in range(1, len(group)):
                if not _rows_equal(first_row, group.iloc[idx]):
                    duplicates.append({
                        "timestamp": ts,
                        "timeframe": tf,
                        "count": len(group),
                        "sample": first_row.to_dict(),
                    })
                    break

    return duplicates


def validate_timestamp_alignment(df: pd.DataFrame, timeframe: str) -> bool:
    """
    Validate that all timestamps are aligned to candle boundaries.

    For '1m' interval, timestamps should be at 0 seconds, etc.

    Args:
        df: DataFrame with timestamp column (milliseconds)
        timeframe: Kline interval

    Returns:
        True if all timestamps are properly aligned

    Raises:
        ValidationError: If timestamps are misaligned
    """
    if df.empty:
        return True

    timeframe_ms = _timeframe_to_milliseconds(timeframe)
    misaligned = df[df["timestamp"] % timeframe_ms != 0]

    if len(misaligned) > 0:
        raise ValidationError(
            f"Found {len(misaligned)} misaligned timestamps. "
            f"Timestamps must be multiples of {timeframe_ms}ms for {timeframe} candles."
        )

    return True


def _timeframe_to_milliseconds(timeframe: str) -> int:
    """Convert Binance timeframe string to milliseconds."""
    multipliers = {
        "m": 60 * 1000,
        "h": 60 * 60 * 1000,
        "d": 24 * 60 * 60 * 1000,
    }

    if timeframe.endswith(("1m", "5m", "15m", "30m", "1h", "2h", "4h", "6h", "8h", "12h", "1d", "3d", "1w", "1M")):
        multiplier_key = timeframe[-1]
        if multiplier_key == "M":
            multiplier_key = "M"
            value = int(timeframe[:-1])
        else:
            value = int(timeframe[:-1])
            multiplier_key = timeframe[-1]

        if multiplier_key == "m":
            return value * 60 * 1000
        elif multiplier_key == "h":
            return value * 60 * 60 * 1000
        elif multiplier_key == "d":
            return value * 24 * 60 * 60 * 1000
        elif multiplier_key == "w":
            return value * 7 * 24 * 60 * 60 * 1000
        elif multiplier_key == "M":
            return value * 30 * 24 * 60 * 60 * 1000  # Approximate

    raise ValidationError(f"Unrecognized timeframe: {timeframe}")


def _rows_equal(row1: pd.Series, row2: pd.Series) -> bool:
    """Check if two DataFrame rows have equal OHLCV data."""
    ohlcv_cols = ["open", "high", "low", "close", "volume"]
    for col in ohlcv_cols:
        if col in row1.index and col in row2.index:
            if abs(float(row1[col]) - float(row2[col])) > 1e-10:
                return False
    return True


def validate_dataframe_integrity(df: pd.DataFrame, timeframe: str) -> dict[str, Any]:
    """
    Perform comprehensive integrity validation on a OHLCV DataFrame.

    Runs all validators and collects results in a single pass.

    Args:
        df: OHLCV DataFrame
        timeframe: Kline interval

    Returns:
        Dictionary with validation results and any issues found
    """
    result: dict[str, Any] = {
        "passed": True,
        "issues": [],
        "warnings": [],
        "stats": {
            "total_rows": len(df),
            "missing_candles": [],
            "duplicate_candles": [],
        },
    }

    if df.empty:
        result["stats"]["total_rows"] = 0
        return result

    # Check for missing candles
    try:
        missing = detect_missing_candles(df, timeframe)
        if missing:
            result["issues"].append(f"Missing {len(missing)} candles")
            result["stats"]["missing_candles"] = missing
    except ValidationError as e:
        result["issues"].append(str(e))
        result["passed"] = False

    # Check for duplicates
    try:
        duplicates = detect_duplicate_candles(df, timeframe)
        if duplicates:
            result["warnings"].append(f"Found {len(duplicates)} duplicate candle entries")
            result["stats"]["duplicate_candles"] = duplicates
    except ValidationError as e:
        result["issues"].append(str(e))
        result["passed"] = False

    # Check timestamp alignment
    try:
        validate_timestamp_alignment(df, timeframe)
    except ValidationError as e:
        result["issues"].append(str(e))
        result["passed"] = False

    # Validate individual records
    invalid_records = []
    for idx, row in df.iterrows():
        record = row.to_dict()
        try:
            validate_ohlcv_record(record)
        except ValidationError as e:
            invalid_records.append({"index": idx, "error": str(e)})

    if invalid_records:
        result["issues"].append(f"Found {len(invalid_records)} invalid records")
        result["stats"]["invalid_records"] = invalid_records[:10]  # Keep first 10
        result["passed"] = False

    return result
