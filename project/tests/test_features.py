"""
Unit tests for technical indicator calculations.

Tests:
- VWAP (Volume Weighted Average Price) calculation
- ATR (Average True Range) volatility
- RVOL (Relative Volume)
- Feature frame aggregation
- Edge cases and empty data handling
"""
from __future__ import annotations

import pandas as pd
import pytest

from project.features import build_feature_frame, compute_atr, compute_rvol, compute_vwap


class TestVWAP:
    """VWAP (Volume Weighted Average Price) tests."""

    def test_compute_vwap_basic(self) -> None:
        """Test basic VWAP calculation."""
        frame = pd.DataFrame(
            {
                "timestamp": [1000, 2000, 3000],
                "high": [10.0, 12.0, 14.0],
                "low": [8.0, 9.0, 13.0],
                "close": [9.0, 11.0, 13.5],
                "volume": [100.0, 150.0, 200.0],
            }
        )

        vwap = compute_vwap(frame)
        assert len(vwap) == 3
        assert vwap.iloc[-1] > 0
        # VWAP should be weighted average of typical prices
        assert vwap.iloc[0] > 0

    def test_vwap_empty_dataframe(self) -> None:
        """Test VWAP with empty DataFrame."""
        frame = pd.DataFrame()
        vwap = compute_vwap(frame)
        assert len(vwap) == 0

    def test_vwap_missing_column(self) -> None:
        """Test VWAP with missing required column."""
        frame = pd.DataFrame({"high": [10.0], "low": [8.0]})  # Missing close and volume
        vwap = compute_vwap(frame)
        assert len(vwap) == 0

    def test_vwap_single_candle(self) -> None:
        """Test VWAP with single candle."""
        frame = pd.DataFrame(
            {
                "high": [10.0],
                "low": [8.0],
                "close": [9.0],
                "volume": [100.0],
            }
        )
        vwap = compute_vwap(frame)
        assert len(vwap) == 1
        # Typical price = (10 + 8 + 9) / 3 = 9
        # VWAP = 9 * 100 / 100 = 9
        assert abs(vwap.iloc[0] - 9.0) < 0.1


class TestATR:
    """ATR (Average True Range) volatility tests."""

    def test_compute_atr_basic(self) -> None:
        """Test basic ATR calculation."""
        frame = pd.DataFrame(
            {
                "timestamp": [1000, 2000, 3000, 4000],
                "high": [10.0, 11.0, 12.0, 13.0],
                "low": [8.0, 9.0, 10.0, 11.0],
                "close": [9.0, 10.0, 11.0, 12.0],
            }
        )

        atr = compute_atr(frame, period=2)
        assert len(atr) == 4
        assert atr.iloc[-1] >= 0  # ATR is always non-negative

    def test_atr_empty_dataframe(self) -> None:
        """Test ATR with empty DataFrame."""
        frame = pd.DataFrame()
        atr = compute_atr(frame)
        assert len(atr) == 0

    def test_atr_invalid_period(self) -> None:
        """Test ATR with invalid period."""
        frame = pd.DataFrame(
            {"high": [10.0], "low": [8.0], "close": [9.0]}
        )
        atr = compute_atr(frame, period=-1)
        assert len(atr) == 0  # Should handle gracefully

    def test_atr_period_larger_than_data(self) -> None:
        """Test ATR when period > available data."""
        frame = pd.DataFrame(
            {
                "high": [10.0, 11.0],
                "low": [8.0, 9.0],
                "close": [9.0, 10.0],
            }
        )
        atr = compute_atr(frame, period=14)
        assert len(atr) == 2  # Should still return results


