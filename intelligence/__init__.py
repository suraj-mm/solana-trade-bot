"""
Phase 2 Market Intelligence Layer for SOLUSDT Binance Futures.

Converts raw market data into actionable intelligence through:
1. Open Interest analysis (trend strength, reversals)
2. Funding rate tracking (squeeze detection)
3. Trade tick streaming (order flow analysis)
4. Cumulative Volume Delta (CVD divergence)
5. Orderbook intelligence (liquidity, spoofing)

Each module operates asynchronously with:
- Real-time websocket/API data ingestion
- PostgreSQL persistence with deduplication
- Automatic retry and error recovery
- Comprehensive logging and validation
- Multi-timeframe analysis
"""

from intelligence.open_interest import OpenInterestEngine, OpenInterestData
from intelligence.funding import FundingEngine, FundingData
from intelligence.trade_ticks import TradeTicksEngine, TradeTick
from intelligence.cvd import CVDEngine, CVDData
from intelligence.orderbook import OrderbookEngine, OrderbookSnapshot, OrderbookMetrics

__all__ = [
    "OpenInterestEngine",
    "OpenInterestData",
    "FundingEngine",
    "FundingData",
    "TradeTicksEngine",
    "TradeTick",
    "CVDEngine",
    "CVDData",
    "OrderbookEngine",
    "OrderbookSnapshot",
    "OrderbookMetrics",
]
