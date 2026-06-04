-- =============================================================================
-- BEYORA PHASE 4.5 — TRADE PLANNING & EXECUTION INTELLIGENCE LAYER
-- Database Schema
-- =============================================================================

-- 1. TRADE PLANS — multi-scenario execution strategies
CREATE TABLE IF NOT EXISTS sol_trade_plans (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    signal_id       UUID,
    created_at      TIMESTAMPTZ DEFAULT NOW(),
    symbol          VARCHAR(20)  NOT NULL DEFAULT 'SOLUSDT',
    direction       VARCHAR(10)  NOT NULL,
    -- Scenario A: Aggressive
    scenario_a_entry        NUMERIC,
    scenario_a_rr           NUMERIC,
    scenario_a_probability  NUMERIC,
    -- Scenario B: Retest (preferred)
    scenario_b_entry        NUMERIC,
    scenario_b_rr           NUMERIC,
    scenario_b_probability  NUMERIC,
    -- Scenario C: Deep pullback
    scenario_c_entry        NUMERIC,
    scenario_c_rr           NUMERIC,
    scenario_c_probability  NUMERIC,
    -- Chosen best scenario
    chosen_scenario         VARCHAR(5),
    chosen_entry            NUMERIC,
    chosen_rr               NUMERIC,
    stop_loss               NUMERIC,
    tp1                     NUMERIC,
    tp2                     NUMERIC,
    tp3                     NUMERIC,
    invalidation_reasons    JSONB,
    market_context          JSONB,
    status                  VARCHAR(30) DEFAULT 'ACTIVE'
);

CREATE INDEX IF NOT EXISTS idx_trade_plans_signal_id  ON sol_trade_plans(signal_id);
CREATE INDEX IF NOT EXISTS idx_trade_plans_created_at ON sol_trade_plans(created_at);
CREATE INDEX IF NOT EXISTS idx_trade_plans_status     ON sol_trade_plans(status);

-- 2. ENTRY ZONES — optimal entry levels computed from structure
CREATE TABLE IF NOT EXISTS sol_entry_zones (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    signal_id       UUID,
    created_at      TIMESTAMPTZ DEFAULT NOW(),
    entry_type      VARCHAR(30)  NOT NULL,   -- FVG_RETEST, OB_RETEST, SUPPORT_BOUNCE, etc.
    zone_low        NUMERIC      NOT NULL,
    zone_high       NUMERIC      NOT NULL,
    entry_quality   NUMERIC,                 -- 0-100 score
    grade           VARCHAR(3),              -- A+, A, B, C
    entry_style     VARCHAR(20),             -- AGGRESSIVE, RETEST, DEEP_PULLBACK
    confluence_reasons JSONB,
    is_active       BOOLEAN DEFAULT TRUE
);

CREATE INDEX IF NOT EXISTS idx_entry_zones_signal_id  ON sol_entry_zones(signal_id);
CREATE INDEX IF NOT EXISTS idx_entry_zones_is_active  ON sol_entry_zones(is_active);

-- 3. RETESTS — price revisit tracking and confirmation state
CREATE TABLE IF NOT EXISTS sol_retests (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    signal_id       UUID,
    entry_zone_id   UUID,
    created_at      TIMESTAMPTZ DEFAULT NOW(),
    retest_type     VARCHAR(30),   -- BOS_RETEST, FVG_RETEST, OB_RETEST, CHOCH_RETEST
    trigger_price   NUMERIC,
    zone_low        NUMERIC,
    zone_high       NUMERIC,
    volume_confirmed    BOOLEAN DEFAULT FALSE,
    oi_confirmed        BOOLEAN DEFAULT FALSE,
    cvd_confirmed       BOOLEAN DEFAULT FALSE,
    retest_quality  NUMERIC,
    status          VARCHAR(20) DEFAULT 'WAITING'  -- WAITING, READY, INVALIDATED
);

CREATE INDEX IF NOT EXISTS idx_retests_signal_id ON sol_retests(signal_id);
CREATE INDEX IF NOT EXISTS idx_retests_status    ON sol_retests(status);

-- 4. EXECUTION STATES — readiness lifecycle
CREATE TABLE IF NOT EXISTS sol_execution_states (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    signal_id       UUID         NOT NULL,
    created_at      TIMESTAMPTZ DEFAULT NOW(),
    updated_at      TIMESTAMPTZ DEFAULT NOW(),
    state           VARCHAR(40)  NOT NULL DEFAULT 'WAITING_FOR_RETEST',
    -- states: WAITING_FOR_RETEST | WAITING_FOR_CONFIRMATION | READY_TO_EXECUTE | INVALIDATED
    entry_zone_low  NUMERIC,
    entry_zone_high NUMERIC,
    current_price   NUMERIC,
    reasons         JSONB,
    alert_sent      BOOLEAN DEFAULT FALSE
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_exec_states_signal_id ON sol_execution_states(signal_id);
CREATE INDEX IF NOT EXISTS idx_exec_states_state           ON sol_execution_states(state);

-- 5. MARKET CONTEXT — multi-timeframe bias snapshot
CREATE TABLE IF NOT EXISTS sol_market_context (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    signal_id       UUID,
    captured_at     TIMESTAMPTZ DEFAULT NOW(),
    daily_bias      VARCHAR(20),
    h4_bias         VARCHAR(20),
    h1_bias         VARCHAR(20),
    m15_bias        VARCHAR(20),
    alignment       VARCHAR(30),  -- ALIGNED_BULLISH, ALIGNED_BEARISH, MIXED, NEUTRAL
    context_score   NUMERIC,
    narrative       TEXT
);

CREATE INDEX IF NOT EXISTS idx_market_context_signal_id   ON sol_market_context(signal_id);
CREATE INDEX IF NOT EXISTS idx_market_context_captured_at ON sol_market_context(captured_at);
