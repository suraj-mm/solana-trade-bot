# PHASE 2: MARKET INTELLIGENCE LAYER
## SOLUSDT Binance Futures Trading Infrastructure

---

## Overview

**Phase 2** extends the Phase 1 market data collection infrastructure with a complete market intelligence layer that converts raw OHLCV, trade ticks, and orderbook data into actionable insights.

Five concurrent intelligence engines provide:
- **Open Interest analysis** - Trend strength, reversals, momentum
- **Funding rate tracking** - Squeeze detection, extreme zone identification
- **Trade tick streaming** - Individual trade capturing, order flow analysis
- **Cumulative Volume Delta** - Buy/sell imbalance, divergence detection
- **Orderbook intelligence** - Wall detection, liquidity pulls, spoof detection

**Architecture**: Production-grade, async-first, fault-tolerant, PostgreSQL-backed

---

## System Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                  PHASE 1 (Existing)                             │
│         Market Data Collection & Persistence                    │
├─────────────────────────────────────────────────────────────────┤
│  Historical Collector  │  WebSocket Streamer  │  OHLCV Storage  │
│  (REST API 1m-1d)      │  (Live candles)      │  (PostgreSQL)   │
└─────────────────────────────────────────────────────────────────┘
                              ↓
┌─────────────────────────────────────────────────────────────────┐
│           PHASE 2 (Market Intelligence Layer)                   │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│  ┌────────────────────────────────────────────────────────┐   │
│  │              Intelligence Orchestrator                 │   │
│  │  (Async coordination of 5 concurrent engines)          │   │
│  └────────────────────────────────────────────────────────┘   │
│                           ↓                                     │
│  ┌──────────────────────────────────────────────────────────┐  │
│  │  Engine 1: Open Interest  │  OI ↑/↓, Delta, Velocity  │  │
│  │  Engine 2: Funding Rate   │  Funding %, Percentile    │  │
│  │  Engine 3: Trade Ticks    │  Individual trades stream │  │
│  │  Engine 4: CVD            │  Buy/sell volume delta    │  │
│  │  Engine 5: Orderbook      │  Wall detection, spoofs   │  │
│  └──────────────────────────────────────────────────────────┘  │
│                           ↓                                     │
│  ┌──────────────────────────────────────────────────────────┐  │
│  │          PostgreSQL Intelligence Tables                 │  │
│  │                                                          │  │
│  │  sol_open_interest      sol_funding                     │  │
│  │  sol_trade_ticks        sol_cvd                         │  │
│  │  sol_orderbook          sol_orderbook_snapshots         │  │
│  │  sol_intelligence_hourly (aggregation)                  │  │
│  └──────────────────────────────────────────────────────────┘  │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
                              ↓
