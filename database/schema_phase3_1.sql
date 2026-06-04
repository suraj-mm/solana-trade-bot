-- Phase 3.1 Market Structure + Liquidity Intelligence Layer Schema

CREATE TABLE IF NOT EXISTS sol_market_structure (
    timestamp BIGINT NOT NULL,
    timeframe VARCHAR(10) NOT NULL,
    swing_type VARCHAR(20) NOT NULL,
    structure_level DOUBLE PRECISION NOT NULL,
    internal_external_flag VARCHAR(20) NOT NULL,
    higher_lower_flag VARCHAR(20) NOT NULL,
    atr_context DOUBLE PRECISION,
    regime_context VARCHAR(20),
    created_at TIMESTAMP NOT NULL,
    PRIMARY KEY (timestamp, timeframe)
);

CREATE INDEX IF NOT EXISTS idx_sol_market_structure_ts ON sol_market_structure (timestamp);
CREATE INDEX IF NOT EXISTS idx_sol_market_structure_type ON sol_market_structure (swing_type);

CREATE TABLE IF NOT EXISTS sol_bos (
    timestamp BIGINT NOT NULL,
    timeframe VARCHAR(10) NOT NULL,
    bos_type VARCHAR(20) NOT NULL,
    internal_external_flag VARCHAR(20) NOT NULL,
    volume_confirmation VARCHAR(20),
    oi_confirmation VARCHAR(20),
    cvd_confirmation VARCHAR(20),
    quality_score VARCHAR(20) NOT NULL,
    created_at TIMESTAMP NOT NULL,
    PRIMARY KEY (timestamp, timeframe)
);

CREATE INDEX IF NOT EXISTS idx_sol_bos_ts ON sol_bos (timestamp);
CREATE INDEX IF NOT EXISTS idx_sol_bos_quality ON sol_bos (quality_score);

CREATE TABLE IF NOT EXISTS sol_choch (
    timestamp BIGINT NOT NULL,
    timeframe VARCHAR(10) NOT NULL,
    choch_type VARCHAR(20) NOT NULL,
    confluence_score DOUBLE PRECISION NOT NULL,
    cvd_divergence_flag BOOLEAN NOT NULL,
    liquidity_sweep_flag BOOLEAN NOT NULL,
    funding_extreme_flag BOOLEAN NOT NULL,
    created_at TIMESTAMP NOT NULL,
    PRIMARY KEY (timestamp, timeframe)
);

CREATE INDEX IF NOT EXISTS idx_sol_choch_ts ON sol_choch (timestamp);

CREATE TABLE IF NOT EXISTS sol_liquidity (
    timestamp BIGINT NOT NULL,
    timeframe VARCHAR(10) NOT NULL,
    liquidity_type VARCHAR(20) NOT NULL,
    liquidity_level DOUBLE PRECISION NOT NULL,
    liquidity_strength DOUBLE PRECISION NOT NULL,
    sweep_status VARCHAR(20) NOT NULL,
    untapped_flag BOOLEAN NOT NULL,
    created_at TIMESTAMP NOT NULL,
    PRIMARY KEY (timestamp, timeframe)
);

CREATE INDEX IF NOT EXISTS idx_sol_liquidity_ts ON sol_liquidity (timestamp);
CREATE INDEX IF NOT EXISTS idx_sol_liquidity_status ON sol_liquidity (sweep_status);

CREATE TABLE IF NOT EXISTS sol_liquidity_sweeps (
    timestamp BIGINT NOT NULL,
    timeframe VARCHAR(10) NOT NULL,
    sweep_type VARCHAR(20) NOT NULL,
    aggression_score DOUBLE PRECISION NOT NULL,
    volume_reaction VARCHAR(20),
    cvd_reaction VARCHAR(20),
    orderbook_shift VARCHAR(20),
    reversal_probability DOUBLE PRECISION NOT NULL,
    created_at TIMESTAMP NOT NULL,
    PRIMARY KEY (timestamp, timeframe)
);

CREATE INDEX IF NOT EXISTS idx_sol_liquidity_sweeps_ts ON sol_liquidity_sweeps (timestamp);

CREATE TABLE IF NOT EXISTS sol_fvg (
    timestamp BIGINT NOT NULL,
    timeframe VARCHAR(10) NOT NULL,
    fvg_type VARCHAR(20) NOT NULL,
    gap_size DOUBLE PRECISION NOT NULL,
    fill_percentage DOUBLE PRECISION NOT NULL,
    mitigation_state VARCHAR(20) NOT NULL,
    volume_displacement VARCHAR(20),
    momentum_strength VARCHAR(20),
    trend_alignment VARCHAR(20),
    quality_score VARCHAR(20) NOT NULL,
    created_at TIMESTAMP NOT NULL,
    PRIMARY KEY (timestamp, timeframe)
);

CREATE INDEX IF NOT EXISTS idx_sol_fvg_ts ON sol_fvg (timestamp);
CREATE INDEX IF NOT EXISTS idx_sol_fvg_state ON sol_fvg (mitigation_state);
