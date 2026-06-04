"""
Phase 2 Intelligence Data Validators.

Comprehensive validation for all market intelligence modules:
- Open Interest data
- Funding rates
- Trade ticks
- CVD calculations
- Orderbook metrics

Ensures data integrity before persistence and analysis.
"""
from __future__ import annotations

import logging
from typing import Any, Optional

logger = logging.getLogger(__name__)


class IntelligenceValidationError(Exception):
    """Raised when intelligence data validation fails."""

    pass


def validate_open_interest_data(data: dict[str, Any]) -> bool:
    """
    Validate open interest data before persistence.

    Args:
        data: Dictionary containing OI data

    Returns:
        True if valid

    Raises:
        IntelligenceValidationError: If validation fails
    """
    required_fields = {"timestamp", "open_interest", "oi_delta"}

    missing = required_fields - set(data.keys())
    if missing:
        raise IntelligenceValidationError(f"Missing required OI fields: {missing}")

    # Validate timestamp
    if not isinstance(data["timestamp"], int) or data["timestamp"] <= 0:
        raise IntelligenceValidationError(f"Invalid timestamp: {data['timestamp']}")

    # Validate OI (cannot be negative)
    if not isinstance(data["open_interest"], (int, float)) or data["open_interest"] < 0:
        raise IntelligenceValidationError(f"Invalid OI: {data['open_interest']}")

    # Validate delta can be positive or negative
    if not isinstance(data["oi_delta"], (int, float)):
        raise IntelligenceValidationError(f"Invalid OI delta: {data['oi_delta']}")

    # Validate velocity if present
    if "oi_velocity" in data and data["oi_velocity"] is not None:
        if not isinstance(data["oi_velocity"], (int, float)):
            raise IntelligenceValidationError(f"Invalid OI velocity: {data['oi_velocity']}")

    # Validate divergence flag
    if "divergence_flag" in data and not isinstance(data["divergence_flag"], bool):
        raise IntelligenceValidationError(f"Invalid divergence flag: {data['divergence_flag']}")

    # Validate divergence type if present
    if "divergence_type" in data and data["divergence_type"] is not None:
        valid_types = {"BULLISH", "BEARISH", "NEUTRAL"}
        if data["divergence_type"] not in valid_types:
            raise IntelligenceValidationError(
                f"Invalid divergence type: {data['divergence_type']}"
            )

    return True


def validate_funding_data(data: dict[str, Any]) -> bool:
    """
    Validate funding rate data before persistence.

    Args:
        data: Dictionary containing funding data

    Returns:
        True if valid

    Raises:
        IntelligenceValidationError: If validation fails
    """
    required_fields = {"timestamp", "funding_rate"}

    missing = required_fields - set(data.keys())
    if missing:
        raise IntelligenceValidationError(f"Missing required funding fields: {missing}")

    # Validate timestamp
    if not isinstance(data["timestamp"], int) or data["timestamp"] <= 0:
        raise IntelligenceValidationError(f"Invalid timestamp: {data['timestamp']}")

    # Validate funding rate (typically -0.001 to +0.001)
    if not isinstance(data["funding_rate"], (int, float)):
        raise IntelligenceValidationError(f"Invalid funding rate: {data['funding_rate']}")

    if not (-0.01 < data["funding_rate"] < 0.01):
        logger.warning(f"Unusual funding rate: {data['funding_rate']}")

    # Validate percentile if present
    if "funding_percentile" in data and data["funding_percentile"] is not None:
        if not (0 <= data["funding_percentile"] <= 100):
            raise IntelligenceValidationError(
                f"Invalid percentile: {data['funding_percentile']}"
            )

    # Validate extreme zone if present
    if "extreme_zone" in data and data["extreme_zone"] is not None:
        valid_zones = {"POSITIVE_EXTREME", "NEGATIVE_EXTREME", "NEUTRAL"}
        if data["extreme_zone"] not in valid_zones:
            raise IntelligenceValidationError(f"Invalid extreme zone: {data['extreme_zone']}")

    return True


def validate_trade_tick_data(data: dict[str, Any]) -> bool:
    """
    Validate individual trade tick before persistence.

    Args:
        data: Dictionary containing trade tick data

    Returns:
        True if valid

    Raises:
        IntelligenceValidationError: If validation fails
    """
    required_fields = {
        "timestamp",
        "trade_id",
        "price",
        "quantity",
        "quote_value",
        "is_buyer_aggressor",
        "is_seller_aggressor",
    }

    missing = required_fields - set(data.keys())
    if missing:
        raise IntelligenceValidationError(f"Missing required trade fields: {missing}")

    # Validate timestamp
    if not isinstance(data["timestamp"], int) or data["timestamp"] <= 0:
        raise IntelligenceValidationError(f"Invalid timestamp: {data['timestamp']}")

    # Validate trade ID (unique identifier)
    if not isinstance(data["trade_id"], int) or data["trade_id"] < 0:
        raise IntelligenceValidationError(f"Invalid trade ID: {data['trade_id']}")

    # Validate price
    if not isinstance(data["price"], (int, float)) or data["price"] <= 0:
        raise IntelligenceValidationError(f"Invalid price: {data['price']}")

    # Validate quantity
    if not isinstance(data["quantity"], (int, float)) or data["quantity"] <= 0:
        raise IntelligenceValidationError(f"Invalid quantity: {data['quantity']}")

    # Validate quote value
    if not isinstance(data["quote_value"], (int, float)) or data["quote_value"] <= 0:
        raise IntelligenceValidationError(f"Invalid quote value: {data['quote_value']}")

    # Validate aggressor flags
    if not isinstance(data["is_buyer_aggressor"], bool):
        raise IntelligenceValidationError(
            f"Invalid buyer aggressor flag: {data['is_buyer_aggressor']}"
        )

    if not isinstance(data["is_seller_aggressor"], bool):
        raise IntelligenceValidationError(
            f"Invalid seller aggressor flag: {data['is_seller_aggressor']}"
        )

    # Verify at least one aggressor is true
    if not (data["is_buyer_aggressor"] or data["is_seller_aggressor"]):
        raise IntelligenceValidationError("Trade must have at least one aggressor")

    return True