┌─────────────────────────────────────────────────────────────────┐
│           PHASE 3 (Future: Trading Strategy & Execution)        │
│  (Uses Phase 1 + Phase 2 data for signal generation)           │
└─────────────────────────────────────────────────────────────────┘
```

---

## Module Overview

### 1. Open Interest Engine (`intelligence/open_interest.py`)

**Purpose**: Analyze open interest trends to identify trend strength and reversals.

**Metrics Calculated**:
- Current open interest
- OI delta (change per update)
- OI velocity (rate of change, per minute)
- OI acceleration (rate of change of velocity)
- Rolling averages (5m, 15m, 1h)
- Divergence flag and type

**Key Signals**:
| Pattern | Interpretation |
|---------|-----------------|
| Price ↑ + OI ↑ | Trend confirmation (continuation likely) |
| Price ↑ + OI ↓ | Weak/weakening trend (vulnerable) |
| Price ↓ + OI ↑ | Short pressure / capitulation (reversal?) |
| Price flat + OI spike | Compression / expansion setup |

**Data Source**: Binance Futures API (polled every 60s)

**Persistence**: `sol_open_interest` table, PostgreSQL UPSERT deduplication

**Error Handling**: Exponential backoff retry (2s → 5s max)

---

### 2. Funding Engine (`intelligence/funding.py`)

**Purpose**: Track funding rates and identify squeeze zones.

**Metrics Calculated**:
- Current 8-hour funding rate
- Funding delta (change)
- Funding momentum (rate of change)
- Historical percentile (0-100)
- Extreme zone (positive/negative)
- Rolling averages (8h, 24h)
- Squeeze indicator (extreme funding + high OI)

**Key Signals**:
| Funding Rate | Interpretation |
|--------------|-----------------|
| Positive extreme (>75th %ile) | Overbought longs, potential squeeze |
| Negative extreme (<25th %ile) | Oversold shorts, potential bounce |
| Extreme + High OI | Leverage concentration, reversal probable |

**Data Source**: Binance Futures API (polled every 5m)

**Persistence**: `sol_funding` table, PostgreSQL UPSERT deduplication

**Advanced**: Squeeze detector combines funding rate + OI confirmation

---

### 3. Trade Ticks Engine (`intelligence/trade_ticks.py`)

**Purpose**: Capture individual trades for order flow analysis and CVD calculation.

**Data Captured**:
- Trade timestamp (milliseconds)
- Trade ID (unique, prevents duplicates)
- Price and quantity
- Buyer/seller aggressor flags
- Quote value (price × quantity)

**Features**:
- WebSocket stream (`@aggTrade`) with 500ms updates
- Automatic reconnection with exponential backoff
- Heartbeat monitoring (30s timeout)
- Batch inserts (default 100 trades) for efficiency
- Trade ID deduplication prevents duplicates

**Data Source**: Binance Futures WebSocket (`@aggTrade`)

**Persistence**: `sol_trade_ticks` table (batch insert every 100 trades)

**Use Cases**: CVD calculation, order flow analysis, market microstructure

---

### 4. CVD Engine (`intelligence/cvd.py`)

**Purpose**: Calculate cumulative volume delta to detect order flow divergence.

**Metrics Calculated** (per timeframe):
- Buy volume (sum of buyer-aggressed trades)
- Sell volume (sum of seller-aggressed trades)
- Delta volume (buy - sell)
- Cumulative delta (running total from day start)
- Divergence flag and type

**Key Signals** (CVD vs. Price):
| Pattern | Interpretation |
|---------|-----------------|
| Price HH, CVD LH | Bearish divergence (potential drop) |
| Price LL, CVD HL | Bullish divergence (potential bounce) |
| CVD positive spike | Buy volume accumulation |
| CVD negative spike | Sell volume accumulation |

**Multi-Timeframe**: 1m, 5m, 15m, 1h, 4h, 1d (calculated from individual trade ticks)

**Persistence**: `sol_cvd` table

**Triggered By**: Trade completion, Phase 1 candle close

---

### 5. Orderbook Engine (`intelligence/orderbook.py`)

**Purpose**: Analyze orderbook structure for wall detection, spoofing, and liquidity.

**Metrics Calculated** (500ms snapshots):
- Bid/ask pressure (percentage distribution)
- Imbalance ratio (bid / total)
- Wall detection (orders above 75th percentile)
- Wall persistence (seconds wall present)
- Liquidity pull count (sudden order removals)
- Spoof detection and confidence score

**Key Patterns**:
| Pattern | Interpretation |
|---------|-----------------|
| Large bid wall | Support level, potential bounce |
| Large ask wall | Resistance level, potential dip |
| Bid pressure 70%+ | Buyers dominating orderbook |
| Sudden liquidity pull | Manipulation / scale trading |
| Spoof flag | Order appears/disappears, likely fake |

**Data Source**: Binance Futures WebSocket (`@depth20@500ms`)

**Persistence**: 
- `sol_orderbook` - Calculated metrics
- `sol_orderbook_snapshots` - Raw 20-level data (JSON)

**Advanced**: Spoof detection uses multi-factor scoring (wall size, imbalance, removals)

---

## Database Schema

### Tables

**Phase 2 Intelligence Tables** (in `database/schema_phase2.sql`):

```sql
-- Open Interest
sol_open_interest (timestamp, open_interest, oi_delta, velocity, acceleration, 
                   rolling_oi_5m, rolling_oi_15m, rolling_oi_1h, 
                   divergence_flag, divergence_type)

-- Funding Rates
sol_funding (timestamp, funding_rate, funding_delta, funding_momentum, 
             funding_percentile, extreme_zone, rolling_8h, rolling_24h, 
             squeeze_indicator)

-- Individual Trades
sol_trade_ticks (timestamp, trade_id, price, quantity, quote_value, 
                 is_buyer_aggressor, is_seller_aggressor)

