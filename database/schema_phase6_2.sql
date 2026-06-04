-- ==============================================================================
-- PHASE 6.2 SCHEMA EXTENSION: AI GOVERNANCE & MODEL MONITORING
-- ==============================================================================

-- 1. Regime Models
CREATE TABLE IF NOT EXISTS sol_regime_models (
    regime_model_id VARCHAR(100) PRIMARY KEY,
    timestamp BIGINT NOT NULL,
    regime VARCHAR(50) NOT NULL,
    model_version VARCHAR(50) NOT NULL,
    prediction DOUBLE PRECISION NOT NULL,
    confidence DOUBLE PRECISION NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_sol_regime_models_regime ON sol_regime_models(regime);

-- 2. Session Models
CREATE TABLE IF NOT EXISTS sol_session_models (
    session_model_id VARCHAR(100) PRIMARY KEY,
    timestamp BIGINT NOT NULL,
    session_name VARCHAR(50) NOT NULL,
    model_version VARCHAR(50) NOT NULL,
    prediction DOUBLE PRECISION NOT NULL,
    confidence DOUBLE PRECISION NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_sol_session_models_session ON sol_session_models(session_name);

-- 3. Model Monitoring (Drift)
CREATE TABLE IF NOT EXISTS sol_model_monitoring (
    monitor_id VARCHAR(100) PRIMARY KEY,
    model_id VARCHAR(100) NOT NULL,
    timestamp BIGINT NOT NULL,
    metric_name VARCHAR(50) NOT NULL, -- PSI, KS_STAT
    metric_value DOUBLE PRECISION NOT NULL,
    is_alert_triggered BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_sol_model_monitor_model ON sol_model_monitoring(model_id);

-- 4. Ensemble Predictions
CREATE TABLE IF NOT EXISTS sol_ensemble_predictions (
    ensemble_id VARCHAR(100) PRIMARY KEY,
    signal_id VARCHAR(100) NOT NULL,
    timestamp BIGINT NOT NULL,
    final_prob_win DOUBLE PRECISION NOT NULL,
    final_expected_rr DOUBLE PRECISION NOT NULL,
    constituent_models JSONB NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_sol_ensemble_signal ON sol_ensemble_predictions(signal_id);

-- 5. Signal Rankings
CREATE TABLE IF NOT EXISTS sol_signal_rankings (
    ranking_id VARCHAR(100) PRIMARY KEY,
    signal_id VARCHAR(100) NOT NULL,
    timestamp BIGINT NOT NULL,
    final_rank VARCHAR(10) NOT NULL, -- A+, A, B, C, REJECT
    reasoning JSONB NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_sol_rankings_signal ON sol_signal_rankings(signal_id);

-- 6. Model Explanations
CREATE TABLE IF NOT EXISTS sol_model_explanations (
    explanation_id VARCHAR(100) PRIMARY KEY,
    signal_id VARCHAR(100) NOT NULL,
    model_id VARCHAR(100) NOT NULL,
    explanation_text TEXT NOT NULL,
    top_features JSONB NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_sol_explanations_signal ON sol_model_explanations(signal_id);

-- 7. AI Performance Analytics
CREATE TABLE IF NOT EXISTS sol_ai_analytics (
    analytic_id VARCHAR(100) PRIMARY KEY,
    model_id VARCHAR(100) NOT NULL,
    timestamp BIGINT NOT NULL,
    accuracy DOUBLE PRECISION,
    roc_auc DOUBLE PRECISION,
    f1_score DOUBLE PRECISION,
    brier_score DOUBLE PRECISION,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_sol_ai_analytic_model ON sol_ai_analytics(model_id);
