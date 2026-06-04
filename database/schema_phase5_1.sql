-- ==============================================================================
-- PHASE 5.1 SCHEMA EXTENSION: RESEARCH, BACKTESTING & EXPECTANCY
-- ==============================================================================

-- 1. Replay Sessions
CREATE TABLE IF NOT EXISTS sol_replay_sessions (
    session_id VARCHAR(100) PRIMARY KEY,
    start_timestamp BIGINT NOT NULL,
    end_timestamp BIGINT NOT NULL,
    current_timestamp BIGINT NOT NULL,
    status VARCHAR(30) NOT NULL,
    config JSONB,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- 2. Backtests
CREATE TABLE IF NOT EXISTS sol_backtests (
    backtest_id VARCHAR(100) PRIMARY KEY,
    session_id VARCHAR(100) REFERENCES sol_replay_sessions(session_id),
    strategy_name VARCHAR(100) NOT NULL,
    params JSONB,
    status VARCHAR(30) NOT NULL,
    total_trades INTEGER DEFAULT 0,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- 3. Trade Outcomes
CREATE TABLE IF NOT EXISTS sol_trade_outcomes (
    backtest_id VARCHAR(100) REFERENCES sol_backtests(backtest_id),
    signal_id VARCHAR(100) NOT NULL,
    entry_timestamp BIGINT NOT NULL,
    exit_timestamp BIGINT NOT NULL,
    outcome VARCHAR(30) NOT NULL, -- WIN, LOSS, BREAKEVEN, PARTIAL_WIN
    pnl DOUBLE PRECISION NOT NULL,
    rr_achieved DOUBLE PRECISION NOT NULL,
    max_favorable_excursion DOUBLE PRECISION NOT NULL,
    max_adverse_excursion DOUBLE PRECISION NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (backtest_id, signal_id)
);

CREATE INDEX IF NOT EXISTS idx_sol_outcomes_res ON sol_trade_outcomes (outcome);

-- 4. Expectancy
CREATE TABLE IF NOT EXISTS sol_expectancy (
    backtest_id VARCHAR(100) REFERENCES sol_backtests(backtest_id),
    timeframe VARCHAR(10) NOT NULL DEFAULT '1m',
    expectancy DOUBLE PRECISION NOT NULL,
    profit_factor DOUBLE PRECISION NOT NULL,
    win_rate DOUBLE PRECISION NOT NULL,
    avg_rr DOUBLE PRECISION NOT NULL,
    sharpe_ratio DOUBLE PRECISION,
    sortino_ratio DOUBLE PRECISION,
    max_drawdown DOUBLE PRECISION,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (backtest_id, timeframe)
);

-- 5. Feature Performance
CREATE TABLE IF NOT EXISTS sol_feature_performance (
    backtest_id VARCHAR(100) REFERENCES sol_backtests(backtest_id),
    feature_name VARCHAR(100) NOT NULL,
    feature_value VARCHAR(100) NOT NULL,
    win_rate DOUBLE PRECISION NOT NULL,
    avg_rr DOUBLE PRECISION NOT NULL,
    sample_size INTEGER NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (backtest_id, feature_name, feature_value)
);

-- 6. Regime Analytics
CREATE TABLE IF NOT EXISTS sol_regime_analytics (
    backtest_id VARCHAR(100) REFERENCES sol_backtests(backtest_id),
    market_regime VARCHAR(50) NOT NULL,
    win_rate DOUBLE PRECISION NOT NULL,
    expectancy DOUBLE PRECISION NOT NULL,
    profit_factor DOUBLE PRECISION NOT NULL,
    total_trades INTEGER NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (backtest_id, market_regime)
);

-- 7. Session Analytics
CREATE TABLE IF NOT EXISTS sol_session_analytics (
    backtest_id VARCHAR(100) REFERENCES sol_backtests(backtest_id),
    session_name VARCHAR(50) NOT NULL,
    win_rate DOUBLE PRECISION NOT NULL,
    expectancy DOUBLE PRECISION NOT NULL,
    profit_factor DOUBLE PRECISION NOT NULL,
    total_trades INTEGER NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (backtest_id, session_name)
);