class TestRVOL:
    """RVOL (Relative Volume) tests."""

    def test_compute_rvol_basic(self) -> None:
        """Test basic RVOL calculation."""
        frame = pd.DataFrame(
            {
                "timestamp": [1000, 2000, 3000, 4000],
                "volume": [100.0, 200.0, 300.0, 400.0],
            }
        )

        rvol = compute_rvol(frame, window=2)
        assert len(rvol) == 4
        # RVOL[3] = 400 / ((300 + 400) / 2) = 400 / 350 ≈ 1.14
        assert abs(rvol.iloc[-1] - 1.1428) < 0.01

    def test_rvol_empty_dataframe(self) -> None:
        """Test RVOL with empty DataFrame."""
        frame = pd.DataFrame()
        rvol = compute_rvol(frame)
        assert len(rvol) == 0

    def test_rvol_zero_volume(self) -> None:
        """Test RVOL with zero volume (division by zero handling)."""
        frame = pd.DataFrame(
            {
                "volume": [0.0, 0.0, 100.0],
            }
        )
        rvol = compute_rvol(frame, window=2)
        assert len(rvol) == 3
        # Should handle NaN/zero gracefully

    def test_rvol_window_one(self) -> None:
        """Test RVOL with window=1 (each candle relative to itself = 1.0)."""
        frame = pd.DataFrame(
            {
                "volume": [100.0, 200.0, 300.0],
            }
        )
        rvol = compute_rvol(frame, window=1)
        assert len(rvol) == 3
        # Each candle should have RVOL ≈ 1.0 when window=1
        assert all(abs(rvol - 1.0) < 0.01)


class TestFeatureFrame:
    """Feature frame aggregation tests."""

    def test_build_feature_frame_complete(self) -> None:
        """Test building complete feature frame."""
        frame = pd.DataFrame(
            {
                "timestamp": [1000, 2000, 3000, 4000, 5000],
                "open": [50.0, 51.0, 52.0, 51.5, 50.5],
                "high": [51.0, 52.0, 53.0, 52.5, 51.5],
                "low": [49.0, 50.0, 51.0, 50.5, 49.5],
                "close": [50.5, 51.5, 52.5, 51.0, 50.0],
                "volume": [1000.0, 1200.0, 1500.0, 900.0, 1100.0],
            }
        )

        features = build_feature_frame(frame)
        assert len(features) == 5
        assert "timestamp" in features.columns
        assert "vwap" in features.columns
        assert "atr_14" in features.columns
        assert "rvol" in features.columns

    def test_build_feature_frame_empty(self) -> None:
        """Test feature frame with empty input."""
        frame = pd.DataFrame()
        features = build_feature_frame(frame)
        assert len(features) == 0

    def test_build_feature_frame_missing_column(self) -> None:
        """Test feature frame with missing required column."""
        frame = pd.DataFrame(
            {
                "timestamp": [1000],
                "open": [50.0],
                "high": [51.0],
                # Missing low, close, volume
            }
        )
        features = build_feature_frame(frame)
        assert len(features) == 0  # Should fail gracefully

    def test_feature_frame_values_positive(self) -> None:
        """Test that calculated features have reasonable values."""
        frame = pd.DataFrame(
            {
                "timestamp": [1000 + i * 60000 for i in range(30)],
                "open": [50.0 + (i % 3) * 0.5 for i in range(30)],
                "high": [51.0 + (i % 3) * 0.5 for i in range(30)],
                "low": [49.0 + (i % 3) * 0.5 for i in range(30)],
                "close": [50.5 + (i % 3) * 0.5 for i in range(30)],
                "volume": [1000.0 + (i % 5) * 100 for i in range(30)],
            }
        )

        features = build_feature_frame(frame)
        assert len(features) == 30

        # VWAP should be in price range
        assert features["vwap"].min() > 49.0
        assert features["vwap"].max() < 52.0

        # ATR should be positive
        assert all(features["atr_14"] >= 0)

        # RVOL should be reasonable
        assert features["rvol"].max() > 0.5


def test_build_feature_frame() -> None:
    frame = pd.DataFrame(
        {
            "timestamp": [1000, 61000, 121000],
            "open": [9.0, 10.0, 11.0],
            "high": [10.0, 11.0, 12.0],
            "low": [8.0, 9.0, 10.0],
            "close": [9.0, 10.0, 11.0],
            "volume": [100.0, 150.0, 200.0],
        }
    )

    output = build_feature_frame(frame)
    assert list(output.columns) == ["timestamp", "vwap", "atr_14", "rvol"]
    assert len(output) == 3