-- Cumulative Volume Delta
sol_cvd (timestamp, timeframe, buy_volume, sell_volume, delta_volume, 
         cumulative_delta, delta_divergence, divergence_type)

-- Orderbook Metrics
sol_orderbook (timestamp, bid_pressure, ask_pressure, imbalance_ratio, 
               bid_wall_count, ask_wall_count, wall_persistence, 
               liquidity_pull_count, liquidity_pull_volume, 
               spoof_flag, spoof_confidence)

-- Orderbook Snapshots (Raw Data)
sol_orderbook_snapshots (timestamp, bid_levels [JSON], ask_levels [JSON], 
                         snapshot_size)

-- Hourly Intelligence Aggregation
sol_intelligence_hourly (hour_timestamp, avg_oi, max_oi, min_oi, 
                         oi_divergence_count, avg_funding_rate, max_funding_rate, 
                         extreme_funding_count, total_trades, total_trade_volume, 
                         avg_cvd, avg_imbalance_ratio, spoof_events_count)
```

### Indexes

All tables have indexes on:
- `timestamp` (DESC) - Primary query column
- `divergence_flag` / `extreme_zone` / `spoof_flag` - Filter queries
- Composite indexes on (timeframe, timestamp) for CVD

---

## Installation & Setup

### 1. Create Phase 2 Database Schema

```bash
# Connect to PostgreSQL
psql -h localhost -U solana_user -d solana_futures

# Execute Phase 2 schema
\i database/schema_phase2.sql
```

Or using Python:

```python
from database.models import Base
from sqlalchemy import create_engine

engine = create_engine(DATABASE_URL)
Base.metadata.create_all(engine)
```

### 2. Add SQLAlchemy Models

Models are already integrated in `database/models.py`:
- `SolOpenInterest`
- `SolFunding`
- `SolTradeTick`
- `SolCVD`
- `SolOrderbook`
- `SolOrderbookSnapshot`
- `SolIntelligenceHourly`

### 3. Update `requirements.txt`

Phase 2 requires additional packages (already listed):
```
websockets>=11.0
numpy>=1.26.0
pandas>=2.1.0
python-binance>=1.0.17  # For API calls
psycopg2-binary>=2.9.9  # PostgreSQL adapter
```

### 4. Verify Configuration

Ensure `config.py` or `.env` contains:
```env
BINANCE_API_KEY=<your_key>
BINANCE_API_SECRET=<your_secret>
DATABASE_URL=postgresql+psycopg://user:pass@localhost:5432/solana_futures
```

---

## Running Phase 2

### Standalone (Development)

```python
from intelligence.orchestrator import start_phase2_sync

# Run Phase 2 intelligence layer
start_phase2_sync(binance_client=None)  # None = API stub mode
```

### Integrated with Phase 1 (Production)

In `project/app.py`:

```python
import asyncio
from intelligence.orchestrator import Phase2Orchestrator

async def main():
    # Phase 1 (existing)
    historical = HistoricalCollector(session_factory)
    streamer = FuturesKlineStreamer(session_factory)
    
    # Phase 2
    phase2 = Phase2Orchestrator(binance_client=client)
    await phase2.initialize_database()
    await phase2.initialize_engines()
    
    # Run concurrently
    await asyncio.gather(
        historical.bootstrap(),
        streamer.start(),
        phase2.start_engines(),
        return_exceptions=True
    )
```

### Docker Deployment

```dockerfile
FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .

# Run Phase 1 + Phase 2 together
CMD ["python", "project/app.py"]
```

---

## API Reference

### OpenInterestEngine

```python
# Initialize
oi_engine = OpenInterestEngine(session_factory)

# Calculate metrics
oi_data = await oi_engine.calculate_oi_metrics(
    current_oi=50_000_000,
    timestamp=int(time.time() * 1000),
    price=100.5
)

# Persist
await oi_engine.persist_oi_data(oi_data)

# Start polling
await oi_engine.start(binance_client, fetch_interval_seconds=60)
```

### FundingEngine

```python
# Initialize
funding_engine = FundingEngine(session_factory)

# Fetch funding rate
funding_rate, timestamp = await funding_engine.fetch_funding_rate(client)

