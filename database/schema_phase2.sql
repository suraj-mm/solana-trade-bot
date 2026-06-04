/**
 * PHASE 2: MARKET INTELLIGENCE LAYER SCHEMA
 * SOLUSDT Binance Futures Market Intelligence Tables
 *
 * Design principles:
 * - High-frequency market data (millions of records daily)
 * - Composite primary keys for deduplication
 * - Indexes on commonly queried columns
 * - Separate tables per intelligence module
 * - Partition-ready structure (future TimescaleDB migration)
 * - Optimized for time-series queries
 */

-- ============================================================================
-- 1. OPEN INTEREST INTELLIGENCE TABLE
-- ============================================================================
CREATE TABLE IF NOT EXISTS sol_open_interest (
    id BIGSERIAL PRIMARY KEY,
    timestamp BIGINT NOT NULL,
    open_interest DECIMAL(20, 2) NOT NULL CHECK (open_interest >= 0),
    oi_delta DECIMAL(20, 2) NOT NULL,
    oi_velocity DECIMAL(15, 4),  -- Change rate per minute
    oi_acceleration DECIMAL(15, 4),  -- Rate of change of velocity
    rolling_oi_5m DECIMAL(20, 2),  -- 5-minute rolling average
    rolling_oi_15m DECIMAL(20, 2),  -- 15-minute rolling average
    rolling_oi_1h DECIMAL(20, 2),  -- 1-hour rolling average
    divergence_flag BOOLEAN DEFAULT FALSE,  -- OI divergence from price
    divergence_type VARCHAR(20),  -- 'BULLISH' | 'BEARISH' | 'NEUTRAL'
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(timestamp)
);

CREATE INDEX idx_sol_oi_timestamp ON sol_open_interest(timestamp DESC);
CREATE INDEX idx_sol_oi_divergence ON sol_open_interest(divergence_flag, timestamp DESC);
CREATE INDEX idx_sol_oi_created ON sol_open_interest(created_at DESC);

-- ============================================================================
-- 2. FUNDING RATE INTELLIGENCE TABLE
-- ============================================================================
CREATE TABLE IF NOT EXISTS sol_funding (
    id BIGSERIAL PRIMARY KEY,
    timestamp BIGINT NOT NULL,
    funding_rate DECIMAL(10, 8) NOT NULL,  -- Current 8-hour funding rate
    funding_delta DECIMAL(10, 8),  -- Change from previous
    funding_momentum DECIMAL(10, 6),  -- Rate of change
    funding_percentile DECIMAL(5, 2),  -- 0-100, historical percentile
    extreme_zone VARCHAR(20),  -- 'POSITIVE_EXTREME' | 'NEGATIVE_EXTREME' | 'NEUTRAL'
    rolling_funding_8h DECIMAL(10, 8),  -- 8-hour rolling average
    rolling_funding_24h DECIMAL(10, 8),  -- 24-hour rolling average
    squeeze_indicator BOOLEAN DEFAULT FALSE,  -- OI overheated + extreme funding
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(timestamp)
);

CREATE INDEX idx_sol_funding_timestamp ON sol_funding(timestamp DESC);
CREATE INDEX idx_sol_funding_extreme_zone ON sol_funding(extreme_zone, timestamp DESC);
CREATE INDEX idx_sol_funding_squeeze ON sol_funding(squeeze_indicator, timestamp DESC);

CREATE TABLE IF NOT EXISTS sol_trade_ticks (
    id BIGSERIAL PRIMARY KEY,
    timestamp BIGINT NOT NULL,
    trade_id BIGINT NOT NULL,  -- Binance trade ID
    price DECIMAL(12, 4) NOT NULL CHECK (price > 0),
    quantity DECIMAL(15, 4) NOT NULL CHECK (quantity > 0),
    quote_value DECIMAL(20, 2) NOT NULL,  -- price * quantity
    is_buyer_aggressor BOOLEAN NOT NULL,
    is_seller_aggressor BOOLEAN NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(trade_id)  -- Deduplication
);

CREATE INDEX idx_sol_trade_ticks_timestamp ON sol_trade_ticks(timestamp DESC);
CREATE INDEX idx_sol_trade_ticks_trade_id ON sol_trade_ticks(trade_id DESC);
CREATE INDEX idx_sol_trade_ticks_aggressor ON sol_trade_ticks(is_buyer_aggressor, timestamp DESC);