def validate_cvd_data(data: dict[str, Any]) -> bool:
    """
    Validate CVD (Cumulative Volume Delta) data before persistence.

    Args:
        data: Dictionary containing CVD data

    Returns:
        True if valid

    Raises:
        IntelligenceValidationError: If validation fails
    """
    required_fields = {
        "timestamp",
        "timeframe",
        "buy_volume",
        "sell_volume",
        "delta_volume",
        "cumulative_delta",
    }

    missing = required_fields - set(data.keys())
    if missing:
        raise IntelligenceValidationError(f"Missing required CVD fields: {missing}")

    # Validate timestamp
    if not isinstance(data["timestamp"], int) or data["timestamp"] <= 0:
        raise IntelligenceValidationError(f"Invalid timestamp: {data['timestamp']}")

    # Validate timeframe
    valid_timeframes = {"1m", "5m", "15m", "1h", "4h", "1d"}
    if data["timeframe"] not in valid_timeframes:
        raise IntelligenceValidationError(f"Invalid timeframe: {data['timeframe']}")

    # Validate volumes (cannot be negative)
    if not isinstance(data["buy_volume"], (int, float)) or data["buy_volume"] < 0:
        raise IntelligenceValidationError(f"Invalid buy volume: {data['buy_volume']}")

    if not isinstance(data["sell_volume"], (int, float)) or data["sell_volume"] < 0:
        raise IntelligenceValidationError(f"Invalid sell volume: {data['sell_volume']}")

    # Validate delta (buy_volume - sell_volume, can be negative)
    if not isinstance(data["delta_volume"], (int, float)):
        raise IntelligenceValidationError(f"Invalid delta volume: {data['delta_volume']}")

    # Validate cumulative delta
    if not isinstance(data["cumulative_delta"], (int, float)):
        raise IntelligenceValidationError(f"Invalid cumulative delta: {data['cumulative_delta']}")

    # Validate divergence type if present
    if "divergence_type" in data and data["divergence_type"] is not None:
        valid_types = {"BULLISH", "BEARISH", "NEUTRAL"}
        if data["divergence_type"] not in valid_types:
            raise IntelligenceValidationError(
                f"Invalid CVD divergence type: {data['divergence_type']}"
            )

    return True


def validate_orderbook_metrics(data: dict[str, Any]) -> bool:
    """
    Validate orderbook metrics before persistence.

    Args:
        data: Dictionary containing orderbook metrics

    Returns:
        True if valid

    Raises:
        IntelligenceValidationError: If validation fails
    """
    required_fields = {
        "timestamp",
        "bid_pressure",
        "ask_pressure",
        "imbalance_ratio",
        "bid_wall_count",
        "ask_wall_count",
    }

    missing = required_fields - set(data.keys())
    if missing:
        raise IntelligenceValidationError(f"Missing required orderbook fields: {missing}")

    # Validate timestamp
    if not isinstance(data["timestamp"], int) or data["timestamp"] <= 0:
        raise IntelligenceValidationError(f"Invalid timestamp: {data['timestamp']}")

    # Validate bid/ask pressure (should be percentages 0-100)
    if not isinstance(data["bid_pressure"], (int, float)) or not (
        0 <= data["bid_pressure"] <= 100
    ):
        raise IntelligenceValidationError(f"Invalid bid pressure: {data['bid_pressure']}")

    if not isinstance(data["ask_pressure"], (int, float)) or not (
        0 <= data["ask_pressure"] <= 100
    ):
        raise IntelligenceValidationError(f"Invalid ask pressure: {data['ask_pressure']}")

    # Bid + Ask pressure should roughly equal 100
    total_pressure = data["bid_pressure"] + data["ask_pressure"]
    if not (95 <= total_pressure <= 105):
        logger.warning(f"Bid + Ask pressure = {total_pressure}, expected ~100")

    # Validate imbalance ratio (0-1)
    if not isinstance(data["imbalance_ratio"], (int, float)) or not (
        0 <= data["imbalance_ratio"] <= 1
    ):
        raise IntelligenceValidationError(f"Invalid imbalance ratio: {data['imbalance_ratio']}")

    # Validate wall counts (non-negative integers)
    if not isinstance(data["bid_wall_count"], int) or data["bid_wall_count"] < 0:
        raise IntelligenceValidationError(f"Invalid bid wall count: {data['bid_wall_count']}")

    if not isinstance(data["ask_wall_count"], int) or data["ask_wall_count"] < 0:
        raise IntelligenceValidationError(f"Invalid ask wall count: {data['ask_wall_count']}")

    # Validate spoof flag if present
    if "spoof_flag" in data and not isinstance(data["spoof_flag"], bool):
        raise IntelligenceValidationError(f"Invalid spoof flag: {data['spoof_flag']}")

    # Validate spoof confidence if present (0-100)
    if "spoof_confidence" in data and data["spoof_confidence"] is not None:
        if not (0 <= data["spoof_confidence"] <= 100):
            raise IntelligenceValidationError(
                f"Invalid spoof confidence: {data['spoof_confidence']}"
            )

    return True