# Calculate metrics
funding_data = await funding_engine.calculate_funding_metrics(
    current_funding=0.0005,
    timestamp=timestamp
)

# Start polling
await funding_engine.start(binance_client, fetch_interval_seconds=300)
```

### TradeTicksEngine

```python
# Initialize
trade_engine = TradeTicksEngine(session_factory, batch_size=100)

# Connect and stream
await trade_engine.connect_and_stream()

# Stop gracefully
await trade_engine.stop()
```

### CVDEngine

```python
# Initialize
cvd_engine = CVDEngine(session_factory)

# Calculate CVD for specific candle
cvd_data = await cvd_engine.calculate_cvd(
    candle_timestamp=1000,
    timeframe="1m"
)

# Persist
await cvd_engine.persist_cvd_data(cvd_data)

# Process all timeframes for a candle
await cvd_engine.process_completed_candles(candle_timestamp)
```

### OrderbookEngine

```python
# Initialize
ob_engine = OrderbookEngine(session_factory)

# Connect and stream
await ob_engine.connect_and_stream()

# Stop gracefully
await ob_engine.stop()
```

---

## Monitoring & Logging

### Log Files

All Phase 2 logs go to `logs/solana_trade_bot.log`:

```
[2024-01-15 14:32:15] INFO     OpenInterestEngine - OI: 52500000 | Delta: 100000 | Divergence: True
[2024-01-15 14:32:15] INFO     FundingEngine - Funding: 0.000525 (POSITIVE_EXTREME) | Percentile: 85.2% | SQUEEZE
[2024-01-15 14:32:15] INFO     TradeTicksEngine - Persisted 100 trades (batch size: 100)
[2024-01-15 14:32:15] INFO     CVDEngine - CVD 1m: Delta=125500.00 | Cumulative=2500000.00 | Divergence=False
[2024-01-15 14:32:15] INFO     OrderbookEngine - Bid Pressure: 52.5% | Ask Pressure: 47.5% | Spoof: False
```

### Performance Metrics

Monitor via PostgreSQL:

```sql
-- Count recent records by engine
SELECT 'OI' as engine, COUNT(*) FROM sol_open_interest WHERE timestamp > NOW() - INTERVAL '1 hour'
UNION
SELECT 'Funding', COUNT(*) FROM sol_funding WHERE timestamp > NOW() - INTERVAL '1 hour'
UNION
SELECT 'Trades', COUNT(*) FROM sol_trade_ticks WHERE timestamp > NOW() - INTERVAL '1 hour'
UNION
SELECT 'CVD', COUNT(*) FROM sol_cvd WHERE timestamp > NOW() - INTERVAL '1 hour'
UNION
SELECT 'Orderbook', COUNT(*) FROM sol_orderbook WHERE timestamp > NOW() - INTERVAL '1 hour';

-- Identify divergence events
SELECT COUNT(*) as divergence_events FROM sol_open_interest 
WHERE divergence_flag = TRUE AND timestamp > NOW() - INTERVAL '1 day';
```

---

## Performance Considerations

### Data Volume

**Estimated daily records** (million SOL volume):

| Engine | Records/Day | Storage/Day |
|--------|-----------|-----------|
| Open Interest | 1,440 (1/min) | ~2 MB |
| Funding Rate | 288 (1/5min) | ~1 MB |
| Trade Ticks | 5,000,000+ | ~500 MB |
| CVD (all TF) | 14,400 | ~2 MB |
| Orderbook | 172,800 (1/500ms) | ~100 MB |
| **Total** | **~5M records** | **~600 MB** |

### Optimization

**Indexes**: All tables have strategic indexes on timestamp and filter columns

**Batch Inserts**: Trade ticks batched (100 trades) for efficiency

**Archive**: Historical data (>30 days) can be moved to archive tables/partitions

**Partitioning** (Future TimescaleDB):
```sql
SELECT create_hypertable('sol_trade_ticks', 'timestamp');
SELECT create_hypertable('sol_orderbook_snapshots', 'timestamp');
```

---

## Troubleshooting

### Engine Won't Start

**Check logs**:
```bash
tail -f logs/solana_trade_bot.log | grep ERROR
```

**Common causes**:
1. Database not initialized: Run `schema_phase2.sql`
2. Missing Binance credentials: Check `.env`
3. Network timeout: Check Binance API status
4. Port already in use: Check for other instances

### Trade Ticks Not Being Captured

**Verify websocket connection**:
```bash
# Check if websocket is connecting
grep -i "trade stream" logs/solana_trade_bot.log
```

**Restart engine**:
```python
await trade_engine.stop()
await trade_engine.connect_and_stream()
```

### Data Gaps in CVD

CVD depends on trade ticks. If trades missing:
1. Check TradeTicksEngine logs
2. Verify websocket heartbeat (30s)
3. Check database insert batch size

### Spoof Detection False Positives

Spoof confidence uses multi-factor scoring. Adjust thresholds in `orderbook.py`:
- `LARGE_ORDER_THRESHOLD_PERCENTILE` (default 75)
- `SPOOF_CONFIDENCE_THRESHOLD` (default 70)

---

## Production Deployment

### System Requirements

- **CPU**: 4+ cores (async I/O efficient)
- **Memory**: 4+ GB (PostgreSQL + Python process)
- **Disk**: 1 TB (for 1+ years of data)
- **Network**: Stable, low-latency connection to Binance

### Configuration

**Performance tuning** (`config.py`):
```python
# Polling intervals (adjust based on needs)
OI_FETCH_INTERVAL = 60  # seconds
FUNDING_FETCH_INTERVAL = 300  # seconds
ORDERBOOK_SNAPSHOT_INTERVAL = 500  # milliseconds

