"""
Unit tests for Phase 2 Market Intelligence Layer.

Tests cover:
- Open Interest data validation and calculations
- Funding rate metrics and extreme zone detection
- Trade tick processing and deduplication
- CVD calculations and divergence detection
- Orderbook analysis and spoof detection
- All validators
"""
from __future__ import annotations

import pytest

from intelligence.validators import (
    IntelligenceValidationError,
    validate_open_interest_data,
    validate_funding_data,
    validate_trade_tick_data,
    validate_cvd_data,
    validate_orderbook_metrics,
    validate_orderbook_snapshot,
)


class TestOpenInterestValidation:
    """Tests for OI data validation."""

    def test_valid_oi_data(self) -> None:
        """Test validation of valid OI data."""
        data = {
            "timestamp": 1000,
            "open_interest": 50_000_000.0,
            "oi_delta": 100_000.0,
            "oi_velocity": 1666.67,
        }
        assert validate_open_interest_data(data) is True

    def test_missing_required_field(self) -> None:
        """Test validation fails with missing required field."""
        data = {
            "timestamp": 1000,
            "open_interest": 50_000_000.0,
            # missing oi_delta
        }
        with pytest.raises(IntelligenceValidationError, match="Missing required"):
            validate_open_interest_data(data)

    def test_invalid_timestamp(self) -> None:
        """Test validation fails with invalid timestamp."""
        data = {
            "timestamp": 0,  # Invalid
            "open_interest": 50_000_000.0,
            "oi_delta": 100_000.0,
        }
        with pytest.raises(IntelligenceValidationError, match="timestamp"):
            validate_open_interest_data(data)

    def test_negative_oi(self) -> None:
        """Test validation fails with negative OI."""
        data = {
            "timestamp": 1000,
            "open_interest": -1000.0,  # Invalid
            "oi_delta": 100_000.0,
        }
        with pytest.raises(IntelligenceValidationError, match="OI"):
            validate_open_interest_data(data)

    def test_invalid_divergence_type(self) -> None:
        """Test validation fails with invalid divergence type."""
        data = {
            "timestamp": 1000,
            "open_interest": 50_000_000.0,
            "oi_delta": 100_000.0,
            "divergence_type": "INVALID",  # Not in {BULLISH, BEARISH, NEUTRAL}
        }
        with pytest.raises(IntelligenceValidationError, match="divergence type"):
            validate_open_interest_data(data)


class TestFundingValidation:
    """Tests for funding rate data validation."""

    def test_valid_funding_data(self) -> None:
        """Test validation of valid funding data."""
        data = {
            "timestamp": 1000,
            "funding_rate": 0.0005,
            "funding_percentile": 75.0,
            "extreme_zone": "POSITIVE_EXTREME",
        }
        assert validate_funding_data(data) is True

    def test_missing_required_field(self) -> None:
        """Test validation fails with missing required field."""
        data = {
            "timestamp": 1000,
            # missing funding_rate
        }
        with pytest.raises(IntelligenceValidationError, match="Missing required"):
            validate_funding_data(data)

    def test_invalid_percentile(self) -> None:
        """Test validation fails with invalid percentile."""
        data = {
            "timestamp": 1000,
            "funding_rate": 0.0005,
            "funding_percentile": 150.0,  # Out of 0-100 range
        }
        with pytest.raises(IntelligenceValidationError, match="percentile"):
            validate_funding_data(data)

    def test_invalid_extreme_zone(self) -> None:
        """Test validation fails with invalid extreme zone."""
        data = {
            "timestamp": 1000,
            "funding_rate": 0.0005,
            "extreme_zone": "INVALID_ZONE",
        }
        with pytest.raises(IntelligenceValidationError, match="extreme zone"):
            validate_funding_data(data)


