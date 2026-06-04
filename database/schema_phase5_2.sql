-- ==============================================================================
-- PHASE 5.2 SCHEMA EXTENSION: EDGE VALIDATION & GOVERNANCE
-- ==============================================================================

-- 1. Structure Analytics
CREATE TABLE IF NOT EXISTS sol_structure_analytics (
    backtest_id VARCHAR(100) REFERENCES sol_backtests(backtest_id),
    structure_type VARCHAR(50) NOT NULL,
    win_rate DOUBLE PRECISION NOT NULL,
    profit_factor DOUBLE PRECISION NOT NULL,
    expectancy DOUBLE PRECISION NOT NULL,
    avg_rr DOUBLE PRECISION NOT NULL,
    total_trades INTEGER NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (backtest_id, structure_type)
);

-- 2. Monte Carlo
CREATE TABLE IF NOT EXISTS sol_monte_carlo (
    backtest_id VARCHAR(100) REFERENCES sol_backtests(backtest_id),
    simulation_runs INTEGER NOT NULL,
    expected_drawdown DOUBLE PRECISION NOT NULL,
    worst_case_drawdown DOUBLE PRECISION NOT NULL,
    risk_of_ruin DOUBLE PRECISION NOT NULL,
    tail_risk DOUBLE PRECISION NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (backtest_id)
);

-- 3. Parameter Optimization
CREATE TABLE IF NOT EXISTS sol_parameter_optimization (
    opt_run_id VARCHAR(100) PRIMARY KEY,
    strategy_name VARCHAR(100) NOT NULL,
    parameters JSONB NOT NULL,
    score DOUBLE PRECISION NOT NULL,
    is_overfit BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- 4. Walk-Forward
CREATE TABLE IF NOT EXISTS sol_walk_forward (
    wf_run_id VARCHAR(100) PRIMARY KEY,
    strategy_name VARCHAR(100) NOT NULL,
    training_period VARCHAR(100) NOT NULL,
    validation_period VARCHAR(100) NOT NULL,
    forward_period VARCHAR(100) NOT NULL,
    walk_forward_score DOUBLE PRECISION NOT NULL,
    generalization_score DOUBLE PRECISION NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- 5. Signal Quality
CREATE TABLE IF NOT EXISTS sol_signal_quality (
    signal_id VARCHAR(100) PRIMARY KEY,
    quality_tier VARCHAR(20) NOT NULL, -- A+, A, B, LOW
    confidence_score DOUBLE PRECISION NOT NULL,
    historical_expectancy DOUBLE PRECISION NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- 6. Strategy Status (Kill Switch)
CREATE TABLE IF NOT EXISTS sol_strategy_status (
    strategy_name VARCHAR(100) PRIMARY KEY,
    status VARCHAR(20) NOT NULL, -- SAFE, WARNING, RESTRICTED, DISABLED
    reason VARCHAR(255),
    last_updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);
