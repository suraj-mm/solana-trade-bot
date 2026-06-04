-- ==============================================================================
-- BEYORA PLATFORM ENHANCEMENT LAYER SCHEMA
-- Permanent Trade History, Intelligent Alert System, Trade Journal
-- ==============================================================================

-- 1. PERMANENT TRADE HISTORY
CREATE TABLE IF NOT EXISTS trade_history (
    id UUID PRIMARY KEY,
    signal_id UUID NOT NULL,
    symbol VARCHAR(20) NOT NULL,
    direction VARCHAR(10) NOT NULL,
    entry_price NUMERIC,
    stop_loss NUMERIC,
    tp1 NUMERIC,
    tp2 NUMERIC,
    tp3 NUMERIC,
    confidence_score NUMERIC,
    signal_grade VARCHAR(5),
    reasoning JSONB,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    triggered_at TIMESTAMP WITH TIME ZONE,
    closed_at TIMESTAMP WITH TIME ZONE,
    close_price NUMERIC,
    outcome VARCHAR(20),
    rr_achieved NUMERIC,
    profit_loss NUMERIC,
    market_regime VARCHAR(50),
    session_name VARCHAR(20),
    model_version VARCHAR(50),
    feature_snapshot JSONB
);

CREATE INDEX IF NOT EXISTS idx_trade_history_signal_id ON trade_history(signal_id);
CREATE INDEX IF NOT EXISTS idx_trade_history_created_at ON trade_history(created_at);
CREATE INDEX IF NOT EXISTS idx_trade_history_outcome ON trade_history(outcome);

-- 2. INTELLIGENT ALERTS
CREATE TABLE IF NOT EXISTS alerts (
    id UUID PRIMARY KEY,
    signal_id UUID,
    alert_type VARCHAR(50) NOT NULL,
    severity VARCHAR(20) NOT NULL,
    title TEXT NOT NULL,
    message TEXT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    resolved BOOLEAN DEFAULT FALSE,
    alert_score NUMERIC
);

CREATE INDEX IF NOT EXISTS idx_alerts_signal_id ON alerts(signal_id);
CREATE INDEX IF NOT EXISTS idx_alerts_severity ON alerts(severity);
CREATE INDEX IF NOT EXISTS idx_alerts_created_at ON alerts(created_at);

-- 3. FORENSIC TRADE JOURNAL
CREATE TABLE IF NOT EXISTS trade_journal (
    signal_id UUID PRIMARY KEY,
    journal_timestamp TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    market_snapshot JSONB,
    ai_snapshot JSONB,
    structure_snapshot JSONB,
    feature_snapshot JSONB,
    risk_snapshot JSONB,
    narrative_snapshot JSONB,
    outcome_placeholder VARCHAR(50)
);

CREATE INDEX IF NOT EXISTS idx_trade_journal_timestamp ON trade_journal(journal_timestamp);
-- GIN indices for high-performance JSONB querying
CREATE INDEX IF NOT EXISTS idx_trade_journal_market_gin ON trade_journal USING GIN (market_snapshot);
CREATE INDEX IF NOT EXISTS idx_trade_journal_ai_gin ON trade_journal USING GIN (ai_snapshot);
