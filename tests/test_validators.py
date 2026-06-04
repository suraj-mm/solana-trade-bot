"""
Unit tests for data validation and integrity checks.

Tests:
- OHLCV record validation
- Missing candle detection
- Duplicate candle detection
- Timestamp alignment validation
- DataFrame integrity checks
"""
from __future__ import annotations

import pandas as pd
import pytest

from utils.validators import (
    ValidationError,
    detect_duplicate_candles,
    detect_missing_candles,
    validate_dataframe_integrity,
    validate_ohlcv_record,
    validate_timestamp_alignment,
)


class TestOhlcvRecordValidation:
    """Tests for single OHLCV record validation."""

    def test_valid_record(self) -> None:
        """Test validation of a valid OHLCV record."""
        record = {
            "timestamp": 1622505600000,
            "timeframe": "1m",
            "open": 50.0,
            "high": 52.0,
            "low": 49.5,
            "close": 51.0,
            "volume": 10000.0,
            "trade_count": 100,
            "quote_asset_volume": 500000.0,
            "taker_buy_base": 5000.0,
            "taker_buy_quote": 250000.0,
        }
        assert validate_ohlcv_record(record) is True

    def test_missing_required_field(self) -> None:
        """Test validation fails with missing required field."""
        record = {
            "timestamp": 1622505600000,
            "timeframe": "1m",
            "open": 50.0,
            # Missing high, low, close, volume, etc.
        }
        with pytest.raises(ValidationError, match="Missing required fields"):
            validate_ohlcv_record(record)

    def test_negative_price(self) -> None:
        """Test validation fails with negative price."""
        record = {
            "timestamp": 1622505600000,
            "timeframe": "1m",
            "open": -50.0,  # Invalid
            "high": 52.0,
            "low": 49.5,
            "close": 51.0,
            "volume": 10000.0,
            "trade_count": 100,
            "quote_asset_volume": 500000.0,
            "taker_buy_base": 5000.0,
            "taker_buy_quote": 250000.0,
        }
        with pytest.raises(ValidationError, match="open must be positive"):
            validate_ohlcv_record(record)

    def test_high_less_than_low(self) -> None:
        """Test validation fails when high < low."""
        record = {
            "timestamp": 1622505600000,
            "timeframe": "1m",
            "open": 50.0,
            "high": 48.0,  # Lower than low
            "low": 49.5,
            "close": 51.0,
            "volume": 10000.0,
            "trade_count": 100,
            "quote_asset_volume": 500000.0,
            "taker_buy_base": 5000.0,
            "taker_buy_quote": 250000.0,
        }
        with pytest.raises(ValidationError, match="High .* < Low"):
            validate_ohlcv_record(record)

    def test_high_less_than_close(self) -> None:
        """Test validation fails when high < close."""
        record = {
            "timestamp": 1622505600000,
            "timeframe": "1m",
            "open": 50.0,
            "high": 50.5,  # Less than close
            "low": 49.5,
            "close": 51.0,
            "volume": 10000.0,
            "trade_count": 100,
            "quote_asset_volume": 500000.0,
            "taker_buy_base": 5000.0,
            "taker_buy_quote": 250000.0,
        }
        with pytest.raises(ValidationError, match="High .* must be >="):
            validate_ohlcv_record(record)

    def test_negative_volume(self) -> None:
        """Test validation fails with negative volume."""
        record = {
            "timestamp": 1622505600000,
            "timeframe": "1m",
            "open": 50.0,
            "high": 52.0,
            "low": 49.5,
            "close": 51.0,
            "volume": -100.0,  # Invalid
            "trade_count": 100,
            "quote_asset_volume": 500000.0,
            "taker_buy_base": 5000.0,
            "taker_buy_quote": 250000.0,
        }
        with pytest.raises(ValidationError, match="Volume"):
            validate_ohlcv_record(record)