def validate_orderbook_snapshot(data: dict[str, Any]) -> bool:
    """
    Validate orderbook snapshot before persistence.

    Args:
        data: Dictionary containing orderbook snapshot

    Returns:
        True if valid

    Raises:
        IntelligenceValidationError: If validation fails
    """
    required_fields = {"timestamp", "bid_levels", "ask_levels", "snapshot_size"}

    missing = required_fields - set(data.keys())
    if missing:
        raise IntelligenceValidationError(f"Missing snapshot fields: {missing}")

    # Validate timestamp
    if not isinstance(data["timestamp"], int) or data["timestamp"] <= 0:
        raise IntelligenceValidationError(f"Invalid timestamp: {data['timestamp']}")

    # Validate bid levels (list of dicts with price/quantity)
    if not isinstance(data["bid_levels"], list):
        raise IntelligenceValidationError("bid_levels must be a list")

    for level in data["bid_levels"]:
        if not isinstance(level, dict) or "price" not in level or "quantity" not in level:
            raise IntelligenceValidationError("Invalid bid level structure")

        if not isinstance(level["price"], (int, float)) or level["price"] <= 0:
            raise IntelligenceValidationError(f"Invalid bid price: {level['price']}")

        if not isinstance(level["quantity"], (int, float)) or level["quantity"] <= 0:
            raise IntelligenceValidationError(f"Invalid bid quantity: {level['quantity']}")

    # Validate ask levels
    if not isinstance(data["ask_levels"], list):
        raise IntelligenceValidationError("ask_levels must be a list")

    for level in data["ask_levels"]:
        if not isinstance(level, dict) or "price" not in level or "quantity" not in level:
            raise IntelligenceValidationError("Invalid ask level structure")

        if not isinstance(level["price"], (int, float)) or level["price"] <= 0:
            raise IntelligenceValidationError(f"Invalid ask price: {level['price']}")

        if not isinstance(level["quantity"], (int, float)) or level["quantity"] <= 0:
            raise IntelligenceValidationError(f"Invalid ask quantity: {level['quantity']}")

    # Validate snapshot size
    expected_size = len(data["bid_levels"]) + len(data["ask_levels"])
    if data["snapshot_size"] != expected_size:
        raise IntelligenceValidationError(
            f"Snapshot size mismatch: {data['snapshot_size']} vs {expected_size}"
        )

    return True


def validate_session_record(data: dict[str, Any]) -> bool:
    """
    Validate session intelligence record before persistence.

    Args:
        data: Dictionary containing session data

    Returns:
        True if valid

    Raises:
        IntelligenceValidationError: If validation fails
    """
    required_fields = {"timestamp", "session_name", "session_strength"}
    missing = required_fields - set(data.keys())
    if missing:
        raise IntelligenceValidationError(f"Missing required session fields: {missing}")

    # Validate timestamp
    if not isinstance(data["timestamp"], int) or data["timestamp"] <= 0:
        raise IntelligenceValidationError(f"Invalid timestamp: {data['timestamp']}")

    # Validate session name
    valid_sessions = {"ASIA", "LONDON", "NEW_YORK"}
    parts = data["session_name"].split(",")
    for part in parts:
        if part not in valid_sessions:
            raise IntelligenceValidationError(f"Invalid session name: {data['session_name']}")

    # Validate session strength
    if not isinstance(data["session_strength"], (int, float)) or data["session_strength"] < 0:
        raise IntelligenceValidationError(f"Invalid session strength: {data['session_strength']}")

    # Validate flags
    for flag in ["overlap_flag", "transition_flag"]:
        if flag in data and not isinstance(data[flag], bool):
            raise IntelligenceValidationError(f"Invalid {flag}: {data[flag]}")

    return True


def validate_regime_record(data: dict[str, Any]) -> bool:
    """
    Validate market regime record before persistence.

    Args:
        data: Dictionary containing market regime data

    Returns:
        True if valid

    Raises:
        IntelligenceValidationError: If validation fails
    """
    required_fields = {
        "timestamp",
        "market_regime",
        "atr",
        "adx",
        "volatility_percentile",
        "rvol",
        "confidence_score",
    }
    missing = required_fields - set(data.keys())
    if missing:
        raise IntelligenceValidationError(f"Missing required regime fields: {missing}")

    # Validate timestamp
    if not isinstance(data["timestamp"], int) or data["timestamp"] <= 0:
        raise IntelligenceValidationError(f"Invalid timestamp: {data['timestamp']}")

    # Validate market regime
    valid_regimes = {"TRENDING", "RANGING", "VOLATILE", "LOW_VOL"}
    if data["market_regime"] not in valid_regimes:
        raise IntelligenceValidationError(f"Invalid market regime: {data['market_regime']}")

    # Validate numeric fields
    for num_field in ["atr", "adx", "volatility_percentile", "rvol", "confidence_score"]:
        if not isinstance(data[num_field], (int, float)):
            raise IntelligenceValidationError(f"Invalid {num_field}: {data[num_field]}")

    if data["atr"] < 0:
        raise IntelligenceValidationError(f"ATR cannot be negative: {data['atr']}")
    if not (0 <= data["adx"] <= 100):
        raise IntelligenceValidationError(f"ADX must be between 0 and 100: {data['adx']}")
    if not (0 <= data["volatility_percentile"] <= 100):
        raise IntelligenceValidationError(
            f"Volatility percentile must be between 0 and 100: {data['volatility_percentile']}"
        )
    if data["rvol"] < 0:
        raise IntelligenceValidationError(f"RVOL cannot be negative: {data['rvol']}")
    if not (0.0 <= data["confidence_score"] <= 1.0):
        raise IntelligenceValidationError(
            f"Confidence score must be between 0 and 1.0: {data['confidence_score']}"
        )

    return True


