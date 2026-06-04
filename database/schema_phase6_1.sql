-- ==============================================================================
-- PHASE 6.1 SCHEMA EXTENSION: AI RANKING & ADAPTIVE INTELLIGENCE
-- ==============================================================================

-- 1. Feature Vectors
CREATE TABLE IF NOT EXISTS sol_feature_vectors (
    feature_id VARCHAR(100) PRIMARY KEY,
    signal_id VARCHAR(100) NOT NULL,
    timestamp BIGINT NOT NULL,
    vector_data JSONB NOT NULL,
    version VARCHAR(20) NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_sol_feature_vectors_signal_id ON sol_feature_vectors(signal_id);
CREATE INDEX IF NOT EXISTS idx_sol_feature_vectors_timestamp ON sol_feature_vectors(timestamp);

-- 2. Datasets
CREATE TABLE IF NOT EXISTS sol_datasets (
    dataset_id VARCHAR(100) PRIMARY KEY,
    dataset_type VARCHAR(20) NOT NULL, -- TRAIN, VAL, TEST
    file_path VARCHAR(255) NOT NULL,
    feature_version VARCHAR(20) NOT NULL,
    row_count INTEGER NOT NULL,
    start_timestamp BIGINT NOT NULL,
    end_timestamp BIGINT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- 3. Labels
CREATE TABLE IF NOT EXISTS sol_labels (
    label_id VARCHAR(100) PRIMARY KEY,
    signal_id VARCHAR(100) NOT NULL,
    target_binary INTEGER, -- 1=WIN, 0=LOSS/BE
    target_multiclass VARCHAR(20), -- A+, A, B, C
    pnl_achieved DOUBLE PRECISION,
    rr_achieved DOUBLE PRECISION,
    version VARCHAR(20) NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_sol_labels_signal_id ON sol_labels(signal_id);

-- 4. Models
CREATE TABLE IF NOT EXISTS sol_models (
    model_id VARCHAR(100) PRIMARY KEY,
    model_type VARCHAR(50) NOT NULL, -- XGBOOST, LIGHTGBM, CATBOOST
    version VARCHAR(50) NOT NULL,
    dataset_id VARCHAR(100) NOT NULL,
    hyperparameters JSONB NOT NULL,
    metrics JSONB NOT NULL,
    file_path VARCHAR(255) NOT NULL,
    is_active BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- 5. Feature Importance
CREATE TABLE IF NOT EXISTS sol_feature_importance (
    importance_id VARCHAR(100) PRIMARY KEY,
    model_id VARCHAR(100) NOT NULL,
    feature_name VARCHAR(100) NOT NULL,
    importance_score DOUBLE PRECISION NOT NULL,
    importance_type VARCHAR(50) NOT NULL, -- SHAP, GAIN, PERMUTATION
    context VARCHAR(100) DEFAULT 'GLOBAL', -- e.g., REGIME_TRENDING
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- 6. Signal Probabilities
CREATE TABLE IF NOT EXISTS sol_signal_probabilities (
    prob_id VARCHAR(100) PRIMARY KEY,
    signal_id VARCHAR(100) NOT NULL,
    model_id VARCHAR(100) NOT NULL,
    prob_win DOUBLE PRECISION NOT NULL,
    prob_loss DOUBLE PRECISION NOT NULL,
    expected_rr DOUBLE PRECISION NOT NULL,
    predicted_quality VARCHAR(20) NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_sol_signal_prob_signal_id ON sol_signal_probabilities(signal_id);

-- 7. Calibration Metrics
CREATE TABLE IF NOT EXISTS sol_calibration_metrics (
    cal_id VARCHAR(100) PRIMARY KEY,
    model_id VARCHAR(100) NOT NULL,
    brier_score DOUBLE PRECISION NOT NULL,
    expected_calibration_error DOUBLE PRECISION NOT NULL,
    calibration_method VARCHAR(50) NOT NULL, -- ISOTONIC, PLATT
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);