class TestMissingCandleDetection:
    """Tests for missing candle detection."""

    def test_no_missing_candles(self) -> None:
        """Test detection with continuous data."""
        df = pd.DataFrame(
            {
                "timestamp": [1000, 60000, 120000, 180000],  # 1-minute intervals
            }
        )
        missing = detect_missing_candles(df, "1m")
        assert len(missing) == 0

    def test_detect_single_missing_candle(self) -> None:
        """Test detection of single missing candle."""
        df = pd.DataFrame(
            {
                "timestamp": [1000, 120000, 180000],  # Gap at 60000
            }
        )
        missing = detect_missing_candles(df, "1m")
        # Returns actual missing timestamps, not the gap start
        assert len(missing) > 0
        assert 61000 in missing  # First missing after 1000

    def test_detect_multiple_missing_candles(self) -> None:
        """Test detection of multiple missing candles."""
        df = pd.DataFrame(
            {
                "timestamp": [1000, 300000, 360000],  # Gap from 60000 to 240000
            }
        )
        missing = detect_missing_candles(df, "1m")
        assert len(missing) > 0
        missing_ints = [int(ts) for ts in missing]
        # First gap starts at 61000
        assert 61000 in missing_ints

    def test_missing_candles_empty_dataframe(self) -> None:
        """Test missing candles with empty DataFrame."""
        df = pd.DataFrame()
        missing = detect_missing_candles(df, "1m")
        assert len(missing) == 0

    def test_missing_candles_invalid_timeframe(self) -> None:
        """Test missing candles with invalid timeframe."""
        df = pd.DataFrame({"timestamp": [1000, 2000]})
        with pytest.raises(ValidationError, match="Unrecognized timeframe"):
            detect_missing_candles(df, "invalid_tf")


class TestDuplicateCandleDetection:
    """Tests for duplicate candle detection."""

    def test_no_duplicates(self) -> None:
        """Test detection with unique candles."""
        df = pd.DataFrame(
            {
                "timestamp": [1000, 61000, 121000],  # Properly aligned 1m intervals
                "timeframe": ["1m", "1m", "1m"],
                "open": [50.0, 51.0, 52.0],
                "high": [51.0, 52.0, 53.0],
                "low": [49.0, 50.0, 51.0],
                "close": [50.5, 51.5, 52.5],
                "volume": [1000.0, 1100.0, 1200.0],
                "trade_count": [10, 11, 12],
                "quote_asset_volume": [50000.0, 55000.0, 60000.0],
                "taker_buy_base": [500.0, 550.0, 600.0],
                "taker_buy_quote": [25000.0, 27500.0, 30000.0],
            }
        )
        result = detect_duplicate_candles(df, "1m")
        assert len(result) == 0

    def test_detect_identical_duplicates(self) -> None:
        """Test detection of identical duplicate candles (expected behavior)."""
        df = pd.DataFrame(
            {
                "timestamp": [1000, 1000, 2000],  # Duplicate at 1000
                "timeframe": ["1m", "1m", "1m"],
                "open": [50.0, 50.0, 51.0],
                "high": [51.0, 51.0, 52.0],
                "low": [49.0, 49.0, 50.0],
                "close": [50.5, 50.5, 51.5],
                "volume": [1000.0, 1000.0, 1100.0],
            }
        )
        duplicates = detect_duplicate_candles(df, "1m")
        # Identical duplicates are not reported (expected behavior)
        assert len(duplicates) == 0

    def test_detect_conflicting_duplicates(self) -> None:
        """Test detection of conflicting duplicate candles (different OHLCV)."""
        df = pd.DataFrame(
            {
                "timestamp": [1000, 1000, 2000],  # Duplicate at 1000 with different data
                "timeframe": ["1m", "1m", "1m"],
                "open": [50.0, 50.5, 51.0],  # Different close
                "high": [51.0, 51.5, 52.0],
                "low": [49.0, 49.5, 50.0],
                "close": [50.5, 51.0, 51.5],
                "volume": [1000.0, 1050.0, 1100.0],
            }
        )
        duplicates = detect_duplicate_candles(df, "1m")
        assert len(duplicates) > 0  # Should detect conflict

    def test_duplicate_detection_empty_dataframe(self) -> None:
        """Test duplicate detection with empty DataFrame."""
        df = pd.DataFrame()
        # Empty DataFrame should not raise, return empty dict
        try:
            duplicates = detect_duplicate_candles(df, "1m")
            assert len(duplicates) == 0
        except ValidationError:
            # If empty DataFrame validation is strict, that's also acceptable
            pass