def validate_feature_store_record(data: dict[str, Any]) -> bool:
    """
    Validate feature store record before persistence.

    Args:
        data: Dictionary containing feature store data

    Returns:
        True if valid

    Raises:
        IntelligenceValidationError: If validation fails
    """
    required_fields = {"timestamp", "feature_version"}
    missing = required_fields - set(data.keys())
    if missing:
        raise IntelligenceValidationError(f"Missing required feature store fields: {missing}")

    # Validate timestamp
    if not isinstance(data["timestamp"], int) or data["timestamp"] <= 0:
        raise IntelligenceValidationError(f"Invalid timestamp: {data['timestamp']}")

    # Validate feature version
    if not isinstance(data["feature_version"], int) or data["feature_version"] <= 0:
        raise IntelligenceValidationError(f"Invalid feature version: {data['feature_version']}")

    # Validate market regime if present
    valid_regimes = {None, "TRENDING", "RANGING", "VOLATILE", "LOW_VOL"}
    if "market_regime" in data and data["market_regime"] not in valid_regimes:
        raise IntelligenceValidationError(f"Invalid feature market regime: {data['market_regime']}")

    # Validate that other columns, if present and not None, are of numeric type
    for key, val in data.items():
        if key in ["timestamp", "feature_version", "created_at", "market_regime"]:
            continue
        if val is not None and not isinstance(val, (int, float, bool)):
            raise IntelligenceValidationError(f"Field {key} must be numeric or boolean, got {type(val)}")

    return True


# ============================================================================
# PHASE 3.1 VALIDATORS
# ============================================================================

def validate_market_structure_record(data: dict[str, Any]) -> bool:
    required_fields = {
        "timestamp", "timeframe", "swing_type", "structure_level", 
        "internal_external_flag", "higher_lower_flag"
    }
    missing = required_fields - set(data.keys())
    if missing:
        raise IntelligenceValidationError(f"Missing required structure fields: {missing}")
    
    if not isinstance(data["timestamp"], int) or data["timestamp"] <= 0:
        raise IntelligenceValidationError(f"Invalid timestamp: {data['timestamp']}")
    if not isinstance(data["structure_level"], (int, float)):
        raise IntelligenceValidationError(f"Invalid structure_level: {data['structure_level']}")

    valid_swings = {"SWING_HIGH", "SWING_LOW"}
    if data["swing_type"] not in valid_swings:
        raise IntelligenceValidationError(f"Invalid swing type: {data['swing_type']}")
        
    return True


def validate_bos_record(data: dict[str, Any]) -> bool:
    required_fields = {
        "timestamp", "timeframe", "bos_type", "internal_external_flag", "quality_score"
    }
    missing = required_fields - set(data.keys())
    if missing:
        raise IntelligenceValidationError(f"Missing required BOS fields: {missing}")

    if not isinstance(data["timestamp"], int) or data["timestamp"] <= 0:
        raise IntelligenceValidationError(f"Invalid timestamp: {data['timestamp']}")

    valid_bos_types = {"BULLISH", "BEARISH"}
    if data["bos_type"] not in valid_bos_types:
        raise IntelligenceValidationError(f"Invalid BOS type: {data['bos_type']}")

    valid_qualities = {"HIGH", "MEDIUM", "LOW"}
    if data["quality_score"] not in valid_qualities:
        raise IntelligenceValidationError(f"Invalid quality score: {data['quality_score']}")

    return True


def validate_choch_record(data: dict[str, Any]) -> bool:
    required_fields = {
        "timestamp", "timeframe", "choch_type", "confluence_score",
        "cvd_divergence_flag", "liquidity_sweep_flag", "funding_extreme_flag"
    }
    missing = required_fields - set(data.keys())
    if missing:
        raise IntelligenceValidationError(f"Missing required CHOCH fields: {missing}")

    if not isinstance(data["timestamp"], int) or data["timestamp"] <= 0:
        raise IntelligenceValidationError(f"Invalid timestamp: {data['timestamp']}")

    if not isinstance(data["confluence_score"], (int, float)) or not (0.0 <= data["confluence_score"] <= 1.0):
        raise IntelligenceValidationError(f"Invalid confluence score: {data['confluence_score']}")

    return True


def validate_liquidity_record(data: dict[str, Any]) -> bool:
    required_fields = {
        "timestamp", "timeframe", "liquidity_type", "liquidity_level",
        "liquidity_strength", "sweep_status", "untapped_flag"
    }
    missing = required_fields - set(data.keys())
    if missing:
        raise IntelligenceValidationError(f"Missing required liquidity fields: {missing}")

    if not isinstance(data["timestamp"], int) or data["timestamp"] <= 0:
        raise IntelligenceValidationError(f"Invalid timestamp: {data['timestamp']}")

    if not isinstance(data["liquidity_level"], (int, float)):
        raise IntelligenceValidationError(f"Invalid liquidity level: {data['liquidity_level']}")

    valid_statuses = {"UNTAPPED", "PARTIAL", "SWEPT"}
    if data["sweep_status"] not in valid_statuses:
        raise IntelligenceValidationError(f"Invalid sweep status: {data['sweep_status']}")

    return True


