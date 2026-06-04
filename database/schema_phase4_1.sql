-- ==============================================================================
-- PHASE 4.1 SCHEMA EXTENSION: SIGNAL CONTEXT & RISK DECISION INTELLIGENCE
-- ==============================================================================

-- 1. Signal Context
CREATE TABLE IF NOT EXISTS sol_signal_context (
    timestamp BIGINT NOT NULL,
    timeframe VARCHAR(10) NOT NULL DEFAULT '1m',
    trend_state VARCHAR(30),
    market_regime VARCHAR(30),
    session_name VARCHAR(50),
    oi_strength DOUBLE PRECISION,
    cvd_alignment BOOLEAN,
    fvg_quality DOUBLE PRECISION,
    liquidity_context VARCHAR(50),
    orderblock_context VARCHAR(50),
    vwap_relationship VARCHAR(30),
    context_confidence DOUBLE PRECISION,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (timestamp, timeframe)
);

CREATE INDEX IF NOT EXISTS idx_sol_signal_context_regime ON sol_signal_context (timeframe, market_regime);

-- 2. Trade Candidates
CREATE TABLE IF NOT EXISTS sol_trade_candidates (
    timestamp BIGINT NOT NULL,
    timeframe VARCHAR(10) NOT NULL DEFAULT '1m',
    candidate_type VARCHAR(20) NOT NULL, -- LONG or SHORT
    candidate_score DOUBLE PRECISION NOT NULL,
    confluence_strength DOUBLE PRECISION,
    trend_alignment VARCHAR(30),
    session_alignment VARCHAR(50),
    regime_alignment VARCHAR(30),
    setup_grade VARCHAR(10),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (timestamp, timeframe, candidate_type)
);

CREATE INDEX IF NOT EXISTS idx_sol_trade_candidates_grade ON sol_trade_candidates (timeframe, setup_grade);

-- 3. Signal Scores
CREATE TABLE IF NOT EXISTS sol_signal_scores (
    timestamp BIGINT NOT NULL,
    timeframe VARCHAR(10) NOT NULL DEFAULT '1m',
    bullish_score DOUBLE PRECISION NOT NULL,
    bearish_score DOUBLE PRECISION NOT NULL,
    signal_confidence DOUBLE PRECISION NOT NULL,
    signal_strength VARCHAR(20),
    signal_tier VARCHAR(30), -- INSTITUTIONAL, HIGH, MEDIUM, NOISE
    regime_context VARCHAR(30),
    session_context VARCHAR(50),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (timestamp, timeframe)
);

CREATE INDEX IF NOT EXISTS idx_sol_signal_scores_tier ON sol_signal_scores (timeframe, signal_tier);

-- 4. Risk Profiles
CREATE TABLE IF NOT EXISTS sol_risk_profiles (
    timestamp BIGINT NOT NULL,
    timeframe VARCHAR(10) NOT NULL DEFAULT '1m',
    candidate_type VARCHAR(20) NOT NULL,
    entry_price DOUBLE PRECISION NOT NULL,
    stop_loss DOUBLE PRECISION NOT NULL,
    take_profit DOUBLE PRECISION NOT NULL,
    rr_ratio DOUBLE PRECISION NOT NULL,
    atr_context DOUBLE PRECISION,
    structure_context VARCHAR(50),
    volatility_adjustment DOUBLE PRECISION,
    risk_grade VARCHAR(20),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (timestamp, timeframe, candidate_type)
);

CREATE INDEX IF NOT EXISTS idx_sol_risk_profiles_grade ON sol_risk_profiles (timeframe, risk_grade);

-- 5. Signal Validation
CREATE TABLE IF NOT EXISTS sol_signal_validation (
    timestamp BIGINT NOT NULL,
    timeframe VARCHAR(10) NOT NULL DEFAULT '1m',
    candidate_type VARCHAR(20) NOT NULL,
    validation_status VARCHAR(30) NOT NULL, -- VALID, REJECTED, WEAK_SIGNAL, HIGH_RISK
    rejection_reason VARCHAR(100),
    validation_score DOUBLE PRECISION,
    risk_flag BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (timestamp, timeframe, candidate_type)
);

CREATE INDEX IF NOT EXISTS idx_sol_signal_validation_status ON sol_signal_validation (timeframe, validation_status);
