-- ==============================================================================
-- PHASE 7.1 SCHEMA EXTENSION: DECISION OPERATING SYSTEM (DOS)
-- ==============================================================================

-- 1. Executive Decisions
CREATE TABLE IF NOT EXISTS sol_executive_decisions (
    decision_id VARCHAR(100) PRIMARY KEY,
    signal_id VARCHAR(100) NOT NULL,
    timestamp BIGINT NOT NULL,
    verdict VARCHAR(50) NOT NULL, -- HIGH_CONVICTION_LONG, NEUTRAL, etc.
    probability DOUBLE PRECISION NOT NULL,
    expected_rr DOUBLE PRECISION NOT NULL,
    risk_level VARCHAR(50) NOT NULL,
    reasoning JSONB NOT NULL,
    invalidation_criteria JSONB NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_sol_exec_decision_signal ON sol_executive_decisions(signal_id);

-- 2. Market Narratives
CREATE TABLE IF NOT EXISTS sol_market_narratives (
    narrative_id VARCHAR(100) PRIMARY KEY,
    timestamp BIGINT NOT NULL,
    market_state VARCHAR(50) NOT NULL,
    narrative_text TEXT NOT NULL,
    bias VARCHAR(20) NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- 3. Institutional Heatmap Zones
CREATE TABLE IF NOT EXISTS sol_heatmap_zones (
    zone_id VARCHAR(100) PRIMARY KEY,
    timestamp BIGINT NOT NULL,
    price_level DOUBLE PRECISION NOT NULL,
    zone_type VARCHAR(50) NOT NULL, -- LIQUIDITY_POOL, FVG, ORDERBLOCK
    intensity_score DOUBLE PRECISION NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- 4. Signal Terminal
CREATE TABLE IF NOT EXISTS sol_signal_terminal (
    terminal_id VARCHAR(100) PRIMARY KEY,
    signal_id VARCHAR(100) NOT NULL,
    timestamp BIGINT NOT NULL,
    current_rank VARCHAR(10) NOT NULL,
    historical_win_rate DOUBLE PRECISION NOT NULL,
    sample_size INTEGER NOT NULL,
    reliability_score DOUBLE PRECISION NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_sol_signal_terminal_signal ON sol_signal_terminal(signal_id);

-- 5. Trade Replays
CREATE TABLE IF NOT EXISTS sol_trade_replays (
    replay_id VARCHAR(100) PRIMARY KEY,
    signal_id VARCHAR(100) NOT NULL,
    timestamp BIGINT NOT NULL,
    reconstruction_data JSONB NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_sol_trade_replay_signal ON sol_trade_replays(signal_id);

-- 6. AI Explanations Terminal
CREATE TABLE IF NOT EXISTS sol_ai_explanations (
    explanation_terminal_id VARCHAR(100) PRIMARY KEY,
    signal_id VARCHAR(100) NOT NULL,
    timestamp BIGINT NOT NULL,
    confidence_score DOUBLE PRECISION NOT NULL,
    top_contributors JSONB NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_sol_ai_expl_signal ON sol_ai_explanations(signal_id);

-- 7. Risk Terminal
CREATE TABLE IF NOT EXISTS sol_risk_terminal (
    risk_id VARCHAR(100) PRIMARY KEY,
    timestamp BIGINT NOT NULL,
    current_risk_state VARCHAR(50) NOT NULL, -- SAFE, CAUTION, HIGH_RISK, CRITICAL
    expected_volatility DOUBLE PRECISION NOT NULL,
    signal_concentration DOUBLE PRECISION NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);