def validate_liquidity_sweep_record(data: dict[str, Any]) -> bool:
    required_fields = {
        "timestamp", "timeframe", "sweep_type", "aggression_score", "reversal_probability"
    }
    missing = required_fields - set(data.keys())
    if missing:
        raise IntelligenceValidationError(f"Missing required sweep fields: {missing}")

    if not isinstance(data["timestamp"], int) or data["timestamp"] <= 0:
        raise IntelligenceValidationError(f"Invalid timestamp: {data['timestamp']}")

    if not isinstance(data["aggression_score"], (int, float)) or not (0.0 <= data["aggression_score"] <= 1.0):
        raise IntelligenceValidationError(f"Invalid aggression score: {data['aggression_score']}")

    return True


def validate_fvg_record(data: dict[str, Any]) -> bool:
    required_fields = {
        "timestamp", "timeframe", "fvg_type", "gap_size", "fill_percentage",
        "mitigation_state", "quality_score"
    }
    missing = required_fields - set(data.keys())
    if missing:
        raise IntelligenceValidationError(f"Missing required FVG fields: {missing}")

    if not isinstance(data["timestamp"], int) or data["timestamp"] <= 0:
        raise IntelligenceValidationError(f"Invalid timestamp: {data['timestamp']}")

    if not isinstance(data["gap_size"], (int, float)) or data["gap_size"] <= 0:
        raise IntelligenceValidationError(f"Invalid gap size: {data['gap_size']}")

    valid_states = {"UNMITIGATED", "PARTIAL", "FULLY_MITIGATED"}
    if data["mitigation_state"] not in valid_states:
        raise IntelligenceValidationError(f"Invalid mitigation state: {data['mitigation_state']}")

    return True


# ============================================================================
# PHASE 3.2 VALIDATORS
# ============================================================================

def validate_orderblock_record(data: dict[str, Any]) -> bool:
    required_fields = {
        "timestamp", "timeframe", "ob_type", "block_level", "mitigation_state"
    }
    missing = required_fields - set(data.keys())
    if missing:
        raise IntelligenceValidationError(f"Missing required orderblock fields: {missing}")

    if not isinstance(data["timestamp"], int) or data["timestamp"] <= 0:
        raise IntelligenceValidationError(f"Invalid timestamp: {data['timestamp']}")

    valid_types = {"BULLISH_OB", "BEARISH_OB", "BREAKER_BLOCK", "MITIGATION_BLOCK"}
    if data["ob_type"] not in valid_types:
        raise IntelligenceValidationError(f"Invalid orderblock type: {data['ob_type']}")

    valid_states = {"FRESH", "PARTIAL", "FULLY_MITIGATED", "INVALIDATED"}
    if data["mitigation_state"] not in valid_states:
        raise IntelligenceValidationError(f"Invalid mitigation state: {data['mitigation_state']}")

    return True


def validate_pd_array_record(data: dict[str, Any]) -> bool:
    required_fields = {
        "timestamp", "timeframe", "range_high", "range_low", "equilibrium",
        "premium_zone", "discount_zone", "premium_discount_state"
    }
    missing = required_fields - set(data.keys())
    if missing:
        raise IntelligenceValidationError(f"Missing required PD array fields: {missing}")

    if not isinstance(data["timestamp"], int) or data["timestamp"] <= 0:
        raise IntelligenceValidationError(f"Invalid timestamp: {data['timestamp']}")

    if data["range_high"] <= data["range_low"]:
        raise IntelligenceValidationError("Range high must be greater than range low")

    valid_states = {"PREMIUM", "DISCOUNT", "EQUILIBRIUM"}
    if data["premium_discount_state"] not in valid_states:
        raise IntelligenceValidationError(f"Invalid PD state: {data['premium_discount_state']}")

    return True


def validate_trend_state_record(data: dict[str, Any]) -> bool:
    required_fields = {
        "timestamp", "timeframe", "trend_state"
    }
    missing = required_fields - set(data.keys())
    if missing:
        raise IntelligenceValidationError(f"Missing required trend state fields: {missing}")

    if not isinstance(data["timestamp"], int) or data["timestamp"] <= 0:
        raise IntelligenceValidationError(f"Invalid timestamp: {data['timestamp']}")

    valid_states = {"STRONG_BULLISH", "WEAK_BULLISH", "STRONG_BEARISH", "WEAK_BEARISH", "COMPRESSION", "EXPANSION", "DISTRIBUTION", "ACCUMULATION"}
    if data["trend_state"] not in valid_states:
        raise IntelligenceValidationError(f"Invalid trend state: {data['trend_state']}")

    return True


def validate_structure_confluence_record(data: dict[str, Any]) -> bool:
    required_fields = {
        "timestamp", "timeframe", "bullish_score", "bearish_score", 
        "confidence_score", "setup_grade"
    }
    missing = required_fields - set(data.keys())
    if missing:
        raise IntelligenceValidationError(f"Missing required structure confluence fields: {missing}")

    if not isinstance(data["timestamp"], int) or data["timestamp"] <= 0:
        raise IntelligenceValidationError(f"Invalid timestamp: {data['timestamp']}")

    valid_grades = {"A+", "A", "B", "NOISE"}
    if data["setup_grade"] not in valid_grades:
        raise IntelligenceValidationError(f"Invalid setup grade: {data['setup_grade']}")

    return True


def validate_structure_event_record(data: dict[str, Any]) -> bool:
    required_fields = {
        "timestamp", "timeframe", "event_type"
    }
    missing = required_fields - set(data.keys())
    if missing:
        raise IntelligenceValidationError(f"Missing required structure event fields: {missing}")

    if not isinstance(data["timestamp"], int) or data["timestamp"] <= 0:
        raise IntelligenceValidationError(f"Invalid timestamp: {data['timestamp']}")

    return True


