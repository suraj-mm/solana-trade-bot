-- ============================================================================
-- PHASE 1.2 — BEYORA PROFESSIONAL TRADER ARCHITECTURE SCHEMA
-- 14-Tier Intelligence Stack: Tiers 2-14 Foundation
-- ============================================================================
-- Run after schema_phase11.sql
-- Convention: All timestamps are Unix milliseconds (BIGINT)
-- ============================================================================

-- ── 1. sol_context_snapshot (Tier 2) ─────────────────────────────────────────
-- Multi-timeframe bias + session + BTC/dominance context

CREATE TABLE IF NOT EXISTS sol_context_snapshot (
    timestamp           BIGINT          NOT NULL,
    timeframe           VARCHAR(10)     NOT NULL DEFAULT '15m',

    -- Multi-Timeframe Bias Cascade
    daily_bias          VARCHAR(20),    -- BULLISH | BEARISH | NEUTRAL
    h4_bias             VARCHAR(20),
    h1_bias             VARCHAR(20),
    m15_bias            VARCHAR(20),
    m5_bias             VARCHAR(20),
    htf_governing_bias  VARCHAR(20),    -- The HTF bias that governs LTF
    bias_alignment      VARCHAR(20),    -- ALIGNED | MIXED | OPPOSED
    bias_strength       VARCHAR(20),    -- STRONG | MODERATE | WEAK

    -- Session Intelligence
    session_name        VARCHAR(30),    -- ASIA | LONDON | NEW_YORK | OVERLAP | OFF_HOURS
    session_phase       VARCHAR(30),    -- OPEN | MID | CLOSE | MANIPULATION_WINDOW
    session_bias        VARCHAR(20),    -- Expected direction for session
    manipulation_window BOOLEAN         NOT NULL DEFAULT FALSE,
    expansion_window    BOOLEAN         NOT NULL DEFAULT FALSE,
    session_pattern     VARCHAR(50),    -- e.g. LONDON_REVERSAL | NY_CONTINUATION

    -- BTC Correlation
    btc_correlation     FLOAT,          -- -1.0 to 1.0 (30-bar rolling)
    btc_divergence      BOOLEAN         NOT NULL DEFAULT FALSE,
    btc_divergence_type VARCHAR(30),    -- SOL_STRONGER | SOL_WEAKER | NONE
    btc_lead_lag        INTEGER,        -- bars SOL lags BTC (positive = SOL lags)

    -- Dominance
    btc_dominance       FLOAT,          -- BTC.D % 
    btc_d_trend         VARCHAR(20),    -- RISING | FALLING | FLAT
    usdt_dominance      FLOAT,          -- USDT.D %
    usdt_d_trend        VARCHAR(20),    -- RISING = risk-off | FALLING = risk-on
    dominance_signal    VARCHAR(30),    -- RISK_ON | RISK_OFF | NEUTRAL | ALTSEASON

    -- Composite Context Score
    context_score       FLOAT           NOT NULL DEFAULT 0.0,   -- 0-100
    context_grade       VARCHAR(5),     -- S | A | B | C | D
    context_alignment   VARCHAR(30),    -- FULLY_ALIGNED | MOSTLY_ALIGNED | CONFLICTED
    context_narrative   TEXT,

    created_at          TIMESTAMPTZ     NOT NULL DEFAULT NOW(),
    PRIMARY KEY (timestamp, timeframe)
);