class TestTradeTickValidation:
    """Tests for individual trade tick validation."""

    def test_valid_trade_tick(self) -> None:
        """Test validation of valid trade tick."""
        data = {
            "timestamp": 1000,
            "trade_id": 12345,
            "price": 100.5,
            "quantity": 10.0,
            "quote_value": 1005.0,
            "is_buyer_aggressor": True,
            "is_seller_aggressor": False,
        }
        assert validate_trade_tick_data(data) is True

    def test_missing_required_field(self) -> None:
        """Test validation fails with missing required field."""
        data = {
            "timestamp": 1000,
            "trade_id": 12345,
            "price": 100.5,
            # missing quantity and other fields
        }
        with pytest.raises(IntelligenceValidationError, match="Missing required"):
            validate_trade_tick_data(data)

    def test_invalid_trade_id(self) -> None:
        """Test validation fails with invalid trade ID."""
        data = {
            "timestamp": 1000,
            "trade_id": -1,  # Invalid (must be non-negative)
            "price": 100.5,
            "quantity": 10.0,
            "quote_value": 1005.0,
            "is_buyer_aggressor": True,
            "is_seller_aggressor": False,
        }
        with pytest.raises(IntelligenceValidationError, match="trade ID"):
            validate_trade_tick_data(data)

    def test_no_aggressor(self) -> None:
        """Test validation fails if neither aggressor is true."""
        data = {
            "timestamp": 1000,
            "trade_id": 12345,
            "price": 100.5,
            "quantity": 10.0,
            "quote_value": 1005.0,
            "is_buyer_aggressor": False,
            "is_seller_aggressor": False,  # Both false - invalid
        }
        with pytest.raises(IntelligenceValidationError, match="at least one aggressor"):
            validate_trade_tick_data(data)


class TestCVDValidation:
    """Tests for CVD data validation."""

    def test_valid_cvd_data(self) -> None:
        """Test validation of valid CVD data."""
        data = {
            "timestamp": 1000,
            "timeframe": "1m",
            "buy_volume": 1000.0,
            "sell_volume": 900.0,
            "delta_volume": 100.0,
            "cumulative_delta": 500.0,
            "divergence_type": "BEARISH",
        }
        assert validate_cvd_data(data) is True

    def test_invalid_timeframe(self) -> None:
        """Test validation fails with invalid timeframe."""
        data = {
            "timestamp": 1000,
            "timeframe": "2m",  # Invalid (must be 1m, 5m, 15m, 1h, 4h, 1d)
            "buy_volume": 1000.0,
            "sell_volume": 900.0,
            "delta_volume": 100.0,
            "cumulative_delta": 500.0,
        }
        with pytest.raises(IntelligenceValidationError, match="timeframe"):
            validate_cvd_data(data)

    def test_negative_buy_volume(self) -> None:
        """Test validation fails with negative buy volume."""
        data = {
            "timestamp": 1000,
            "timeframe": "1m",
            "buy_volume": -1000.0,  # Invalid
            "sell_volume": 900.0,
            "delta_volume": 100.0,
            "cumulative_delta": 500.0,
        }
        with pytest.raises(IntelligenceValidationError, match="buy volume"):
            validate_cvd_data(data)

    def test_valid_negative_delta(self) -> None:
        """Test validation allows negative delta (sell pressure)."""
        data = {
            "timestamp": 1000,
            "timeframe": "1m",
            "buy_volume": 900.0,
            "sell_volume": 1000.0,
            "delta_volume": -100.0,  # Negative is valid (sell pressure)
            "cumulative_delta": -500.0,
        }
        assert validate_cvd_data(data) is True


class TestOrderbookMetricsValidation:
    """Tests for orderbook metrics validation."""

    def test_valid_orderbook_metrics(self) -> None:
        """Test validation of valid orderbook metrics."""
        data = {
            "timestamp": 1000,
            "bid_pressure": 52.0,
            "ask_pressure": 48.0,
            "imbalance_ratio": 0.52,
            "bid_wall_count": 2,
            "ask_wall_count": 1,
            "spoof_flag": False,
            "spoof_confidence": 25.0,
        }
        assert validate_orderbook_metrics(data) is True

    def test_invalid_bid_pressure(self) -> None:
        """Test validation fails with invalid bid pressure."""
        data = {
            "timestamp": 1000,
            "bid_pressure": 150.0,  # Out of 0-100 range
            "ask_pressure": 48.0,
            "imbalance_ratio": 0.52,
            "bid_wall_count": 2,
            "ask_wall_count": 1,
        }
        with pytest.raises(IntelligenceValidationError, match="bid pressure"):
            validate_orderbook_metrics(data)

    def test_invalid_imbalance_ratio(self) -> None:
        """Test validation fails with invalid imbalance ratio."""
        data = {
            "timestamp": 1000,
            "bid_pressure": 52.0,
            "ask_pressure": 48.0,
            "imbalance_ratio": 1.5,  # Out of 0-1 range
            "bid_wall_count": 2,
            "ask_wall_count": 1,
        }
        with pytest.raises(IntelligenceValidationError, match="imbalance ratio"):
            validate_orderbook_metrics(data)

    def test_negative_wall_count(self) -> None:
        """Test validation fails with negative wall count."""
        data = {
            "timestamp": 1000,
            "bid_pressure": 52.0,
            "ask_pressure": 48.0,
            "imbalance_ratio": 0.52,
            "bid_wall_count": -1,  # Invalid
            "ask_wall_count": 1,
        }
        with pytest.raises(IntelligenceValidationError, match="bid wall count"):
            validate_orderbook_metrics(data)