# ============================================================================
# PHASE 4.1 VALIDATORS
# ============================================================================

def validate_signal_context_record(data: dict[str, Any]) -> bool:
    required_fields = {"timestamp", "timeframe"}
    missing = required_fields - set(data.keys())
    if missing:
        raise IntelligenceValidationError(f"Missing required signal context fields: {missing}")

    if not isinstance(data["timestamp"], int) or data["timestamp"] <= 0:
        raise IntelligenceValidationError(f"Invalid timestamp: {data['timestamp']}")

    return True


def validate_trade_candidate_record(data: dict[str, Any]) -> bool:
    required_fields = {"timestamp", "timeframe", "candidate_type", "candidate_score"}
    missing = required_fields - set(data.keys())
    if missing:
        raise IntelligenceValidationError(f"Missing required trade candidate fields: {missing}")

    if data["candidate_type"] not in ("LONG", "SHORT"):
        raise IntelligenceValidationError(f"Invalid candidate type: {data['candidate_type']}")

    return True


def validate_signal_score_record(data: dict[str, Any]) -> bool:
    required_fields = {"timestamp", "timeframe", "bullish_score", "bearish_score", "signal_confidence"}
    missing = required_fields - set(data.keys())
    if missing:
        raise IntelligenceValidationError(f"Missing required signal score fields: {missing}")

    valid_tiers = {"INSTITUTIONAL", "HIGH", "MEDIUM", "NOISE"}
    if data.get("signal_tier") and data["signal_tier"] not in valid_tiers:
        raise IntelligenceValidationError(f"Invalid signal tier: {data['signal_tier']}")

    return True


def validate_risk_profile_record(data: dict[str, Any]) -> bool:
    required_fields = {"timestamp", "timeframe", "candidate_type", "entry_price", "stop_loss", "take_profit", "rr_ratio"}
    missing = required_fields - set(data.keys())
    if missing:
        raise IntelligenceValidationError(f"Missing required risk profile fields: {missing}")

    if data["candidate_type"] not in ("LONG", "SHORT"):
        raise IntelligenceValidationError(f"Invalid candidate type: {data['candidate_type']}")

    if data["rr_ratio"] < 0:
        raise IntelligenceValidationError(f"Invalid R:R ratio: {data['rr_ratio']}")

    return True


def validate_signal_validation_record(data: dict[str, Any]) -> bool:
    required_fields = {"timestamp", "timeframe", "candidate_type", "validation_status"}
    missing = required_fields - set(data.keys())
    if missing:
        raise IntelligenceValidationError(f"Missing required signal validation fields: {missing}")

    valid_statuses = {"VALID", "REJECTED", "WEAK_SIGNAL", "HIGH_RISK"}
    if data["validation_status"] not in valid_statuses:
        raise IntelligenceValidationError(f"Invalid validation status: {data['validation_status']}")

    return True


# ============================================================================
# PHASE 4.2 VALIDATORS
# ============================================================================

def validate_signal_state_record(data: dict[str, Any]) -> bool:
    required_fields = {"timestamp", "timeframe", "signal_id", "current_state"}
    missing = required_fields - set(data.keys())
    if missing:
        raise IntelligenceValidationError(f"Missing required signal state fields: {missing}")
    return True


def validate_trade_lifecycle_record(data: dict[str, Any]) -> bool:
    required_fields = {"timestamp", "timeframe", "signal_id", "trade_state", "trade_age"}
    missing = required_fields - set(data.keys())
    if missing:
        raise IntelligenceValidationError(f"Missing required trade lifecycle fields: {missing}")
    if not isinstance(data["trade_age"], int) or data["trade_age"] < 0:
        raise IntelligenceValidationError(f"Invalid trade_age: {data['trade_age']}")
    return True


def validate_execution_filter_record(data: dict[str, Any]) -> bool:
    required_fields = {"timestamp", "timeframe", "execution_status"}
    missing = required_fields - set(data.keys())
    if missing:
        raise IntelligenceValidationError(f"Missing required execution filter fields: {missing}")
    return True


def validate_alert_record(data: dict[str, Any]) -> bool:
    required_fields = {"timestamp", "timeframe", "alert_type", "alert_status", "delivery_status", "priority_level"}
    missing = required_fields - set(data.keys())
    if missing:
        raise IntelligenceValidationError(f"Missing required alert fields: {missing}")
    return True


def validate_signal_store_record(data: dict[str, Any]) -> bool:
    required_fields = {"timestamp", "timeframe", "signal_id"}
    missing = required_fields - set(data.keys())
    if missing:
        raise IntelligenceValidationError(f"Missing required signal store fields: {missing}")
    return True


def validate_signal_analytic_record(data: dict[str, Any]) -> bool:
    required_fields = {"timestamp", "timeframe", "metric_name", "metric_value"}
    missing = required_fields - set(data.keys())
    if missing:
        raise IntelligenceValidationError(f"Missing required signal analytic fields: {missing}")
    return True


# ============================================================================
# PHASE 5.1 VALIDATORS
# ============================================================================

def validate_replay_session_record(data: dict[str, Any]) -> bool:
    required_fields = {"session_id", "start_timestamp", "end_timestamp", "current_timestamp", "status"}
    missing = required_fields - set(data.keys())
    if missing:
        raise IntelligenceValidationError(f"Missing required replay session fields: {missing}")
    return True

def validate_backtest_record(data: dict[str, Any]) -> bool:
    required_fields = {"backtest_id", "session_id", "strategy_name", "status"}
    missing = required_fields - set(data.keys())
    if missing:
        raise IntelligenceValidationError(f"Missing required backtest fields: {missing}")
    return True

