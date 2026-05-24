"""
SQLAlchemy ORM models for SOLUSDT market data and computed features.

Two primary tables:
- sol_ohlcv: Normalized candlestick data from Binance Futures
- sol_features: Computed technical indicators (VWAP, ATR, RVOL)

Composite primary keys ensure no duplicate candles per timeframe.
"""
from __future__ import annotations

from sqlalchemy import BigInteger, Column, Float, Integer, String
from sqlalchemy.orm import declarative_base

Base = declarative_base()


class SolOhlcv(Base):
    """
    SOLUSDT OHLCV (candlestick) data from Binance Futures.

    Composite primary key (timestamp, timeframe) prevents duplicate storage.
    Timestamps stored as milliseconds since epoch (Unix timestamp * 1000).

    Attributes:
        timestamp: Candle open time in milliseconds (part of primary key)
        timeframe: Kline interval: 1m, 5m, 15m, 1h, 4h, 1d (part of primary key)
        open: Opening price in USDT
        high: Highest price during candle
        low: Lowest price during candle
        close: Closing price in USDT
        volume: Base asset volume (SOL)
        trade_count: Number of trades in the candle
        quote_asset_volume: Quote asset volume (USDT)
        taker_buy_base: Taker buy base asset volume (SOL)
        taker_buy_quote: Taker buy quote asset volume (USDT)
    """

    __tablename__ = "sol_ohlcv"

    timestamp = Column(BigInteger, primary_key=True, nullable=False, index=True)
    """Candle open time (milliseconds since epoch)"""

    timeframe = Column(String(10), primary_key=True, nullable=False, index=True)
    """Kline interval (1m, 5m, 15m, 1h, 4h, 1d, etc.)"""

    open = Column(Float, nullable=False)
    """Opening price in USDT"""

    high = Column(Float, nullable=False)
    """Highest price during candle in USDT"""

    low = Column(Float, nullable=False)
    """Lowest price during candle in USDT"""

    close = Column(Float, nullable=False)
    """Closing price in USDT"""

    volume = Column(Float, nullable=False)
    """Base asset volume (SOL)"""

    trade_count = Column(Integer, nullable=False)
    """Number of trades executed during candle"""

    quote_asset_volume = Column(Float, nullable=False)
    """Quote asset volume (USDT)"""

    taker_buy_base = Column(Float, nullable=False)
    """Taker buy base asset volume (SOL)"""

    taker_buy_quote = Column(Float, nullable=False)
    """Taker buy quote asset volume (USDT)"""

    def __repr__(self) -> str:
        return (
            f"<SolOhlcv(timestamp={self.timestamp}, timeframe={self.timeframe}, "
            f"close={self.close}, volume={self.volume})>"
        )


class SolFeatures(Base):
    """
    Computed technical features for SOLUSDT market analysis.

    Features are calculated from OHLCV data and stored separately for
    efficient retrieval during strategy development and backtesting.

    Composite primary key (timestamp, timeframe) aligns with sol_ohlcv.

    Attributes:
        timestamp: Candle timestamp in milliseconds (part of primary key)
        timeframe: Kline interval (part of primary key)
        vwap: Volume Weighted Average Price - running average of typical price weighted by volume
        atr_14: Average True Range (14-period) - volatility measure
        rvol: Relative Volume - current volume relative to 20-candle average
    """

    __tablename__ = "sol_features"

    timestamp = Column(BigInteger, primary_key=True, nullable=False, index=True)
    """Candle open time (milliseconds since epoch)"""

    timeframe = Column(String(10), primary_key=True, nullable=False, index=True)
    """Kline interval (1m, 5m, 15m, 1h, 4h, 1d, etc.)"""

    vwap = Column(Float, nullable=False)
    """Volume Weighted Average Price"""

    atr_14 = Column(Float, nullable=False)
    """Average True Range (14-period volatility)"""

    rvol = Column(Float, nullable=False)
    """Relative Volume (current volume / 20-candle average)"""

    def __repr__(self) -> str:
        return (
            f"<SolFeatures(timestamp={self.timestamp}, timeframe={self.timeframe}, "
            f"vwap={self.vwap}, atr_14={self.atr_14}, rvol={self.rvol})>"
        )