# Batch sizes (larger = fewer DB roundtrips)
TRADE_BATCH_SIZE = 100
CVD_CALCULATION_INTERVAL = 60_000  # 1 minute

# Retry settings
MAX_RETRY_ATTEMPTS = 5
RETRY_BACKOFF_SECONDS = 2.0
```

### Monitoring Setup

**Systemd Service** (`/etc/systemd/system/solana-phase2.service`):
```ini
[Unit]
Description=SOLANA Futures Phase 2 Intelligence
After=postgresql.service

[Service]
Type=simple
User=solana
WorkingDirectory=/opt/solana-bot
ExecStart=/opt/solana-bot/.venv/bin/python -m intelligence.orchestrator
Restart=on-failure
RestartSec=10

[Install]
WantedBy=multi-user.target
```

**Start service**:
```bash
sudo systemctl start solana-phase2
sudo systemctl enable solana-phase2
```

---

## Integration with Phase 3 (Future)

Phase 2 data feeds into Phase 3 trading strategy engine:

```python
# Phase 3 would query Phase 2 data for signals
from intelligence import *

# Get latest OI divergence
latest_oi = session.query(SolOpenInterest).order_by(
    SolOpenInterest.timestamp.desc()
).first()

if latest_oi.divergence_flag and latest_oi.divergence_type == "BEARISH":
    # Signal: Bearish divergence detected
    # Consider short entry setup
    pass
```

---

## Testing

### Run Unit Tests

```bash
# Test validators
pytest tests/test_intelligence_validators.py -v

# Test specific validator
pytest tests/test_intelligence_validators.py::TestOpenInterestValidation -v
```

### Test Individual Engines (Development)

```python
# Test OI Engine
oi_engine = OpenInterestEngine(session_factory)
oi_data = await oi_engine.calculate_oi_metrics(
    current_oi=50_000_000,
    timestamp=int(time.time() * 1000),
    price=100.5
)
assert oi_data.divergence_flag is not None

# Test CVD Engine
cvd_engine = CVDEngine(session_factory)
cvd_data = await cvd_engine.calculate_cvd(1000, "1m")
assert cvd_data.delta_volume >= 0
```

---

## Version & Roadmap

**Current Version**: Phase 2.0 (Market Intelligence)

**Next Phases**:
- **Phase 3**: Trading strategy & signal generation
- **Phase 4**: Risk management & position sizing
- **Phase 5**: Portfolio optimization & backtesting

---

## Support & Questions

For issues:
1. Check logs: `logs/solana_trade_bot.log`
2. Review configuration: `config.py`, `.env`
3. Verify PostgreSQL: `psql -h localhost -U solana_user -d solana_futures`
4. Check Binance status: https://status.binance.com

---

**Created**: January 2024  
**Database Version**: PostgreSQL 12+  
**Python Version**: 3.12+  
**Architecture**: Async-first, production-grade, 24/7 operation