def validate_trade_outcome_record(data: dict[str, Any]) -> bool:
    required_fields = {"backtest_id", "signal_id", "entry_timestamp", "exit_timestamp", "outcome", "pnl", "rr_achieved"}
    missing = required_fields - set(data.keys())
    if missing:
        raise IntelligenceValidationError(f"Missing required trade outcome fields: {missing}")
    return True

def validate_expectancy_record(data: dict[str, Any]) -> bool:
    required_fields = {"backtest_id", "timeframe", "expectancy", "profit_factor", "win_rate", "avg_rr"}
    missing = required_fields - set(data.keys())
    if missing:
        raise IntelligenceValidationError(f"Missing required expectancy fields: {missing}")
    return True

def validate_feature_performance_record(data: dict[str, Any]) -> bool:
    required_fields = {"backtest_id", "feature_name", "feature_value", "win_rate", "avg_rr", "sample_size"}
    missing = required_fields - set(data.keys())
    if missing:
        raise IntelligenceValidationError(f"Missing required feature performance fields: {missing}")
    return True

def validate_regime_analytic_record(data: dict[str, Any]) -> bool:
    required_fields = {"backtest_id", "market_regime", "win_rate", "expectancy", "profit_factor", "total_trades"}
    missing = required_fields - set(data.keys())
    if missing:
        raise IntelligenceValidationError(f"Missing required regime analytic fields: {missing}")
    return True

def validate_session_analytic_record(data: dict[str, Any]) -> bool:
    required_fields = {"backtest_id", "session_name", "win_rate", "expectancy", "profit_factor", "total_trades"}
    missing = required_fields - set(data.keys())
    if missing:
        raise IntelligenceValidationError(f"Missing required session analytic fields: {missing}")
    return True


# ============================================================================
# PHASE 5.2 VALIDATORS
# ============================================================================

def validate_structure_analytic_record(data: dict[str, Any]) -> bool:
    required_fields = {"backtest_id", "structure_type", "win_rate", "profit_factor", "expectancy", "avg_rr", "total_trades"}
    missing = required_fields - set(data.keys())
    if missing:
        raise IntelligenceValidationError(f"Missing required structure analytic fields: {missing}")
    return True

def validate_monte_carlo_record(data: dict[str, Any]) -> bool:
    required_fields = {"backtest_id", "simulation_runs", "expected_drawdown", "worst_case_drawdown", "risk_of_ruin", "tail_risk"}
    missing = required_fields - set(data.keys())
    if missing:
        raise IntelligenceValidationError(f"Missing required monte carlo fields: {missing}")
    return True

def validate_parameter_optimization_record(data: dict[str, Any]) -> bool:
    required_fields = {"opt_run_id", "strategy_name", "parameters", "score"}
    missing = required_fields - set(data.keys())
    if missing:
        raise IntelligenceValidationError(f"Missing required parameter optimization fields: {missing}")
    return True

def validate_walk_forward_record(data: dict[str, Any]) -> bool:
    required_fields = {"wf_run_id", "strategy_name", "training_period", "validation_period", "forward_period", "walk_forward_score", "generalization_score"}
    missing = required_fields - set(data.keys())
    if missing:
        raise IntelligenceValidationError(f"Missing required walk forward fields: {missing}")
    return True

def validate_signal_quality_record(data: dict[str, Any]) -> bool:
    required_fields = {"signal_id", "quality_tier", "confidence_score", "historical_expectancy"}
    missing = required_fields - set(data.keys())
    if missing:
        raise IntelligenceValidationError(f"Missing required signal quality fields: {missing}")
    return True

def validate_strategy_status_record(data: dict[str, Any]) -> bool:
    required_fields = {"strategy_name", "status"}
    missing = required_fields - set(data.keys())
    if missing:
        raise IntelligenceValidationError(f"Missing required strategy status fields: {missing}")
    return True


# ============================================================================
# PHASE 6.1 VALIDATORS
# ============================================================================

def validate_feature_vector_record(data: dict[str, Any]) -> bool:
    required_fields = {"feature_id", "signal_id", "timestamp", "vector_data", "version"}
    missing = required_fields - set(data.keys())
    if missing:
        raise IntelligenceValidationError(f"Missing required feature vector fields: {missing}")
    return True

def validate_dataset_record(data: dict[str, Any]) -> bool:
    required_fields = {"dataset_id", "dataset_type", "file_path", "feature_version", "row_count", "start_timestamp", "end_timestamp"}
    missing = required_fields - set(data.keys())
    if missing:
        raise IntelligenceValidationError(f"Missing required dataset fields: {missing}")
    return True

def validate_label_record(data: dict[str, Any]) -> bool:
    required_fields = {"label_id", "signal_id", "version"}
    missing = required_fields - set(data.keys())
    if missing:
        raise IntelligenceValidationError(f"Missing required label fields: {missing}")
    if "target_binary" not in data and "target_multiclass" not in data:
        raise IntelligenceValidationError("Label must have either binary or multiclass target.")
    return True

def validate_model_registry_record(data: dict[str, Any]) -> bool:
    required_fields = {"model_id", "model_type", "version", "dataset_id", "hyperparameters", "metrics", "file_path"}
    missing = required_fields - set(data.keys())
    if missing:
        raise IntelligenceValidationError(f"Missing required model registry fields: {missing}")
    return True

def validate_feature_importance_record(data: dict[str, Any]) -> bool:
    required_fields = {"importance_id", "model_id", "feature_name", "importance_score", "importance_type"}
    missing = required_fields - set(data.keys())
    if missing:
        raise IntelligenceValidationError(f"Missing required feature importance fields: {missing}")
    return True

