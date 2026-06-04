-- ==============================================================================
-- PHASE 3.2 SCHEMA EXTENSION: STRUCTURAL CONFLUENCE & DECISION INTELLIGENCE
-- ==============================================================================

-- 1. Order Blocks
CREATE TABLE IF NOT EXISTS sol_orderblocks (
    timestamp BIGINT NOT NULL,
    timeframe VARCHAR(10) NOT NULL DEFAULT '1m',
    ob_type VARCHAR(20) NOT NULL,
    block_level DOUBLE PRECISION NOT NULL,
    reaction_strength VARCHAR(20),
    volume_confirmation VARCHAR(20),
    displacement_score DOUBLE PRECISION,
    liquidity_relationship VARCHAR(50),
    mitigation_state VARCHAR(20) NOT NULL,
    quality_score VARCHAR(20),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (timestamp, timeframe)
);

CREATE INDEX IF NOT EXISTS idx_sol_orderblocks_type ON sol_orderblocks (timeframe, ob_type);
CREATE INDEX IF NOT EXISTS idx_sol_orderblocks_state ON sol_orderblocks (timeframe, mitigation_state);

-- 2. PD Arrays (Premium / Discount)
CREATE TABLE IF NOT EXISTS sol_pd_array (
    timestamp BIGINT NOT NULL,
    timeframe VARCHAR(10) NOT NULL DEFAULT '1m',
    range_high DOUBLE PRECISION NOT NULL,
    range_low DOUBLE PRECISION NOT NULL,
    equilibrium DOUBLE PRECISION NOT NULL,
    premium_zone DOUBLE PRECISION NOT NULL,
    discount_zone DOUBLE PRECISION NOT NULL,
    premium_discount_state VARCHAR(20) NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (timestamp, timeframe)
);

-- 3. Trend State
CREATE TABLE IF NOT EXISTS sol_trend_state (
    timestamp BIGINT NOT NULL,
    timeframe VARCHAR(10) NOT NULL DEFAULT '1m',
    trend_state VARCHAR(30) NOT NULL,
    trend_strength DOUBLE PRECISION,
    continuation_probability DOUBLE PRECISION,
    reversal_probability DOUBLE PRECISION,
    compression_flag BOOLEAN DEFAULT FALSE,
    expansion_flag BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (timestamp, timeframe)
);

CREATE INDEX IF NOT EXISTS idx_sol_trend_state_type ON sol_trend_state (timeframe, trend_state);

-- 4. Structure Confluence (The Brain)
CREATE TABLE IF NOT EXISTS sol_structure_confluence (
    timestamp BIGINT NOT NULL,
    timeframe VARCHAR(10) NOT NULL DEFAULT '1m',
    bullish_score DOUBLE PRECISION NOT NULL,
    bearish_score DOUBLE PRECISION NOT NULL,
    confidence_score DOUBLE PRECISION NOT NULL,
    setup_grade VARCHAR(10) NOT NULL,
    trend_alignment VARCHAR(20),
    session_alignment VARCHAR(20),
    regime_alignment VARCHAR(20),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (timestamp, timeframe)
);

CREATE INDEX IF NOT EXISTS idx_sol_structure_confluence_grade ON sol_structure_confluence (timeframe, setup_grade);

-- 5. Structure Events Store (For AI Training / Indexing)
CREATE TABLE IF NOT EXISTS sol_structure_events (
    timestamp BIGINT NOT NULL,
    timeframe VARCHAR(10) NOT NULL DEFAULT '1m',
    event_type VARCHAR(50) NOT NULL,
    confluence_score DOUBLE PRECISION,
    market_context JSONB,
    session_context JSONB,
    regime_context JSONB,
    trade_outcome JSONB,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (timestamp, timeframe, event_type)
);

CREATE INDEX IF NOT EXISTS idx_sol_structure_events_type ON sol_structure_events (timeframe, event_type);
CREATE INDEX IF NOT EXISTS idx_sol_structure_events_score ON sol_structure_events (timeframe, confluence_score);