-- ============================================================================ 
-- 4. SESSION INTELLIGENCE TABLE (PHASE 2.2) 
-- ============================================================================ 
CREATE TABLE IF NOT EXISTS sol_session ( 
    timestamp BIGINT PRIMARY KEY, 
    session_name VARCHAR(16) NOT NULL, -- ASIA, LONDON, NEW_YORK 
    session_strength FLOAT NOT NULL, 
    overlap_flag BOOLEAN NOT NULL DEFAULT FALSE, 
    transition_flag BOOLEAN NOT NULL DEFAULT FALSE, 
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP 
); 
 
CREATE INDEX IF NOT EXISTS idx_sol_session_timestamp ON sol_session(timestamp DESC); 
CREATE INDEX IF NOT EXISTS idx_sol_session_session_name ON sol_session(session_name, timestamp DESC); 
 
-- ============================================================================ 
-- 5. MARKET REGIME INTELLIGENCE TABLE (PHASE 2.2) 
-- ============================================================================ 
CREATE TABLE IF NOT EXISTS sol_market_regime ( 
    timestamp BIGINT PRIMARY KEY, 
    market_regime VARCHAR(16) NOT NULL, -- TRENDING, RANGING, VOLATILE, LOW_VOL 
    atr FLOAT NOT NULL, 
    adx FLOAT NOT NULL, 
    volatility_percentile FLOAT NOT NULL, 
    rvol FLOAT NOT NULL, 
    confidence_score FLOAT NOT NULL, 
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP 
); 
 
CREATE INDEX IF NOT EXISTS idx_sol_market_regime_timestamp ON sol_market_regime(timestamp DESC); 
CREATE INDEX IF NOT EXISTS idx_sol_market_regime_regime ON sol_market_regime(market_regime, timestamp DESC); 
 
-- ============================================================================ 
-- 6. FEATURE STORE TABLE (PHASE 2.2) 
-- ============================================================================ 
CREATE TABLE IF NOT EXISTS sol_feature_store ( 
    timestamp BIGINT PRIMARY KEY, 
    open FLOAT, 
    high FLOAT, 
    low FLOAT, 
    close FLOAT, 
    volume FLOAT, 
    vwap FLOAT, 
    atr FLOAT, 
    rvol FLOAT, 
    open_interest FLOAT, 
    oi_delta FLOAT, 
    oi_velocity FLOAT, 
    funding FLOAT, 
    funding_delta FLOAT, 
    funding_momentum FLOAT, 
    cvd FLOAT, 
    delta_volume FLOAT, 
    orderbook_imbalance FLOAT, 
    bid_pressure FLOAT, 
    ask_pressure FLOAT, 
    session_strength FLOAT, 
    market_regime VARCHAR(16), 
    feature_version INT DEFAULT 1, 
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, 
    UNIQUE(timestamp, feature_version) 
); 
 
CREATE INDEX IF NOT EXISTS idx_sol_feature_store_timestamp ON sol_feature_store(timestamp DESC); 
CREATE INDEX IF NOT EXISTS idx_sol_feature_store_version ON sol_feature_store(feature_version); 
-- ============================================================================
-- 4. CUMULATIVE VOLUME DELTA TABLE
-- ============================================================================
CREATE TABLE IF NOT EXISTS sol_cvd (
    id BIGSERIAL PRIMARY KEY,
    timestamp BIGINT NOT NULL,
    timeframe VARCHAR(10) NOT NULL,  -- '1m', '5m', '15m', '1h', '4h', '1d'
    buy_volume DECIMAL(20, 2) NOT NULL CHECK (buy_volume >= 0),
    sell_volume DECIMAL(20, 2) NOT NULL CHECK (sell_volume >= 0),
    delta_volume DECIMAL(20, 2) NOT NULL,  -- buy_volume - sell_volume
    cumulative_delta DECIMAL(25, 2) NOT NULL,  -- Running sum from start of day
    delta_divergence BOOLEAN DEFAULT FALSE,  -- Price higher high + CVD lower high
    divergence_type VARCHAR(20),  -- 'BULLISH' | 'BEARISH' | 'NEUTRAL'
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(timestamp, timeframe)
);

