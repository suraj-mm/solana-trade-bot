-- ==============================================================================
-- PHASE 4.2 SCHEMA EXTENSION: SIGNAL LIFECYCLE & ANALYTICS INFRASTRUCTURE
-- ==============================================================================

-- 1. Signal States
CREATE TABLE IF NOT EXISTS sol_signal_states (
    timestamp BIGINT NOT NULL,
    timeframe VARCHAR(10) NOT NULL DEFAULT '1m',
    signal_id VARCHAR(100) NOT NULL,
    previous_state VARCHAR(30),
    current_state VARCHAR(30) NOT NULL,
    transition_reason VARCHAR(100),
    transition_confidence DOUBLE PRECISION,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (timestamp, timeframe, signal_id)
);

CREATE INDEX IF NOT EXISTS idx_sol_signal_states_id ON sol_signal_states (signal_id);
CREATE INDEX IF NOT EXISTS idx_sol_signal_states_curr ON sol_signal_states (current_state);

-- 2. Trade Lifecycle
CREATE TABLE IF NOT EXISTS sol_trade_lifecycle (
    timestamp BIGINT NOT NULL,
    timeframe VARCHAR(10) NOT NULL DEFAULT '1m',
    signal_id VARCHAR(100) NOT NULL,
    trade_state VARCHAR(30) NOT NULL,
    trade_age INTEGER NOT NULL,
    sl_status VARCHAR(20),
    tp_status VARCHAR(20),
    trailing_state VARCHAR(30),
    breakeven_flag BOOLEAN DEFAULT FALSE,
    expiration_flag BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (timestamp, timeframe, signal_id)
);

-- 3. Execution Filters
CREATE TABLE IF NOT EXISTS sol_execution_filters (
    timestamp BIGINT NOT NULL,
    timeframe VARCHAR(10) NOT NULL DEFAULT '1m',
    spread_state VARCHAR(30),
    liquidity_state VARCHAR(30),
    volatility_state VARCHAR(30),
    execution_status VARCHAR(30) NOT NULL,
    execution_confidence DOUBLE PRECISION,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (timestamp, timeframe)
);

-- 4. Alerts
CREATE TABLE IF NOT EXISTS sol_alerts (
    timestamp BIGINT NOT NULL,
    timeframe VARCHAR(10) NOT NULL DEFAULT '1m',
    signal_id VARCHAR(100),
    alert_type VARCHAR(50) NOT NULL,
    alert_status VARCHAR(30) NOT NULL,
    delivery_status VARCHAR(30) NOT NULL,
    priority_level VARCHAR(20) NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (timestamp, timeframe, alert_type)
);

-- 5. Signal Store (AI Training DB)
CREATE TABLE IF NOT EXISTS sol_signal_store (
    timestamp BIGINT NOT NULL,
    timeframe VARCHAR(10) NOT NULL DEFAULT '1m',
    signal_id VARCHAR(100) NOT NULL,
    feature_vector JSONB,
    signal_score JSONB,
    risk_profile JSONB,
    lifecycle_state VARCHAR(30),
    outcome_placeholder JSONB,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (timestamp, timeframe, signal_id)
);

-- 6. Signal Analytics
CREATE TABLE IF NOT EXISTS sol_signal_analytics (
    timestamp BIGINT NOT NULL,
    timeframe VARCHAR(10) NOT NULL DEFAULT '1m',
    metric_name VARCHAR(50) NOT NULL,
    metric_value DOUBLE PRECISION NOT NULL,
    regime_context VARCHAR(30),
    session_context VARCHAR(50),
    signal_type VARCHAR(20),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (timestamp, timeframe, metric_name, signal_type)
);

CREATE INDEX IF NOT EXISTS idx_sol_sig_analytics_metric ON sol_signal_analytics (metric_name);
