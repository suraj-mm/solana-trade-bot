# SOLUSDT Market Data Infrastructure

**Production-grade market data infrastructure for Binance Futures `SOLUSDT` perpetuals trading.**

Phase 1 focus: Market data collection, persistence, and feature calculation. No trading logic, strategy, or execution.

## Architecture Overview

```
┌─────────────────────────────────────────────────────────────────┐
│                   SOLUSDT Market Data Pipeline                  │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│  ┌──────────────────────────────────────────────────────────┐  │
│  │  Binance Futures API                                     │  │
│  │  - Historical REST: 1m, 5m, 15m, 1h, 4h, 1d klines     │  │
│  │  - WebSocket: Live kline streaming                       │  │
│  └──────────────────────┬───────────────────────────────────┘  │
│                         │                                       │
│         ┌───────────────┴────────────────┐                     │
│         │                                │                     │
│    ┌────▼────────┐            ┌──────────▼──────┐             │
│    │ Historical  │            │  WebSocket Live │             │
│    │ Collector   │            │    Collector    │             │
│    └────┬────────┘            └──────────┬──────┘             │
│         │                               │                     │
│         └───────────────┬───────────────┘                     │
│                         │                                     │
│                    ┌────▼──────────┐                          │
│                    │  Validators   │                          │
│                    │ - Data checks │                          │
│                    │ - Dedup logic │                          │
│                    └────┬──────────┘                          │
│                         │                                     │
│                    ┌────▼──────────────────┐                 │
│                    │  PostgreSQL Database  │                 │
│                    │ - sol_ohlcv table     │                 │
│                    │ - sol_features table  │                 │
│                    └────┬──────────────────┘                 │
│                         │                                     │
│                    ┌────▼──────────────────┐                 │
│                    │ Feature Calculator   │                 │
│                    │ - VWAP (Volume       │                 │
│                    │   Weighted Price)    │                 │
│                    │ - ATR(14) (Volatility)                │
│                    │ - RVOL (Rel. Volume) │                 │
│                    └─────────────────────┘                 │
│                                                             │
└─────────────────────────────────────────────────────────────────┘
```

## Key Features

✓ **Fault-tolerant data collection** - Automatic reconnection, retry logic, heartbeat monitoring
✓ **Multi-timeframe support** - 1m, 5m, 15m, 1h, 4h, 1d klines
✓ **Deduplication** - Composite key prevents duplicate candles
✓ **Data validation** - Detects missing candles, misaligned timestamps, corrupt data
✓ **PostgreSQL persistence** - Production database with upsert logic
✓ **Technical indicators** - VWAP, ATR(14), RVOL calculated in-pipeline
✓ **Production logging** - Rotating file handlers, console output, full audit trail
✓ **Type-safe code** - Full Python 3.12+ type hints
✓ **Comprehensive tests** - Unit tests for all modules with pytest

## System Requirements

- **Python**: 3.12+
- **PostgreSQL**: 12+
- **Memory**: 512MB+ (modest requirements for market data)
- **Network**: Stable internet for Binance API and WebSocket

## Installation

### 1. Clone or setup project

```bash
cd /path/to/SOLANA_TRADE_bot
```

### 2. Create virtual environment

```bash
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure environment

Copy and populate `.env.example` → `.env`:

```bash
cp .env.example .env
```

Edit `.env` with your credentials:

```env
BINANCE_API_KEY=your_api_key_here
BINANCE_API_SECRET=your_api_secret_here
DATABASE_URL=postgresql://user:password@localhost:5432/solusdt_trader
```

### 5. Initialize database

```bash
python -c "from database.repository import init_db; init_db()"
```

This creates the PostgreSQL schema:
- `sol_ohlcv` - OHLCV candle data
- `sol_features` - Computed technical indicators

## Usage

### Start the data pipeline

```bash
python project/app.py
```

This will:
1. Bootstrap historical data for all timeframes (background)
2. Start live WebSocket streaming (foreground)
3. Run continuously with auto-reconnection

### Expected output

```
================================================================================
SOLUSDT Market Data Infrastructure - Phase 1
Symbol: SOLUSDT | Timeframes: 1m, 5m, 15m, 1h, 4h, 1d
================================================================================
2024-05-24 14:32:01 | INFO     | __main__           | Database initialized successfully
2024-05-24 14:32:01 | INFO     | __main__           | Starting market data collectors...
2024-05-24 14:32:02 | INFO     | collector.histor   | Starting historical bootstrap...
2024-05-24 14:32:05 | INFO     | collector.histor   | Fetching historical data for 1m...
2024-05-24 14:32:08 | INFO     | database.reposit   | Inserted/updated 1440 OHLCV records.
2024-05-24 14:33:10 | INFO     | collector.websoc   | Starting live WebSocket streaming...
2024-05-24 14:33:11 | INFO     | collector.websoc   | WebSocket connected. Starting message pump...
2024-05-24 14:33:15 | INFO     | database.reposit   | Saved live kline for SOLUSDT 1m at 1716547395000
```

## Project Structure

```
.
├── config.py                      # Environment loading & validation
├── requirements.txt               # Python dependencies
├── .env                          # Secrets (gitignored)
├── .env.example                  # Example env template
├── .gitignore                    # Git excludes
├── README.md                     # This file
│
├── project/
│   ├── __init__.py
│   └── app.py                   # Main orchestrator
│
├── config/
│   └── __init__.py
│
├── collector/
│   ├── __init__.py
│   ├── historical.py            # REST API historical data
│   └── websocket.py             # WebSocket live streaming
│
├── database/
│   ├── __init__.py
│   ├── models.py                # SQLAlchemy ORM
│   ├── repository.py            # Query & persistence layer
│   └── schema.sql               # Database schema
│
├── features/
│   ├── __init__.py
│   └── indicators.py            # VWAP, ATR, RVOL calculations
│
├── utils/
│   ├── __init__.py
│   ├── logging.py               # Rotating log configuration
│   ├── validators.py            # Data integrity checks
│   └── retry.py                 # Retry logic with backoff
│
├── tests/
│   ├── __init__.py
│   ├── test_config.py           # Config validation tests
│   ├── test_database.py         # ORM & persistence tests
│   ├── test_features.py         # Indicator calculation tests
│   ├── test_collectors.py       # Collector tests
│   └── test_validators.py       # Data validation tests
│
└── logs/
    └── market_data.log          # Rotating log file
