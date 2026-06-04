-- ============================================================================
-- BEYORA Frontier Expansion v2.0 — Sweep Intelligence Schema
-- ============================================================================
-- Run this ONCE to create the sol_sweep_intelligence table.
-- This is ADDITIVE — no existing tables are modified.
--
-- Produced by: intelligence/sweep_intelligence/sweep_intelligence_engine.py
-- Consumed by: Confluence (Tier 10), AI Ranker (Tier 12), API, Frontend
-- ============================================================================

CREATE TABLE IF NOT EXISTS sol_sweep_intelligence (
    -- Identity (composite PK = one record per sweep per timeframe)
    timestamp               BIGINT          NOT NULL,
    timeframe               VARCHAR(10)     NOT NULL,

    -- Raw sweep type (from existing sol_liquidity_sweep)
    sweep_type              VARCHAR(30),     -- BULLISH_SWEEP | BEARISH_SWEEP

    -- Classification
    sweep_class             VARCHAR(20),     -- WEAK|MODERATE|STRONG|ELITE|ENGINEERED
    sweep_intent            VARCHAR(40),     -- STOP_HUNT|LIQUIDITY_COLLECTION|POSITION_BUILD|etc.
    intent_confidence       FLOAT,           -- 0-100

    -- Acceptance
    acceptance_state        VARCHAR(20),     -- ACCEPTED|REJECTED|PARTIAL|UNKNOWN
    acceptance_score        FLOAT,           -- 0-100

    -- Quality (composite 0-100)
    sweep_quality_score     FLOAT,           -- 0-100 overall quality

    -- Psychology
    trap_type               VARCHAR(30),     -- TRAPPED_LONGS|TRAPPED_SHORTS|LATE_BUYERS|LATE_SELLERS|NONE
    trap_severity           VARCHAR(20),     -- SEVERE|MODERATE|MILD|NONE
    psychological_pressure  FLOAT,           -- 0-100

    -- Counter-Thesis (Self-Critic)
    counter_thesis          VARCHAR(500),    -- plain English reason it might fail
    failure_probability     FLOAT,           -- 0-1
    confidence_reduction    FLOAT,           -- points subtracted from confluence score

    -- Decision
    decision_impact         VARCHAR(30),     -- STRONG_LONG|STRONG_SHORT|WAIT_RETEST|NO_TRADE|NEUTRAL|INVALIDATED
    sweep_confidence        FLOAT,           -- 0-100 overall confidence
    narrative_summary       VARCHAR(300),    -- one-sentence plain English

    created_at              TIMESTAMP WITH TIME ZONE DEFAULT NOW(),

    PRIMARY KEY (timestamp, timeframe)
);

-- Index for time-series queries
CREATE INDEX IF NOT EXISTS idx_sweep_intel_ts
    ON sol_sweep_intelligence (timestamp DESC);

-- Index for filtering by decision impact
CREATE INDEX IF NOT EXISTS idx_sweep_intel_decision
    ON sol_sweep_intelligence (decision_impact, timeframe);

-- Index for sweep class filtering
CREATE INDEX IF NOT EXISTS idx_sweep_intel_class
    ON sol_sweep_intelligence (sweep_class, timeframe);

COMMENT ON TABLE sol_sweep_intelligence IS
    'Tier 4.5: Sweep intelligence — interpretation layer on top of raw sweep detection. '
    'Does NOT replace sol_liquidity_sweep. Additive interpretation only.';
