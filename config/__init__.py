"""
Production configuration module for SOLUSDT Binance Futures market data infrastructure.

Loads and validates environment variables from .env file. All required credentials
must be present at startup to prevent runtime failures in production deployments.

Environment variables:
    BINANCE_API_KEY: Binance Futures API key for historical data collection
    BINANCE_API_SECRET: Binance Futures API secret
    DATABASE_URL: PostgreSQL connection string

Raises:
    EnvironmentError: If any required environment variable is missing or empty
"""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

# ============================================================================
# ENVIRONMENT & PATHS
# ============================================================================

BASE_DIR: Path = Path(__file__).resolve().parent.parent
"""Root directory of the project."""

ENV_PATH: Path = BASE_DIR / ".env"
"""Path to the .env file containing sensitive credentials."""

LOG_DIR: Path = BASE_DIR / "logs"
"""Directory for rotating log files."""

LOG_DIR.mkdir(parents=True, exist_ok=True)

# Load environment variables from .env file
load_dotenv(dotenv_path=ENV_PATH, override=False)


def _get_env_variable(name: str) -> str:
    """
    Retrieve and validate an environment variable.

    Args:
        name: Name of the environment variable

    Returns:
        Trimmed value of the environment variable

    Raises:
        EnvironmentError: If the variable is not set or is empty
    """
    value = os.getenv(name, "").strip()
    if not value:
        raise EnvironmentError(
            f"Missing required environment variable: {name}. "
            f"Set it in .env or pass as environment variable."
        )
    return value


# ============================================================================
# BINANCE API CREDENTIALS
# ============================================================================

BINANCE_API_KEY: str = _get_env_variable("BINANCE_API_KEY")
"""API key for Binance Futures. Never log or expose."""

BINANCE_API_SECRET: str = _get_env_variable("BINANCE_API_SECRET")
"""API secret for Binance Futures. Never log or expose."""

# ============================================================================
# DATABASE CONFIGURATION
# ============================================================================

DATABASE_URL: str = _get_env_variable("DATABASE_URL")
"""PostgreSQL connection string. Format: postgresql://user:password@host:port/dbname"""

# ============================================================================
# TRADING PAIR & TIMEFRAMES
# ============================================================================

SYMBOL: str = "SOLUSDT"
"""Trading pair: Solana USDT futures on Binance."""

TIMEFRAMES: list[str] = ["1m", "5m", "15m", "1h", "4h", "1d"]
"""Kline intervals to collect for multi-timeframe analysis."""

# ============================================================================
# HISTORICAL DATA COLLECTION
# ============================================================================

MAX_HISTORICAL_LIMIT: int = 1000
"""Maximum candles per REST API request. Binance Futures limit is 1500."""

HISTORICAL_LOOKBACK_DAYS: int = 365
"""Number of days to fetch historical data (default: 1 year)."""

# ============================================================================
# RETRY & CONNECTION CONFIGURATION
# ============================================================================

RETRY_BACKOFF_SECONDS: float = 2.0
"""Initial backoff delay for exponential retry (seconds)."""

MAX_RETRY_ATTEMPTS: int = 5
"""Maximum retry attempts before giving up."""

WEBSOCKET_RECONNECT_DELAY: float = 5.0
"""Delay before reconnecting WebSocket after disconnect (seconds)."""

WEBSOCKET_PING_INTERVAL: int = 20
"""WebSocket ping interval to detect stale connections (seconds)."""

WEBSOCKET_HEARTBEAT_INTERVAL: int = 30
"""Heartbeat check interval to monitor message freshness (seconds)."""

# ============================================================================
# DATA VALIDATION CONSTRAINTS
# ============================================================================

MIN_VOLUME_THRESHOLD: float = 0.0
"""Minimum acceptable volume. Reject candles with zero volume."""

MIN_PRICE_THRESHOLD: float = 0.0
"""Minimum acceptable price. Reject negative or zero prices."""

TIMESTAMP_TOLERANCE_MS: int = 100
"""Tolerance for timestamp alignment validation (milliseconds)."""

# ============================================================================
# FEATURE CALCULATION PARAMETERS
# ============================================================================

ATR_PERIOD: int = 14
"""Period for Average True Range calculation."""

RVOL_WINDOW: int = 20
"""Rolling window for Relative Volume calculation (candles)."""

# ============================================================================
# VALIDATION GATE: Ensure all secrets are loaded
# ============================================================================

assert BINANCE_API_KEY, "BINANCE_API_KEY is empty"
assert BINANCE_API_SECRET, "BINANCE_API_SECRET is empty"
assert DATABASE_URL, "DATABASE_URL is empty"

__all__ = [
    "BASE_DIR",
    "ENV_PATH",
    "LOG_DIR",
    "BINANCE_API_KEY",
    "BINANCE_API_SECRET",
    "DATABASE_URL",
    "SYMBOL",
    "TIMEFRAMES",
    "MAX_HISTORICAL_LIMIT",
    "HISTORICAL_LOOKBACK_DAYS",
    "RETRY_BACKOFF_SECONDS",
    "MAX_RETRY_ATTEMPTS",
    "WEBSOCKET_RECONNECT_DELAY",
    "WEBSOCKET_PING_INTERVAL",
    "WEBSOCKET_HEARTBEAT_INTERVAL",
    "MIN_VOLUME_THRESHOLD",
    "MIN_PRICE_THRESHOLD",
    "TIMESTAMP_TOLERANCE_MS",
    "ATR_PERIOD",
    "RVOL_WINDOW",
]

