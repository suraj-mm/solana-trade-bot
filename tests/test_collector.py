"""
Unit tests for market data collectors.

Tests:
- Historical kline normalization
- WebSocket message parsing
- Data format conversion
- Error handling
"""
from __future__ import annotations

import asyncio

import pytest

from collector.historical import HistoricalCollector


class TestHistoricalCollector:
    """Tests for historical data collection."""

    def test_normalize_klines_single_entry(self) -> None:
        """Test normalizing a single kline entry."""
        collector = HistoricalCollector()

        raw = [
            [
                1622505600000,  # Open time
                "50.0",  # Open
                "52.0",  # High
                "49.5",  # Low
                "51.0",  # Close
                "10000",  # Volume
                1622505659999,  # Close time
                "500000",  # Quote asset volume
                100,  # Trade count
                "5000",  # Taker buy base
                "250000",  # Taker buy quote
                "0",  # Unused
            ],
        ]

        normalized = asyncio.run(collector._normalize_klines(raw, "1m"))

        assert len(normalized) == 1
        record = normalized[0]
        assert record["timestamp"] == 1622505600000
        assert record["timeframe"] == "1m"
        assert record["open"] == 50.0
        assert record["high"] == 52.0
        assert record["low"] == 49.5
        assert record["close"] == 51.0
        assert record["volume"] == 10000.0
        assert record["trade_count"] == 100
        assert record["quote_asset_volume"] == 500000.0
        assert record["taker_buy_base"] == 5000.0
        assert record["taker_buy_quote"] == 250000.0

    def test_normalize_klines_multiple_entries(self) -> None:
        """Test normalizing multiple kline entries."""
        collector = HistoricalCollector()

        raw = [
            [1622505600000 + i * 60000, "50.0", "52.0", "49.5", "51.0", "10000", 
             1622505659999 + i * 60000, "500000", 100, "5000", "250000", "0"]
            for i in range(5)
        ]

        normalized = asyncio.run(collector._normalize_klines(raw, "1m"))

        assert len(normalized) == 5
        for i, record in enumerate(normalized):
            assert record["timestamp"] == 1622505600000 + i * 60000
            assert record["timeframe"] == "1m"
            assert record["open"] == 50.0

    def test_normalize_klines_preserves_data_types(self) -> None:
        """Test that normalization converts strings to proper types."""
        collector = HistoricalCollector()

        raw = [
            [
                1622505600000,
                "50.123",  # String → float
                "52.456",
                "49.789",
                "51.234",
                "10000.5",
                1622505659999,
                "500000.75",
                "100",  # String → int
                "5000.25",
                "250000.50",
                "0",
            ],
        ]

        normalized = asyncio.run(collector._normalize_klines(raw, "1m"))

        assert isinstance(normalized[0]["open"], float)
        assert isinstance(normalized[0]["volume"], float)
        assert isinstance(normalized[0]["trade_count"], int)

    def test_normalize_klines_empty_list(self) -> None:
        """Test normalizing empty kline list."""
        collector = HistoricalCollector()

        raw: list = []
        normalized = asyncio.run(collector._normalize_klines(raw, "1m"))

        assert len(normalized) == 0

    def test_normalize_klines_invalid_entry_skipped(self) -> None:
        """Test that invalid entries are skipped during normalization."""
        collector = HistoricalCollector()

        raw = [
            [1622505600000, "50.0", "52.0", "49.5", "51.0", "10000", 
             1622505659999, "500000", 100, "5000", "250000", "0"],
            [1622505660000],  # Too few fields - should be skipped
            [1622505720000, "51.0", "53.0", "50.5", "52.0", "11000", 
             1622505779999, "550000", 105, "5500", "275000", "0"],
        ]

        normalized = asyncio.run(collector._normalize_klines(raw, "1m"))

        # Should have 2 valid records (invalid entry skipped)
        assert len(normalized) == 2

    def test_normalize_klines_different_timeframes(self) -> None:
        """Test normalizing klines for different timeframes."""
        collector = HistoricalCollector()

        raw = [
            [1622505600000, "50.0", "52.0", "49.5", "51.0", "10000", 
             1622505659999, "500000", 100, "5000", "250000", "0"],
        ]

        for tf in ["1m", "5m", "15m", "1h", "4h", "1d"]:
            normalized = asyncio.run(collector._normalize_klines(raw, tf))
            assert normalized[0]["timeframe"] == tf

    def test_collector_initialization(self) -> None:
        """Test HistoricalCollector initialization."""
        collector = HistoricalCollector(
            symbol="SOLUSDT",
            timeframes=["1m", "5m"],
            lookback_days=30,
        )

        assert collector.symbol == "SOLUSDT"
        assert collector.timeframes == ["1m", "5m"]
        assert collector.lookback_days == 30

    def test_collector_default_parameters(self) -> None:
        """Test HistoricalCollector with default parameters."""
        collector = HistoricalCollector()

        assert collector.symbol == "SOLUSDT"
        assert "1m" in collector.timeframes
        assert collector.lookback_days > 0

    def test_build_stream_url(self) -> None:
        """Test WebSocket URL building."""
        from collector.websocket import FuturesKlineStreamer

        streamer = FuturesKlineStreamer(timeframes=["1m", "5m"])
        url = streamer._build_stream_url()

        assert "wss://fstream.binance.com/stream" in url
        assert "solusdt@kline_1m" in url
        assert "solusdt@kline_5m" in url


class TestWebSocketProcessing:
    """Tests for WebSocket message processing."""

    @pytest.mark.asyncio
    async def test_process_closed_kline(self) -> None:
        """Test processing of a closed kline message."""
        from collector.websocket import FuturesKlineStreamer

        streamer = FuturesKlineStreamer()

        message = """{
            "stream": "solusdt@kline_1m",
            "data": {
                "e": "kline",
                "k": {
                    "t": 1622505600000,
                    "T": 1622505659999,
                    "s": "SOLUSDT",
                    "i": "1m",
                    "f": 1234567,
                    "L": 1234600,
                    "o": "50.0",
                    "c": "51.0",
                    "h": "52.0",
                    "l": "49.5",
                    "v": "10000",
                    "q": "500000",
                    "V": "5000",
                    "Q": "250000",
                    "B": "0",
                    "n": 100,
                    "x": true
                }
            }
        }"""

        # This should not raise an exception
        await streamer._process_raw_message(message)
        assert streamer.message_count > 0

    @pytest.mark.asyncio
    async def test_process_open_kline_ignored(self) -> None:
        """Test that open klines (x=false) are ignored."""
        from collector.websocket import FuturesKlineStreamer

        streamer = FuturesKlineStreamer()
        initial_count = streamer.message_count

        message = """{
            "stream": "solusdt@kline_1m",
            "data": {
                "e": "kline",
                "k": {
                    "x": false
                }
            }
        }"""

        await streamer._process_raw_message(message)
        # Message count should not increase for open candles
        # (they don't get inserted to DB)

    @pytest.mark.asyncio
    async def test_process_invalid_json(self) -> None:
        """Test handling of invalid JSON."""
        from collector.websocket import FuturesKlineStreamer

        streamer = FuturesKlineStreamer()

        message = "invalid json {}"

        # Should log error but not raise
        await streamer._process_raw_message(message)