```

## Configuration

### config.py

Centralized configuration with environment variable validation:

```python
# API Credentials (required)
BINANCE_API_KEY = "your_key"
BINANCE_API_SECRET = "your_secret"
DATABASE_URL = "postgresql://..."

# Trading parameters
SYMBOL = "SOLUSDT"
TIMEFRAMES = ["1m", "5m", "15m", "1h", "4h", "1d"]

# Collection parameters
HISTORICAL_LOOKBACK_DAYS = 365
MAX_HISTORICAL_LIMIT = 1000

# Retry configuration
RETRY_BACKOFF_SECONDS = 2.0
MAX_RETRY_ATTEMPTS = 5

# WebSocket parameters
WEBSOCKET_HEARTBEAT_INTERVAL = 30
```

## Database Schema

### sol_ohlcv table

OHLCV candlestick data from Binance Futures

```sql
CREATE TABLE sol_ohlcv (
    timestamp BIGINT NOT NULL,              -- Candle open time (ms)
    timeframe VARCHAR(10) NOT NULL,         -- Interval: 1m, 5m, etc
    open DOUBLE PRECISION NOT NULL,         -- Opening price
    high DOUBLE PRECISION NOT NULL,         -- Highest price
    low DOUBLE PRECISION NOT NULL,          -- Lowest price
    close DOUBLE PRECISION NOT NULL,        -- Closing price
    volume DOUBLE PRECISION NOT NULL,       -- Base asset volume (SOL)
    trade_count INTEGER NOT NULL,           -- Number of trades
    quote_asset_volume DOUBLE PRECISION,    -- Quote asset volume (USDT)
    taker_buy_base DOUBLE PRECISION,        -- Taker buy volume
    taker_buy_quote DOUBLE PRECISION,       -- Taker buy value
    PRIMARY KEY (timestamp, timeframe)
);
```

### sol_features table

Computed technical indicators

```sql
CREATE TABLE sol_features (
    timestamp BIGINT NOT NULL,              -- Aligned with OHLCV
    timeframe VARCHAR(10) NOT NULL,
    vwap DOUBLE PRECISION NOT NULL,         -- Volume weighted avg price
    atr_14 DOUBLE PRECISION NOT NULL,       -- Average true range (14)
    rvol DOUBLE PRECISION NOT NULL,         -- Relative volume (20 SMA)
    PRIMARY KEY (timestamp, timeframe)
);
```

## Core Modules

### collector/historical.py

Fetches historical klines from Binance Futures REST API with pagination:

```python
collector = HistoricalCollector(
    symbol="SOLUSDT",
    timeframes=["1m", "5m"],
    lookback_days=365
)
await collector.bootstrap()  # Fetches all historical data
```

**Features:**
- Pagination for >1000 candle results
- Exponential backoff retry on rate limits
- Duplicate prevention via composite key
- Progress logging

### collector/websocket.py

Streams live klines from Binance Futures WebSocket:

```python
streamer = FuturesKlineStreamer(timeframes=["1m", "5m"])
await streamer.start()  # Runs indefinitely
```

**Features:**
- Multiple stream subscriptions
- Auto-reconnection on disconnect
- Heartbeat monitoring (detects stale connections)
- Per-candle database persistence

### features/indicators.py

Computes technical indicators from OHLCV data:

```python
df = fetch_ohlcv_dataframe("1m")
features = build_feature_frame(df)
```

**Indicators:**
- **VWAP**: Volume-weighted typical price (running average)
- **ATR(14)**: Average true range (volatility measure)
- **RVOL**: Relative volume vs 20-candle moving average

### database/repository.py

Persistence and query layer with UPSERT logic:

```python
# Insert with automatic deduplication
insert_ohlcv([record])