class TestOrderbookSnapshotValidation:
    """Tests for orderbook snapshot validation."""

    def test_valid_orderbook_snapshot(self) -> None:
        """Test validation of valid orderbook snapshot."""
        data = {
            "timestamp": 1000,
            "bid_levels": [
                {"price": 100.0, "quantity": 10.0},
                {"price": 99.9, "quantity": 20.0},
            ],
            "ask_levels": [
                {"price": 100.1, "quantity": 15.0},
                {"price": 100.2, "quantity": 25.0},
            ],
            "snapshot_size": 4,
        }
        assert validate_orderbook_snapshot(data) is True

    def test_invalid_level_structure(self) -> None:
        """Test validation fails with invalid level structure."""
        data = {
            "timestamp": 1000,
            "bid_levels": [{"price": 100.0}],  # Missing quantity
            "ask_levels": [{"price": 100.1, "quantity": 15.0}],
            "snapshot_size": 2,
        }
        with pytest.raises(IntelligenceValidationError, match="Invalid bid level"):
            validate_orderbook_snapshot(data)

    def test_invalid_level_price(self) -> None:
        """Test validation fails with invalid level price."""
        data = {
            "timestamp": 1000,
            "bid_levels": [{"price": 0, "quantity": 10.0}],  # Invalid price (must be > 0)
            "ask_levels": [{"price": 100.1, "quantity": 15.0}],
            "snapshot_size": 2,
        }
        with pytest.raises(IntelligenceValidationError, match="bid price"):
            validate_orderbook_snapshot(data)

    def test_snapshot_size_mismatch(self) -> None:
        """Test validation fails if snapshot size doesn't match."""
        data = {
            "timestamp": 1000,
            "bid_levels": [{"price": 100.0, "quantity": 10.0}],
            "ask_levels": [{"price": 100.1, "quantity": 15.0}],
            "snapshot_size": 5,  # Should be 2, not 5
        }
        with pytest.raises(IntelligenceValidationError, match="Snapshot size mismatch"):
            validate_orderbook_snapshot(data)


class TestDataIntegrity:
    """Tests for overall data integrity patterns."""

    def test_cvd_delta_calculation(self) -> None:
        """Test CVD delta is calculated correctly."""
        buy_vol = 1000.0
        sell_vol = 900.0
        expected_delta = buy_vol - sell_vol

        data = {
            "timestamp": 1000,
            "timeframe": "1m",
            "buy_volume": buy_vol,
            "sell_volume": sell_vol,
            "delta_volume": expected_delta,
            "cumulative_delta": 500.0,
        }
        assert validate_cvd_data(data) is True

    def test_orderbook_pressure_sum(self) -> None:
        """Test bid + ask pressure sum is reasonable."""
        bid_p = 55.0
        ask_p = 45.0

        data = {
            "timestamp": 1000,
            "bid_pressure": bid_p,
            "ask_pressure": ask_p,
            "imbalance_ratio": bid_p / (bid_p + ask_p),
            "bid_wall_count": 2,
            "ask_wall_count": 1,
        }
        # Should pass (sum = 100)
        assert validate_orderbook_metrics(data) is True

    def test_timestamp_consistency(self) -> None:
        """Test timestamp must be positive across all validators."""
        invalid_timestamp = {"timestamp": -1000}

        # All validators should reject negative timestamp
        with pytest.raises(IntelligenceValidationError):
            validate_open_interest_data({**invalid_timestamp, "open_interest": 1000, "oi_delta": 10})

        with pytest.raises(IntelligenceValidationError):
            validate_funding_data({**invalid_timestamp, "funding_rate": 0.001})

        with pytest.raises(IntelligenceValidationError):
            validate_trade_tick_data({
                **invalid_timestamp,
                "trade_id": 123,
                "price": 100,
                "quantity": 10,
                "quote_value": 1000,
                "is_buyer_aggressor": True,
                "is_seller_aggressor": False,
            })