CREATE INDEX idx_sol_cvd_timestamp ON sol_cvd(timestamp DESC);
CREATE INDEX idx_sol_cvd_timeframe ON sol_cvd(timeframe, timestamp DESC);
CREATE INDEX idx_sol_cvd_divergence ON sol_cvd(delta_divergence, timestamp DESC);

-- ============================================================================
-- 5. ORDERBOOK INTELLIGENCE TABLE
-- ============================================================================
CREATE TABLE IF NOT EXISTS sol_orderbook (
    id BIGSERIAL PRIMARY KEY,
    timestamp BIGINT NOT NULL,
    bid_pressure DECIMAL(10, 6),  -- Percentage of bids vs total volume
    ask_pressure DECIMAL(10, 6),  -- Percentage of asks vs total volume
    imbalance_ratio DECIMAL(10, 6) NOT NULL,  -- bids / (bids + asks)
    bid_wall_count INT DEFAULT 0,  -- Number of large bid orders
    ask_wall_count INT DEFAULT 0,  -- Number of large ask orders
    wall_persistence DECIMAL(8, 2),  -- Seconds wall has been present
    liquidity_pull_count INT DEFAULT 0,  -- Count of sudden removals
    liquidity_pull_volume DECIMAL(20, 2),  -- Total volume of pulled liquidity
    spoof_flag BOOLEAN DEFAULT FALSE,  -- Suspected spoofing activity
    spoof_confidence DECIMAL(5, 2),  -- 0-100 confidence level
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(timestamp)
);

CREATE INDEX idx_sol_orderbook_timestamp ON sol_orderbook(timestamp DESC);
CREATE INDEX idx_sol_orderbook_imbalance ON sol_orderbook(imbalance_ratio, timestamp DESC);
CREATE INDEX idx_sol_orderbook_spoof ON sol_orderbook(spoof_flag, timestamp DESC);
CREATE INDEX idx_sol_orderbook_wall_persistence ON sol_orderbook(wall_persistence DESC);

-- ============================================================================
-- 6. ORDERBOOK SNAPSHOT DETAIL TABLE (High-frequency snapshot data)
-- ============================================================================
CREATE TABLE IF NOT EXISTS sol_orderbook_snapshots (
    id BIGSERIAL PRIMARY KEY,
    timestamp BIGINT NOT NULL,
    bid_levels JSONB NOT NULL,  -- Array of {price: DECIMAL, quantity: DECIMAL}
    ask_levels JSONB NOT NULL,  -- Array of {price: DECIMAL, quantity: DECIMAL}
    snapshot_size INT NOT NULL,  -- Number of levels captured
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_sol_orderbook_snap_timestamp ON sol_orderbook_snapshots(timestamp DESC);
CREATE INDEX idx_sol_orderbook_snap_created ON sol_orderbook_snapshots(created_at DESC);

-- ============================================================================
-- 7. MARKET INTELLIGENCE AGGREGATION TABLE (Hourly summaries)
-- ============================================================================
CREATE TABLE IF NOT EXISTS sol_intelligence_hourly (
    id BIGSERIAL PRIMARY KEY,
    hour_timestamp BIGINT NOT NULL,  -- Start of hour in milliseconds
    avg_oi DECIMAL(20, 2),
    max_oi DECIMAL(20, 2),
    min_oi DECIMAL(20, 2),
    oi_divergence_count INT DEFAULT 0,
    avg_funding_rate DECIMAL(10, 8),
    max_funding_rate DECIMAL(10, 8),
    min_funding_rate DECIMAL(10, 8),
    extreme_funding_count INT DEFAULT 0,
    total_trades INT DEFAULT 0,
    total_trade_volume DECIMAL(20, 2),
    avg_cvd DECIMAL(20, 2),
    avg_imbalance_ratio DECIMAL(10, 6),
    spoof_events_count INT DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(hour_timestamp)
);

CREATE INDEX idx_sol_intel_hour ON sol_intelligence_hourly(hour_timestamp DESC);
CREATE INDEX idx_sol_intel_created ON sol_intelligence_hourly(created_at DESC);