# Fetch data for analysis
df = fetch_ohlcv_dataframe("1h", limit=500)
```

**Features:**
- PostgreSQL native UPSERT (ON CONFLICT)
- Composite key deduplication
- DataFrame conversion for pandas analysis
- Session management and error handling

### utils/validators.py

Data integrity validation:

```python
# Validate single record
validate_ohlcv_record(record)

# Detect issues in dataset
detect_missing_candles(df, "1m")
detect_duplicate_candles(df, "1m")
validate_dataframe_integrity(df, "1m")
```

**Checks:**
- Price consistency (high >= low, etc.)
- Missing candles in sequence
- Duplicate detection
- Timestamp alignment

### utils/retry.py

Exponential backoff retry logic:

```python
result = await retry_with_backoff(
    async_function,
    max_attempts=5,
    backoff_seconds=2.0,
    jitter=True
)
```

## Testing

Run the test suite:

```bash
# All tests
pytest

# With coverage
pytest --cov=. --cov-report=html

# Specific test file
pytest tests/test_database.py -v

# Specific test
pytest tests/test_features.py::TestVWAP::test_compute_vwap_basic -v
```

**Test coverage:**
- ✓ Config validation (environment variables)
- ✓ ORM models and database operations
- ✓ Historical data collection
- ✓ WebSocket message processing
- ✓ Feature calculations (VWAP, ATR, RVOL)
- ✓ Data validation (missing candles, duplicates)

## Monitoring & Logging

### Log files

Logs rotate in `logs/market_data.log`:
- File: DEBUG and above (detailed troubleshooting)
- Console: INFO and above (operational status)
- Rotation: 10MB per file, keep 5 backups

### Key metrics to monitor

```
✓ WebSocket connection count    # Monitor reconnections
✓ Historical bootstrap progress  # Timeframe completion
✓ Message count                 # Live kline throughput
✓ Database insert count         # Persistence verification
✓ Missing candles               # Data quality
✓ Duplicate candles             # Data corruption
```

### Log levels

- **DEBUG**: Detailed execution flow (rarely needed in production)
- **INFO**: Operational events (normal operation logs here)
- **WARNING**: Recoverable issues (retries, reconnections)
- **ERROR**: Non-fatal failures (API errors with recovery)
- **CRITICAL**: Fatal errors (configuration, startup)

## Common Issues

### "Missing required environment variable: BINANCE_API_KEY"

**Cause**: `.env` file not populated

**Solution**:
```bash
cp .env.example .env
# Edit .env with real credentials
```

### "Failed to connect to database"

**Cause**: PostgreSQL not running or wrong connection string

**Solution**:
```bash
# Check PostgreSQL is running
psql postgres -U postgres

# Fix DATABASE_URL in .env
DATABASE_URL=postgresql://user:password@localhost:5432/solusdt_trader
```

### "No historical candles found for 1m"

**Cause**: API rate limiting or network issue

**Solution**: Check logs for details, wait a moment, restart

### High memory usage

**Cause**: Large OHLCV dataframe in memory

**Solution**: Reduce `limit` parameter in fetch_ohlcv_dataframe()

## Production Deployment

### Environment variables

Never commit `.env`. Use secure credential storage:

```bash
# Development (local .env)
export BINANCE_API_KEY="..."
export BINANCE_API_SECRET="..."
export DATABASE_URL="..."

# Production (systemd, k8s, etc)
# Use secrets management system
```

### Database tuning

```sql
-- Create indexes for query performance
CREATE INDEX idx_sol_ohlcv_timeframe ON sol_ohlcv(timeframe);
CREATE INDEX idx_sol_features_timeframe ON sol_features(timeframe);

-- Future: TimescaleDB for time-series optimization
CREATE EXTENSION IF NOT EXISTS timescaledb;
SELECT create_hypertable('sol_ohlcv', 'timestamp', if_not_exists => TRUE);
```

### Systemd service (optional)

```ini
# /etc/systemd/system/solusdt-market-data.service
[Unit]
Description=SOLUSDT Market Data Infrastructure
After=network.target postgresql.service

[Service]
Type=simple
User=trading
WorkingDirectory=/opt/solusdt-market-data
Environment="PATH=/opt/solusdt-market-data/.venv/bin"
ExecStart=/opt/solusdt-market-data/.venv/bin/python project/app.py
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

Start:
```bash
systemctl start solusdt-market-data
systemctl enable solusdt-market-data
```

## Future Enhancements

**Phase 2** (not in scope):
- Signal generation (breakout, mean reversion, etc)
- Order execution engine
- Position management

**Phase 3** (not in scope):
- Backtesting framework
- Machine learning model
- Portfolio optimization

## Contributing

Code standards:
- Python 3.12+ type hints required
- Docstrings for all functions/classes
- PEP 8 formatting
- Tests for new functionality

## Disclaimer

**This is market data infrastructure only. No trading signals or execution logic.**

Binance Futures trading involves significant risk. Use only with capital you can afford to lose. Past performance does not guarantee future results.

## License

Proprietary - All rights reserved

## Support

For issues or questions:
1. Check logs in `logs/market_data.log`
2. Review test files for usage examples
3. Consult docstrings in source code