CREATE INDEX IF NOT EXISTS idx_sol_context_ts ON sol_context_snapshot (timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_sol_context_bias ON sol_context_snapshot (htf_governing_bias, timeframe);
CREATE INDEX IF NOT EXISTS idx_sol_context_session ON sol_context_snapshot (session_name, manipulation_window);

COMMENT ON TABLE sol_context_snapshot IS
    'Tier 2: Multi-timeframe bias + session intelligence + BTC correlation + dominance. '
    'Context must be classified before structure or signal engines run.';


-- ── 2. sol_market_narrative (Tier 2.5) ───────────────────────────────────────
-- Human-readable market story: what, why, what next

CREATE TABLE IF NOT EXISTS sol_market_narrative (
    timestamp           BIGINT          NOT NULL,
    timeframe           VARCHAR(10)     NOT NULL DEFAULT '15m',

    -- Narrative Classification
    narrative_type      VARCHAR(40)     NOT NULL DEFAULT 'UNKNOWN',
    -- ACCUMULATION_NARRATIVE | EXPANSION_BULLISH | EXPANSION_BEARISH |
    -- DISTRIBUTION_NARRATIVE | MANIPULATION_BULLISH | MANIPULATION_BEARISH |
    -- CONSOLIDATION | UNKNOWN

    -- The Three Core Questions
    what_is_happening   TEXT,           -- "Price is building a cause in accumulation range"
    why_is_it_happening TEXT,           -- "Institutions absorbing supply at discount"
    what_is_likely_next TEXT,           -- "Expect expansion toward 162.00 liquidity pool"

    -- Narrative Confidence
    narrative_confidence FLOAT          NOT NULL DEFAULT 0.0,   -- 0-100
    narrative_strength  VARCHAR(20),    -- STRONG | MODERATE | WEAK

    -- Recommended Bias from Narrative
    recommended_bias    VARCHAR(20),    -- LONG | SHORT | NEUTRAL | WAIT
    recommended_action  VARCHAR(50),    -- "Wait for Spring retest" | "Enter on retest of OB" etc.

    -- Narrative Components Used
    phase_component     VARCHAR(30),    -- Phase that drove this narrative
    context_component   VARCHAR(30),    -- Context alignment
    structure_component VARCHAR(30),    -- Structure state
    liquidity_component VARCHAR(100),   -- Key liquidity levels referenced

    -- Full narrative text
    full_narrative      TEXT,

    created_at          TIMESTAMPTZ     NOT NULL DEFAULT NOW(),
    PRIMARY KEY (timestamp, timeframe)
);

CREATE INDEX IF NOT EXISTS idx_sol_narrative_ts ON sol_market_narrative (timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_sol_narrative_type ON sol_market_narrative (narrative_type, timeframe);

COMMENT ON TABLE sol_market_narrative IS
    'Tier 2.5: Market narrative engine output. '
    'Answers: what is happening, why, and what is likely next.';


-- ── 3. sol_orderflow_snapshot (Tier 5) ───────────────────────────────────────
-- Aggregated orderflow verdict: who is aggressive, trapped, absorbing

CREATE TABLE IF NOT EXISTS sol_orderflow_snapshot (
    timestamp           BIGINT          NOT NULL,
    timeframe           VARCHAR(10)     NOT NULL DEFAULT '15m',

    -- Primary Orderflow Verdict
    who_is_aggressive   VARCHAR(30)     NOT NULL DEFAULT 'CONTESTED',
    -- BUYERS | SELLERS | CONTESTED

    who_is_trapped      VARCHAR(30)     NOT NULL DEFAULT 'NONE',
    -- TRAPPED_LONGS | TRAPPED_SHORTS | BOTH | NONE

    who_is_absorbing    VARCHAR(40)     NOT NULL DEFAULT 'NONE',
    -- INSTITUTIONAL_BUYERS | INSTITUTIONAL_SELLERS | NONE

    -- CVD Analysis
    cvd_current         FLOAT,          -- Current CVD value
    cvd_slope           FLOAT,          -- Rate of change (positive = accelerating buying)
    cvd_divergence      BOOLEAN         NOT NULL DEFAULT FALSE,
    -- CVD direction diverges from price direction

    cvd_divergence_type VARCHAR(30),
    -- BEARISH_DIVERGENCE (price up CVD down) | BULLISH_DIVERGENCE | NONE

    -- Delta Analysis
    delta_current       FLOAT,          -- Single-bar buy vs sell delta
    delta_cumulative    FLOAT,          -- Rolling 10-bar delta
    delta_exhaustion    BOOLEAN         NOT NULL DEFAULT FALSE,
    -- Large delta but price not moving = exhaustion

    -- Absorption Detection
    absorption_detected BOOLEAN         NOT NULL DEFAULT FALSE,
    absorption_side     VARCHAR(20),    -- BUY_SIDE | SELL_SIDE
    absorption_strength FLOAT,          -- 0-100

    -- Iceberg Detection
    iceberg_detected    BOOLEAN         NOT NULL DEFAULT FALSE,
    iceberg_side        VARCHAR(20),    -- BUY_ICEBERG | SELL_ICEBERG

    -- Footprint Summary
    buying_pressure     FLOAT,          -- 0-100 normalized
    selling_pressure    FLOAT,          -- 0-100 normalized
    pressure_balance    FLOAT,          -- -100 (full sell) to +100 (full buy)

    -- Composite Orderflow Score
    orderflow_score     FLOAT           NOT NULL DEFAULT 0.0,   -- 0-100 bullish
    orderflow_signal    VARCHAR(30),    -- STRONG_BUY | BUY | NEUTRAL | SELL | STRONG_SELL

    created_at          TIMESTAMPTZ     NOT NULL DEFAULT NOW(),
    PRIMARY KEY (timestamp, timeframe)
);

CREATE INDEX IF NOT EXISTS idx_sol_orderflow_ts ON sol_orderflow_snapshot (timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_sol_orderflow_signal ON sol_orderflow_snapshot (orderflow_signal, timeframe);

COMMENT ON TABLE sol_orderflow_snapshot IS
    'Tier 5: Aggregated orderflow verdict from CVD + delta + absorption + iceberg. '
    'Identifies who is aggressive, who is trapped, who is absorbing.';


-- ── 4. sol_volume_profile (Tier 6) ───────────────────────────────────────────
-- Session and composite volume profile: POC, HVN, LVN, VAH, VAL

CREATE TABLE IF NOT EXISTS sol_volume_profile (
    timestamp           BIGINT          NOT NULL,
    timeframe           VARCHAR(10)     NOT NULL DEFAULT '15m',
    profile_type        VARCHAR(20)     NOT NULL DEFAULT 'SESSION',
    -- SESSION | COMPOSITE | WEEKLY | MONTHLY

    -- Value Area (standard 70%)
    poc                 FLOAT,          -- Point of Control (highest volume price)
    vah                 FLOAT,          -- Value Area High
    val                 FLOAT,          -- Value Area Low
    value_area_width    FLOAT,          -- VAH - VAL

    -- High Volume Nodes (price magnets)
    hvn_levels          TEXT,           -- JSON array of HVN prices
    -- e.g. [{"price": 155.5, "volume": 123456, "strength": 0.85}]

    -- Low Volume Nodes (fastest path gaps)
    lvn_levels          TEXT,           -- JSON array of LVN prices
    -- e.g. [{"price": 158.0, "volume": 1234, "gap_size": 2.1}]

    -- Current Price Context
    current_price       FLOAT,
    price_vs_poc        VARCHAR(20),    -- ABOVE_POC | AT_POC | BELOW_POC
    price_vs_va         VARCHAR(30),    -- IN_VALUE | ABOVE_VALUE | BELOW_VALUE

    -- Profile Metrics
    total_volume        FLOAT,
    profile_bars        INTEGER,        -- Number of bars used for profile
    profile_start_ts    BIGINT,         -- When the profile window starts

    -- Volume Acceptance/Rejection
    acceptance_above_poc BOOLEAN        NOT NULL DEFAULT FALSE,
    rejection_above_poc  BOOLEAN        NOT NULL DEFAULT FALSE,
    acceptance_below_poc BOOLEAN        NOT NULL DEFAULT FALSE,
    rejection_below_poc  BOOLEAN        NOT NULL DEFAULT FALSE,

    created_at          TIMESTAMPTZ     NOT NULL DEFAULT NOW(),
    PRIMARY KEY (timestamp, timeframe, profile_type)
);

CREATE INDEX IF NOT EXISTS idx_sol_vp_ts ON sol_volume_profile (timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_sol_vp_type ON sol_volume_profile (profile_type, timeframe);

COMMENT ON TABLE sol_volume_profile IS
    'Tier 6: Session and composite volume profiles. '
    'POC/VAH/VAL are price magnets. LVNs are gaps (fastest path). HVNs are magnets.';


-- ── 5. sol_liquidation_estimate (Tier 7) ─────────────────────────────────────
-- Estimated liquidation levels from OI + leverage + price

CREATE TABLE IF NOT EXISTS sol_liquidation_estimate (
    timestamp           BIGINT          NOT NULL,
    timeframe           VARCHAR(10)     NOT NULL DEFAULT '15m',

    -- Liquidation Cascade Levels
    long_liq_level_1    FLOAT,          -- 10x longs liquidated below this
    long_liq_level_2    FLOAT,          -- 5x longs liquidated below this
    long_liq_level_3    FLOAT,          -- 3x longs liquidated below this
    short_liq_level_1   FLOAT,          -- 10x shorts liquidated above this
    short_liq_level_2   FLOAT,          -- 5x shorts liquidated above this
    short_liq_level_3   FLOAT,          -- 3x shorts liquidated above this

    -- Liquidation Risk Assessment
    long_liq_risk       VARCHAR(20),    -- HIGH | MEDIUM | LOW
    short_liq_risk      VARCHAR(20),    -- HIGH | MEDIUM | LOW

    -- Nearest Liquidation Magnet
    nearest_liq_side    VARCHAR(10),    -- LONG | SHORT
    nearest_liq_price   FLOAT,
    nearest_liq_distance FLOAT,         -- % distance from current price

    -- Cascade Potential
    long_cascade_potential  FLOAT,      -- 0-100: probability of long cascade
    short_cascade_potential FLOAT,      -- 0-100: probability of short cascade

    -- Estimated OI at Risk
    estimated_oi_at_risk    FLOAT,      -- in USD
    estimated_liq_volume    FLOAT,      -- estimated forced liquidation volume

    -- Leverage Environment
    estimated_leverage_avg  FLOAT,
    leverage_stress_level   VARCHAR(20), -- HIGH | ELEVATED | NORMAL

    created_at          TIMESTAMPTZ     NOT NULL DEFAULT NOW(),
    PRIMARY KEY (timestamp, timeframe)
);

CREATE INDEX IF NOT EXISTS idx_sol_liq_ts ON sol_liquidation_estimate (timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_sol_liq_risk ON sol_liquidation_estimate (long_liq_risk, short_liq_risk);

COMMENT ON TABLE sol_liquidation_estimate IS
    'Tier 7: Estimated liquidation levels from OI + leverage + price. '
    'Liquidation cascades are reliable directional catalysts.';


-- ── 6. sol_trade_plan (Tier 9) ───────────────────────────────────────────────
-- FROZEN trade plans: Aggressive, Balanced, Conservative
-- Once locked, entry/SL/TP NEVER change until trade closes or invalidates

CREATE TABLE IF NOT EXISTS sol_trade_plan (
    id                  BIGSERIAL       PRIMARY KEY,
    timestamp           BIGINT          NOT NULL,   -- bar when plan was created
    timeframe           VARCHAR(10)     NOT NULL DEFAULT '15m',
    signal_id           VARCHAR(64),    -- FK to the signal this plan belongs to

    -- Plan Type
    plan_type           VARCHAR(20)     NOT NULL,
    -- AGGRESSIVE | BALANCED | CONSERVATIVE

    -- Direction
    direction           VARCHAR(10)     NOT NULL,
    -- LONG | SHORT

    -- FROZEN Entry / Stop / Targets
    entry_price         FLOAT           NOT NULL,
    entry_type          VARCHAR(20)     NOT NULL,
    -- LIMIT | MARKET | STOP_LIMIT

    stop_loss           FLOAT           NOT NULL,
    stop_basis          VARCHAR(40),
    -- ATR_BELOW_WICK | BELOW_STRUCTURE | BELOW_SWING | ABOVE_OB

    tp1                 FLOAT           NOT NULL,
    tp1_basis           VARCHAR(50),    -- What defines TP1 (e.g. nearest_liquidity_pool)
    tp2                 FLOAT,
    tp2_basis           VARCHAR(50),
    tp3                 FLOAT,
    tp3_basis           VARCHAR(50),

    -- Risk/Reward
    risk_reward_tp1     FLOAT,          -- R:R to TP1
    risk_reward_tp2     FLOAT,
    risk_reward_tp3     FLOAT,
    risk_amount_pct     FLOAT,          -- % account at risk

    -- Retest Context
    retest_required     BOOLEAN         NOT NULL DEFAULT FALSE,
    retest_level        FLOAT,
    retest_quality      VARCHAR(20),    -- HIGH | MEDIUM | LOW

    -- Plan Confidence
    plan_confidence     FLOAT,          -- 0-100
    plan_grade          VARCHAR(5),     -- S | A | B | C

    -- Invalidation
    invalidation_price  FLOAT,          -- Plan is dead if price crosses this
    invalidation_reason TEXT,

    -- LOCK STATE (once locked, no modifications allowed)
    is_locked           BOOLEAN         NOT NULL DEFAULT FALSE,
    locked_at           TIMESTAMPTZ,    -- Timestamp when plan was frozen
    plan_status         VARCHAR(20)     NOT NULL DEFAULT 'PENDING',
    -- PENDING | ACTIVE | TRIGGERED | CLOSED_WIN | CLOSED_LOSS | INVALIDATED

    created_at          TIMESTAMPTZ     NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ     NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_sol_trade_plan_ts ON sol_trade_plan (timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_sol_trade_plan_signal ON sol_trade_plan (signal_id, plan_type);
CREATE INDEX IF NOT EXISTS idx_sol_trade_plan_status ON sol_trade_plan (plan_status, direction);

COMMENT ON TABLE sol_trade_plan IS
    'Tier 9: FROZEN trade plans. '
    'Once is_locked=TRUE, entry/stop/targets cannot be modified. '
    'Three plan types per signal: AGGRESSIVE, BALANCED, CONSERVATIVE.';


-- ── 7. sol_confluence_score (Tier 10) ────────────────────────────────────────
-- Master confluence engine output: combining all 9 tiers

CREATE TABLE IF NOT EXISTS sol_confluence_score (
    timestamp           BIGINT          NOT NULL,
    timeframe           VARCHAR(10)     NOT NULL DEFAULT '15m',

    -- Direction being scored
    direction           VARCHAR(10)     NOT NULL DEFAULT 'LONG',

    -- Component Scores (each 0-100)
    phase_score         FLOAT           NOT NULL DEFAULT 0.0,
    context_score       FLOAT           NOT NULL DEFAULT 0.0,
    narrative_score     FLOAT           NOT NULL DEFAULT 0.0,
    structure_score     FLOAT           NOT NULL DEFAULT 0.0,
    liquidity_score     FLOAT           NOT NULL DEFAULT 0.0,
    orderflow_score     FLOAT           NOT NULL DEFAULT 0.0,
    volume_score        FLOAT           NOT NULL DEFAULT 0.0,
    derivatives_score   FLOAT           NOT NULL DEFAULT 0.0,
    smc_score           FLOAT           NOT NULL DEFAULT 0.0,

    -- Composite Output
    confluence_score    FLOAT           NOT NULL DEFAULT 0.0,   -- 0-100 weighted
    setup_quality       VARCHAR(5),     -- S | A | B | C | D | F
    trade_verdict       VARCHAR(30)     NOT NULL DEFAULT 'NO_TRADE',
    -- STRONG_LONG | LONG | WAIT_LONG | STRONG_SHORT | SHORT | WAIT_SHORT |
    -- NO_TRADE | WAIT_FOR_RETEST

    -- Verdict Confidence
    verdict_confidence  FLOAT           NOT NULL DEFAULT 0.0,
    verdict_basis       TEXT,           -- Human-readable explanation

    -- Weakest and strongest components
    strongest_tier      VARCHAR(30),
    weakest_tier        VARCHAR(30),
    blocking_tier       VARCHAR(30),    -- If any tier is blocking the trade

    created_at          TIMESTAMPTZ     NOT NULL DEFAULT NOW(),
    PRIMARY KEY (timestamp, timeframe, direction)
);

CREATE INDEX IF NOT EXISTS idx_sol_conf_ts ON sol_confluence_score (timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_sol_conf_verdict ON sol_confluence_score (trade_verdict, timeframe);
CREATE INDEX IF NOT EXISTS idx_sol_conf_quality ON sol_confluence_score (setup_quality, direction);

COMMENT ON TABLE sol_confluence_score IS
    'Tier 10: Master confluence score combining all 9 intelligence tiers. '
    'Only setups with confluence_score >= 70 and setup_quality >= B are tradeable.';


-- ── 8. sol_setup_dna (Tier 11) ───────────────────────────────────────────────
-- Setup fingerprints for statistical similarity search

CREATE TABLE IF NOT EXISTS sol_setup_dna (
    id                  BIGSERIAL       PRIMARY KEY,
    timestamp           BIGINT          NOT NULL,
    timeframe           VARCHAR(10)     NOT NULL DEFAULT '15m',

    -- Setup Classification
    setup_type          VARCHAR(50),    -- e.g. SPRING_RETEST_LONG | UTAD_SHORT
    direction           VARCHAR(10),
    phase_at_entry      VARCHAR(30),
    session_at_entry    VARCHAR(30),

    -- Feature Vector (40 normalized features, stored as JSON array)
    feature_vector      TEXT            NOT NULL,
    -- JSON array [0.85, 0.3, 0.72, ...] all values 0.0-1.0

    -- Feature Names (matching indices)
    feature_names       TEXT,
    -- JSON: ["phase_confidence", "context_score", "rvol", ...]

    -- Outcome (filled after trade closes)
    outcome             VARCHAR(20),    -- WIN | LOSS | BREAKEVEN | PENDING
    outcome_rr          FLOAT,          -- Actual R:R achieved
    outcome_bars        INTEGER,        -- Bars to close

    -- Entry/Exit
    entry_price         FLOAT,
    exit_price          FLOAT,
    max_adverse         FLOAT,          -- Maximum adverse excursion (MAE)
    max_favorable       FLOAT,          -- Maximum favorable excursion (MFE)

    created_at          TIMESTAMPTZ     NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_sol_dna_ts ON sol_setup_dna (timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_sol_dna_type ON sol_setup_dna (setup_type, direction);
CREATE INDEX IF NOT EXISTS idx_sol_dna_outcome ON sol_setup_dna (outcome, direction);
CREATE INDEX IF NOT EXISTS idx_sol_dna_phase ON sol_setup_dna (phase_at_entry);

COMMENT ON TABLE sol_setup_dna IS
    'Tier 11: Setup DNA fingerprints for similarity search. '
    '40-feature vector encodes every setup state. '
    'Cosine similarity against historical DNAs gives statistical edge assessment.';


-- ── 9. sol_statistical_profile (Tier 11) ─────────────────────────────────────
-- Rolling expectancy and win rate by setup type

CREATE TABLE IF NOT EXISTS sol_statistical_profile (
    id                  BIGSERIAL       PRIMARY KEY,
    setup_type          VARCHAR(50)     NOT NULL,
    direction           VARCHAR(10)     NOT NULL,
    phase               VARCHAR(30),    -- Market phase filter
    session             VARCHAR(30),    -- Session filter

    -- Sample Stats
    total_setups        INTEGER         NOT NULL DEFAULT 0,
    win_count           INTEGER         NOT NULL DEFAULT 0,
    loss_count          INTEGER         NOT NULL DEFAULT 0,

    -- Win Rate
    win_rate            FLOAT,          -- 0.0-1.0
    win_rate_confidence FLOAT,          -- Statistical confidence (z-score or CI width)

    -- R:R Statistics
    avg_win_rr          FLOAT,
    avg_loss_rr         FLOAT,
    avg_outcome_rr      FLOAT,

    -- Expectancy
    expectancy          FLOAT,          -- win_rate * avg_win - (1-win_rate) * avg_loss
    profit_factor       FLOAT,          -- total wins / total losses (absolute)
    recovery_factor     FLOAT,

    -- Drawdown
    max_consecutive_loss INTEGER,
    max_drawdown_rr     FLOAT,

    -- Recency Weighting
    recent_20_win_rate  FLOAT,          -- Last 20 trades win rate
    recent_20_expectancy FLOAT,

    last_updated        TIMESTAMPTZ     NOT NULL DEFAULT NOW(),
    UNIQUE (setup_type, direction, phase, session)
);

CREATE INDEX IF NOT EXISTS idx_sol_stat_type ON sol_statistical_profile (setup_type, direction);
CREATE INDEX IF NOT EXISTS idx_sol_stat_expectancy ON sol_statistical_profile (expectancy DESC);

COMMENT ON TABLE sol_statistical_profile IS
    'Tier 11: Rolling statistical profile per setup type. '
    'Win rate, expectancy, profit factor. Updated every time a trade closes.';


-- ── 10. sol_ai_rank (Tier 12) ────────────────────────────────────────────────
-- AI opportunity ranking score

CREATE TABLE IF NOT EXISTS sol_ai_rank (
    timestamp           BIGINT          NOT NULL,
    timeframe           VARCHAR(10)     NOT NULL DEFAULT '15m',
    direction           VARCHAR(10)     NOT NULL DEFAULT 'LONG',

    -- AI Rank (0-100)
    ai_rank_score       FLOAT           NOT NULL DEFAULT 0.0,
    ai_rank_tier        VARCHAR(10),    -- S | A | B | C | D
    ai_confidence       FLOAT,          -- Model confidence in the ranking

    -- Feature Importance (top 5 features driving the rank)
    top_feature_1       VARCHAR(50),
    top_feature_1_value FLOAT,
    top_feature_2       VARCHAR(50),
    top_feature_2_value FLOAT,
    top_feature_3       VARCHAR(50),
    top_feature_3_value FLOAT,

    -- Model Info
    model_version       VARCHAR(20)     NOT NULL DEFAULT 'rule_v1',
    model_type          VARCHAR(30)     NOT NULL DEFAULT 'WEIGHTED_RULES',
    -- WEIGHTED_RULES | XGBOOST | LIGHTGBM | ENSEMBLE

    -- Calibration
    calibrated_probability FLOAT,       -- After Platt scaling / isotonic
    drift_score         FLOAT,          -- Higher = model may be stale

    -- Recommendation
    ai_verdict          VARCHAR(30),    -- STRONG_OPPORTUNITY | OPPORTUNITY | MARGINAL | AVOID
    ai_reasoning        TEXT,

    created_at          TIMESTAMPTZ     NOT NULL DEFAULT NOW(),
    PRIMARY KEY (timestamp, timeframe, direction)
);

CREATE INDEX IF NOT EXISTS idx_sol_ai_ts ON sol_ai_rank (timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_sol_ai_rank ON sol_ai_rank (ai_rank_score DESC, timeframe);
CREATE INDEX IF NOT EXISTS idx_sol_ai_verdict ON sol_ai_rank (ai_verdict, direction);

COMMENT ON TABLE sol_ai_rank IS
    'Tier 12: AI opportunity ranking. '
    'AI ranks opportunities, never creates them. '
    'Only setups that pass all upstream gates reach the AI ranker.';


-- ── 11. sol_execution_state (Tier 13) ────────────────────────────────────────
-- Execution FSM state per signal

CREATE TABLE IF NOT EXISTS sol_execution_state (
    id                  BIGSERIAL       PRIMARY KEY,
    signal_id           VARCHAR(64)     NOT NULL UNIQUE,
    timestamp           BIGINT          NOT NULL,
    timeframe           VARCHAR(10)     NOT NULL DEFAULT '15m',

    -- FSM State
    state               VARCHAR(30)     NOT NULL DEFAULT 'SCANNING',
    -- SCANNING | CANDIDATE | PLANNING | WAITING_RETEST | ARMED |
    -- LIVE | PARTIAL_CLOSE | CLOSED | INVALIDATED

    -- State Timestamps
    scanning_at         TIMESTAMPTZ,
    candidate_at        TIMESTAMPTZ,
    planning_at         TIMESTAMPTZ,
    armed_at            TIMESTAMPTZ,    -- When plan was frozen and we went live
    triggered_at        TIMESTAMPTZ,    -- When entry was hit
    closed_at           TIMESTAMPTZ,
    invalidated_at      TIMESTAMPTZ,

    -- Signal Summary
    direction           VARCHAR(10),
    confluence_score    FLOAT,
    ai_rank_score       FLOAT,
    plan_type_selected  VARCHAR(20),    -- Which plan was used: AGGRESSIVE/BALANCED/CONSERVATIVE
    trade_plan_id       BIGINT,         -- FK to sol_trade_plan

    -- Outcome
    outcome             VARCHAR(20),    -- WIN | LOSS | BREAKEVEN | PENDING
    outcome_rr          FLOAT,
    invalidation_reason TEXT,

    -- State Machine Metadata
    state_transitions   TEXT,           -- JSON array of {state, timestamp} transitions
    last_state          VARCHAR(30),
    state_duration_bars INTEGER,        -- How many bars in current state

    created_at          TIMESTAMPTZ     NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ     NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_sol_exec_signal ON sol_execution_state (signal_id);
CREATE INDEX IF NOT EXISTS idx_sol_exec_state ON sol_execution_state (state, direction);
CREATE INDEX IF NOT EXISTS idx_sol_exec_ts ON sol_execution_state (timestamp DESC);

COMMENT ON TABLE sol_execution_state IS
    'Tier 13: Execution FSM. '
    'Tracks signal lifecycle from SCANNING through LIVE to CLOSED. '
    'Only ARMED signals issue trade recommendations.';


-- ── 12. sol_engine_health (Tier 14) ──────────────────────────────────────────
-- Engine heartbeat and health monitoring

CREATE TABLE IF NOT EXISTS sol_engine_health (
    id                  BIGSERIAL       PRIMARY KEY,
    engine_name         VARCHAR(60)     NOT NULL,
    tier                INTEGER         NOT NULL,   -- Which tier this engine belongs to

    -- Heartbeat
    last_heartbeat      TIMESTAMPTZ     NOT NULL DEFAULT NOW(),
    last_processed_ts   BIGINT,         -- Last bar timestamp processed
    processing_lag_ms   INTEGER,        -- ms between bar close and engine completion
    bars_processed      INTEGER         NOT NULL DEFAULT 0,

    -- Health Status
    health_status       VARCHAR(20)     NOT NULL DEFAULT 'HEALTHY',
    -- HEALTHY | DEGRADED | STALE | DEAD | INITIALIZING

    -- Error Tracking
    error_count         INTEGER         NOT NULL DEFAULT 0,
    last_error          TEXT,
    last_error_at       TIMESTAMPTZ,
    consecutive_errors  INTEGER         NOT NULL DEFAULT 0,

    -- Performance
    avg_processing_ms   FLOAT,
    max_processing_ms   FLOAT,

    UNIQUE (engine_name)
);

CREATE INDEX IF NOT EXISTS idx_sol_health_tier ON sol_engine_health (tier, health_status);
CREATE INDEX IF NOT EXISTS idx_sol_health_name ON sol_engine_health (engine_name);

COMMENT ON TABLE sol_engine_health IS
    'Tier 14: Engine health monitoring. '
    'One row per engine. Updated after every successful processing cycle. '
    'STALE = engine hasnt processed in > 2x expected interval.';