def validate_signal_probability_record(data: dict[str, Any]) -> bool:
    required_fields = {"prob_id", "signal_id", "model_id", "prob_win", "prob_loss", "expected_rr", "predicted_quality"}
    missing = required_fields - set(data.keys())
    if missing:
        raise IntelligenceValidationError(f"Missing required signal probability fields: {missing}")
    return True

def validate_calibration_metric_record(data: dict[str, Any]) -> bool:
    required_fields = {"cal_id", "model_id", "brier_score", "expected_calibration_error", "calibration_method"}
    missing = required_fields - set(data.keys())
    if missing:
        raise IntelligenceValidationError(f"Missing required calibration metric fields: {missing}")
    return True


# ============================================================================
# PHASE 6.2 VALIDATORS
# ============================================================================

def validate_regime_model_record(data: dict[str, Any]) -> bool:
    required_fields = {"regime_model_id", "timestamp", "regime", "model_version", "prediction", "confidence"}
    missing = required_fields - set(data.keys())
    if missing:
        raise IntelligenceValidationError(f"Missing required regime model fields: {missing}")
    return True

def validate_session_model_record(data: dict[str, Any]) -> bool:
    required_fields = {"session_model_id", "timestamp", "session_name", "model_version", "prediction", "confidence"}
    missing = required_fields - set(data.keys())
    if missing:
        raise IntelligenceValidationError(f"Missing required session model fields: {missing}")
    return True

def validate_model_monitoring_record(data: dict[str, Any]) -> bool:
    required_fields = {"monitor_id", "model_id", "timestamp", "metric_name", "metric_value"}
    missing = required_fields - set(data.keys())
    if missing:
        raise IntelligenceValidationError(f"Missing required model monitoring fields: {missing}")
    return True

def validate_ensemble_prediction_record(data: dict[str, Any]) -> bool:
    required_fields = {"ensemble_id", "signal_id", "timestamp", "final_prob_win", "final_expected_rr", "constituent_models"}
    missing = required_fields - set(data.keys())
    if missing:
        raise IntelligenceValidationError(f"Missing required ensemble prediction fields: {missing}")
    return True

def validate_signal_ranking_record(data: dict[str, Any]) -> bool:
    required_fields = {"ranking_id", "signal_id", "timestamp", "final_rank", "reasoning"}
    missing = required_fields - set(data.keys())
    if missing:
        raise IntelligenceValidationError(f"Missing required signal ranking fields: {missing}")
    return True

def validate_model_explanation_record(data: dict[str, Any]) -> bool:
    required_fields = {"explanation_id", "signal_id", "model_id", "explanation_text", "top_features"}
    missing = required_fields - set(data.keys())
    if missing:
        raise IntelligenceValidationError(f"Missing required model explanation fields: {missing}")
    return True

def validate_ai_analytic_record(data: dict[str, Any]) -> bool:
    required_fields = {"analytic_id", "model_id", "timestamp"}
    missing = required_fields - set(data.keys())
    if missing:
        raise IntelligenceValidationError(f"Missing required ai analytic fields: {missing}")
    return True


# ============================================================================
# PHASE 7.1 VALIDATORS
# ============================================================================

def validate_executive_decision_record(data: dict[str, Any]) -> bool:
    required_fields = {"decision_id", "signal_id", "timestamp", "verdict", "probability", "expected_rr", "risk_level", "reasoning", "invalidation_criteria"}
    missing = required_fields - set(data.keys())
    if missing:
        raise IntelligenceValidationError(f"Missing required executive decision fields: {missing}")
    return True

def validate_market_narrative_record(data: dict[str, Any]) -> bool:
    required_fields = {"narrative_id", "timestamp", "market_state", "narrative_text", "bias"}
    missing = required_fields - set(data.keys())
    if missing:
        raise IntelligenceValidationError(f"Missing required market narrative fields: {missing}")
    return True

def validate_heatmap_zone_record(data: dict[str, Any]) -> bool:
    required_fields = {"zone_id", "timestamp", "price_level", "zone_type", "intensity_score"}
    missing = required_fields - set(data.keys())
    if missing:
        raise IntelligenceValidationError(f"Missing required heatmap zone fields: {missing}")
    return True

def validate_signal_terminal_record(data: dict[str, Any]) -> bool:
    required_fields = {"terminal_id", "signal_id", "timestamp", "current_rank", "historical_win_rate", "sample_size", "reliability_score"}
    missing = required_fields - set(data.keys())
    if missing:
        raise IntelligenceValidationError(f"Missing required signal terminal fields: {missing}")
    return True

def validate_trade_replay_record(data: dict[str, Any]) -> bool:
    required_fields = {"replay_id", "signal_id", "timestamp", "reconstruction_data"}
    missing = required_fields - set(data.keys())
    if missing:
        raise IntelligenceValidationError(f"Missing required trade replay fields: {missing}")
    return True

def validate_ai_explanation_terminal_record(data: dict[str, Any]) -> bool:
    required_fields = {"explanation_terminal_id", "signal_id", "timestamp", "confidence_score", "top_contributors"}
    missing = required_fields - set(data.keys())
    if missing:
        raise IntelligenceValidationError(f"Missing required ai explanation terminal fields: {missing}")
    return True

def validate_risk_terminal_record(data: dict[str, Any]) -> bool:
    required_fields = {"risk_id", "timestamp", "current_risk_state", "expected_volatility", "signal_concentration"}
    missing = required_fields - set(data.keys())
    if missing:
        raise IntelligenceValidationError(f"Missing required risk terminal fields: {missing}")
    return True