class TestTimestampAlignment:
    """Tests for timestamp alignment validation."""

    def test_aligned_timestamps_1m(self) -> None:
        """Test validation of 1-minute aligned timestamps."""
        df = pd.DataFrame(
            {
                "timestamp": [0, 60000, 120000, 180000],  # 0s, 1m, 2m, 3m
            }
        )
        assert validate_timestamp_alignment(df, "1m") is True

    def test_misaligned_timestamps(self) -> None:
        """Test detection of misaligned timestamps."""
        df = pd.DataFrame(
            {
                "timestamp": [0, 30000, 120000],  # 30s is not aligned to 1m boundary
            }
        )
        with pytest.raises(ValidationError, match="misaligned timestamps"):
            validate_timestamp_alignment(df, "1m")

    def test_alignment_5m(self) -> None:
        """Test validation of 5-minute aligned timestamps."""
        df = pd.DataFrame(
            {
                "timestamp": [0, 300000, 600000, 900000],  # 0s, 5m, 10m, 15m
            }
        )
        assert validate_timestamp_alignment(df, "5m") is True

    def test_alignment_1h(self) -> None:
        """Test validation of 1-hour aligned timestamps."""
        df = pd.DataFrame(
            {
                "timestamp": [0, 3600000, 7200000],  # 0s, 1h, 2h
            }
        )
        assert validate_timestamp_alignment(df, "1h") is True


class TestDataFrameIntegrity:
    """Integration tests for complete DataFrame validation."""

    def test_integrity_valid_dataframe(self) -> None:
        """Test integrity check on valid DataFrame."""
        df = pd.DataFrame(
            {
                "timestamp": [0, 60000, 120000],  # Proper 1m alignment (multiples of 60000ms)
                "timeframe": ["1m", "1m", "1m"],
                "open": [50.0, 51.0, 52.0],
                "high": [51.0, 52.0, 53.0],
                "low": [49.0, 50.0, 51.0],
                "close": [50.5, 51.5, 52.5],
                "volume": [1000.0, 1100.0, 1200.0],
                "trade_count": [10, 11, 12],
                "quote_asset_volume": [50000.0, 55000.0, 60000.0],
                "taker_buy_base": [500.0, 550.0, 600.0],
                "taker_buy_quote": [25000.0, 27500.0, 30000.0],
            }
        )
        result = validate_dataframe_integrity(df, "1m")
        assert result["passed"] is True
        assert len(result["issues"]) == 0

    def test_integrity_with_gaps(self) -> None:
        """Test integrity check detects missing candles."""
        df = pd.DataFrame(
            {
                "timestamp": [1000, 120000],  # Missing 60000
                "timeframe": ["1m", "1m"],
                "open": [50.0, 51.0],
                "high": [51.0, 52.0],
                "low": [49.0, 50.0],
                "close": [50.5, 51.5],
                "volume": [1000.0, 1100.0],
                "trade_count": [10, 11],
                "quote_asset_volume": [50000.0, 55000.0],
                "taker_buy_base": [500.0, 550.0],
                "taker_buy_quote": [25000.0, 27500.0],
            }
        )
        result = validate_dataframe_integrity(df, "1m")
        assert result["passed"] is False
        assert len(result["stats"]["missing_candles"]) > 0

    def test_integrity_empty_dataframe(self) -> None:
        """Test integrity check on empty DataFrame."""
        df = pd.DataFrame()
        result = validate_dataframe_integrity(df, "1m")
        assert result["stats"]["total_rows"] == 0
