"""
Collector package for historical and live WebSocket data collection.
"""
from __future__ import annotations

from project.collector.historical_collector import HistoricalCollector
from project.collector.live_collector import FuturesKlineStreamer

__all__ = ["HistoricalCollector", "FuturesKlineStreamer"]
