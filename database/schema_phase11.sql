-- ============================================================================
-- PHASE 1.1 — MARKET PHASE INTELLIGENCE SCHEMA
-- BEYORA Intelligence Stack: Tier 1 Foundation
-- ============================================================================
-- Run after schema_phase45.sql
-- Convention: All timestamps are Unix milliseconds (BIGINT)
-- ============================================================================

-- ── 1. sol_market_phase ──────────────────────────────────────────────────────
-- Master phase classification table.
-- One record per (timestamp, timeframe) pair.
-- 15m is primary timeframe. 1h and 4h also stored for HTF governance.

CREATE TABLE IF NOT EXISTS sol_market_phase (
    timestamp           BIGINT          NOT NULL,
    timeframe           VARCHAR(10)     NOT NULL,

    -- Phase Classification (Wyckoff + AMT canonical)
    phase               VARCHAR(30)     NOT NULL DEFAULT 'UNKNOWN',
    -- ACCUMULATION | MANIPULATION | EXPANSION | DISTRIBUTION |
    -- RE_ACCUMULATION | RE_DISTRIBUTION | UNKNOWN

    phase_confidence    FLOAT           NOT NULL DEFAULT 0.0,
    -- 0–100: how confident the engine is in this phase classification

    phase_strength      VARCHAR(20)     NOT NULL DEFAULT 'WEAK',
    -- WEAK | MODERATE | STRONG | EXTREME

    phase_duration_bars INTEGER         NOT NULL DEFAULT 0,
    -- Number of bars the current phase has been active

    sub_phase           VARCHAR(40),
    -- Wyckoff sub-phase detail:
    -- SPRING | TEST | SIGN_OF_STRENGTH | LAST_POINT_OF_SUPPORT |
    -- UPTHRUST | SIGN_OF_WEAKNESS | LAST_POINT_OF_SUPPLY | NONE

    -- Operator Bias
    operator_bias       VARCHAR(20)     NOT NULL DEFAULT 'NEUTRAL',
    -- ACCUMULATING | DISTRIBUTING | NEUTRAL

    -- Manipulation State
    manipulation_detected   BOOLEAN     NOT NULL DEFAULT FALSE,
    manipulation_type       VARCHAR(20),
    -- BULLISH | BEARISH | NULL

    -- Probability Metrics
    expansion_probability   FLOAT       NOT NULL DEFAULT 0.0,
    -- 0–1: probability of imminent expansion from current phase

    -- Price Range (where the current phase is operating)
    range_high          FLOAT,
    range_low           FLOAT,

    -- AMT Volume Profile Fields (supporting evidence)
    poc                 FLOAT,      -- Point of Control (highest volume price)
    vah                 FLOAT,      -- Value Area High
    val                 FLOAT,      -- Value Area Low
    price_in_value_area BOOLEAN     NOT NULL DEFAULT FALSE,

    -- Human-readable explanation
    narrative           TEXT,

    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    PRIMARY KEY (timestamp, timeframe)
);

CREATE INDEX IF NOT EXISTS idx_sol_market_phase_ts
    ON sol_market_phase (timestamp DESC);

CREATE INDEX IF NOT EXISTS idx_sol_market_phase_phase
    ON sol_market_phase (phase, timeframe);

CREATE INDEX IF NOT EXISTS idx_sol_market_phase_operator
    ON sol_market_phase (operator_bias, timeframe);

COMMENT ON TABLE sol_market_phase IS
    'Tier 1: Master market phase classification. '
    'Governs all downstream engine scoring. '
    '15m primary, 1h/4h for HTF governance.';


-- ── 2. sol_accumulation ───────────────────────────────────────────────────────
-- Wyckoff accumulation schematic detection.
-- Detailed sub-event tracking for institutional buying phases.

CREATE TABLE IF NOT EXISTS sol_accumulation (
    timestamp               BIGINT      NOT NULL,
    timeframe               VARCHAR(10) NOT NULL,

    -- Composite Score
    accumulation_score          FLOAT   NOT NULL DEFAULT 0.0,
    -- 0–100: strength of accumulation evidence

    institutional_probability   FLOAT   NOT NULL DEFAULT 0.0,
    -- 0–1: probability this is genuine institutional accumulation

    -- Wyckoff Sub-Phase (A through E)
    wyckoff_phase           VARCHAR(5),
    -- A: Initial Stopping | B: Building Cause |
    -- C: Test (Spring) | D: Mark Up Begins | E: Trending

    -- Range Definition
    range_high              FLOAT,
    range_low               FLOAT,
    range_width_atr         FLOAT,
    -- range width expressed in ATR units (normalized)

    -- Wyckoff Event Flags
    ps_detected             BOOLEAN NOT NULL DEFAULT FALSE,
    -- Preliminary Support: initial demand showing up

    sc_detected             BOOLEAN NOT NULL DEFAULT FALSE,
    -- Selling Climax: panic low, volume spike, reversal

    ar_detected             BOOLEAN NOT NULL DEFAULT FALSE,
    -- Automatic Rally: bounce from SC low

    st_detected             BOOLEAN NOT NULL DEFAULT FALSE,
    -- Secondary Test: retest of SC area on lower volume

    spring_detected         BOOLEAN NOT NULL DEFAULT FALSE,
    -- Spring: fake breakdown below range low, quick reversal

    spring_level            FLOAT,
    -- Exact price of the spring low

    sos_detected            BOOLEAN NOT NULL DEFAULT FALSE,
    -- Sign of Strength: strong move up after spring

    lps_detected            BOOLEAN NOT NULL DEFAULT FALSE,
    -- Last Point of Support: final pullback before markup

    -- Orderflow Evidence
    absorption_detected     BOOLEAN NOT NULL DEFAULT FALSE,
    -- Large sell orders being absorbed without price dropping

    volume_compression      BOOLEAN NOT NULL DEFAULT FALSE,
    -- Volume compressing during range (institutional patience)

    cvd_stability           FLOAT,
    -- CVD flatness score during range (higher = more stable = more absorption)

    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    PRIMARY KEY (timestamp, timeframe)
);

CREATE INDEX IF NOT EXISTS idx_sol_accumulation_ts
    ON sol_accumulation (timestamp DESC);

CREATE INDEX IF NOT EXISTS idx_sol_accumulation_spring
    ON sol_accumulation (spring_detected, timeframe);

COMMENT ON TABLE sol_accumulation IS
    'Wyckoff accumulation schematic detection. '
    'Tracks institutional accumulation events (PS, SC, AR, ST, Spring, SoS, LPS).';


-- ── 3. sol_distribution ───────────────────────────────────────────────────────
-- Wyckoff distribution schematic detection.

CREATE TABLE IF NOT EXISTS sol_distribution (
    timestamp               BIGINT      NOT NULL,
    timeframe               VARCHAR(10) NOT NULL,

    -- Composite Score
    distribution_score          FLOAT   NOT NULL DEFAULT 0.0,
    distribution_probability    FLOAT   NOT NULL DEFAULT 0.0,

    -- Wyckoff Sub-Phase
    wyckoff_phase           VARCHAR(5),

    -- Range Definition
    range_high              FLOAT,
    range_low               FLOAT,
    range_width_atr         FLOAT,

    -- Wyckoff Event Flags
    psy_detected            BOOLEAN NOT NULL DEFAULT FALSE,
    -- Preliminary Supply: initial selling showing up

    bc_detected             BOOLEAN NOT NULL DEFAULT FALSE,
    -- Buying Climax: euphoric high, volume spike, reversal

    ar_dist_detected        BOOLEAN NOT NULL DEFAULT FALSE,
    -- Automatic Reaction: drop from BC high

    st_dist_detected        BOOLEAN NOT NULL DEFAULT FALSE,
    -- Secondary Test: rally back toward BC area, less volume

    ut_detected             BOOLEAN NOT NULL DEFAULT FALSE,
    -- Upthrust: fake breakout above range high

    ut_level                FLOAT,

    utad_detected           BOOLEAN NOT NULL DEFAULT FALSE,
    -- Upthrust After Distribution: last fake breakout

    sow_dist_detected       BOOLEAN NOT NULL DEFAULT FALSE,
    -- Sign of Weakness: move down through range, high volume

    lpsy_detected           BOOLEAN NOT NULL DEFAULT FALSE,
    -- Last Point of Supply: weak rally before markdown

    -- Trap Flags
    buyer_trap_detected     BOOLEAN NOT NULL DEFAULT FALSE,
    supply_absorption       BOOLEAN NOT NULL DEFAULT FALSE,

    -- Orderflow
    cvd_divergence          FLOAT,
    -- CVD declining while price holding highs

    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    PRIMARY KEY (timestamp, timeframe)
);

CREATE INDEX IF NOT EXISTS idx_sol_distribution_ts
    ON sol_distribution (timestamp DESC);

CREATE INDEX IF NOT EXISTS idx_sol_distribution_ut
    ON sol_distribution (ut_detected, timeframe);

COMMENT ON TABLE sol_distribution IS
    'Wyckoff distribution schematic detection. '
    'Tracks smart money exit events (PSY, BC, UT, UTAD, SoW, LPSY).';


-- ── 4. sol_manipulation ───────────────────────────────────────────────────────
-- Engineered price moves: stop hunts, false breaks, inducement detection.

CREATE TABLE IF NOT EXISTS sol_manipulation (
    timestamp               BIGINT      NOT NULL,
    timeframe               VARCHAR(10) NOT NULL,

    -- Classification
    manipulation_score          FLOAT   NOT NULL DEFAULT 0.0,
    manipulation_probability    FLOAT   NOT NULL DEFAULT 0.0,
    manipulation_type           VARCHAR(20) NOT NULL DEFAULT 'NONE',
    -- BULLISH | BEARISH | NONE

    -- Hunt Details
    inducement_detected     BOOLEAN NOT NULL DEFAULT FALSE,
    inducement_high         FLOAT,
    -- Price level that was hunted (equal highs / prior swing high)

    inducement_low          FLOAT,
    -- Price level that was hunted (equal lows / prior swing low)

    inducement_level        FLOAT,
    -- The specific level being engineered toward

    -- Stop Hunt Details
    hunt_complete           BOOLEAN NOT NULL DEFAULT FALSE,
    -- Did price return inside range after the sweep?

    hunt_candle_timestamp   BIGINT,
    -- Timestamp of the candle that triggered the hunt

    sweep_volume_spike      BOOLEAN NOT NULL DEFAULT FALSE,
    -- Was there a volume spike on the sweep candle?

    cvd_reversal            BOOLEAN NOT NULL DEFAULT FALSE,
    -- Did CVD reverse immediately after the sweep?

    -- False Break Details
    false_breakout          BOOLEAN NOT NULL DEFAULT FALSE,
    false_breakdown         BOOLEAN NOT NULL DEFAULT FALSE,
    breakout_level          FLOAT,
    reentry_bars            INTEGER,
    -- How many bars did it take to re-enter the range?

    -- Reversal Signal
    reversal_confirmed      BOOLEAN NOT NULL DEFAULT FALSE,
    reversal_direction      VARCHAR(10),
    -- BULLISH | BEARISH

    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    PRIMARY KEY (timestamp, timeframe)
);

CREATE INDEX IF NOT EXISTS idx_sol_manipulation_ts
    ON sol_manipulation (timestamp DESC);

CREATE INDEX IF NOT EXISTS idx_sol_manipulation_type
    ON sol_manipulation (manipulation_type, hunt_complete, timeframe);

COMMENT ON TABLE sol_manipulation IS
    'Engineered price moves: stop hunts, false breakouts, inducement. '
    'Critical for pre-expansion identification.';


-- ── 5. sol_composite_operator ─────────────────────────────────────────────────
-- Institutional intent estimator. Combines all tier inputs.

CREATE TABLE IF NOT EXISTS sol_composite_operator (
    timestamp               BIGINT      NOT NULL,
    timeframe               VARCHAR(10) NOT NULL,

    -- Primary Output
    composite_bias          VARCHAR(20) NOT NULL DEFAULT 'NEUTRAL',
    -- ACCUMULATING | DISTRIBUTING | NEUTRAL

    bias_confidence         FLOAT       NOT NULL DEFAULT 0.0,
    -- 0–100: confidence in the composite bias

    dominant_timeframe      VARCHAR(10),
    -- Which timeframe is driving the bias

    -- Open Interest Classification
    oi_classification       VARCHAR(30),
    -- NEW_LONGS | NEW_SHORTS | LONG_COVERING | SHORT_COVERING |
    -- OVERCROWDED_LONGS | OVERCROWDED_SHORTS | NEUTRAL

    oi_delta                FLOAT,
    oi_delta_pct            FLOAT,

    -- Funding Analysis
    funding_signal          VARCHAR(20),
    -- BULLISH_PRESSURE | BEARISH_PRESSURE | NEUTRAL | SQUEEZE_RISK

    funding_rate            FLOAT,

    -- Volume Analysis
    volume_confirmation     BOOLEAN NOT NULL DEFAULT FALSE,
    rvol                    FLOAT,

    -- Orderflow Alignment
    cvd_alignment           VARCHAR(20),
    -- ALIGNED_BULL | ALIGNED_BEAR | DIVERGING | FLAT

    -- Phase Input (what phase was active when this was computed)
    phase_input             VARCHAR(30),

    -- Component Scores
    accumulation_score_in   FLOAT,
    distribution_score_in   FLOAT,
    manipulation_score_in   FLOAT,

    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    PRIMARY KEY (timestamp, timeframe)
);

CREATE INDEX IF NOT EXISTS idx_sol_composite_operator_ts
    ON sol_composite_operator (timestamp DESC);

CREATE INDEX IF NOT EXISTS idx_sol_composite_operator_bias
    ON sol_composite_operator (composite_bias, timeframe);

COMMENT ON TABLE sol_composite_operator IS
    'Institutional intent estimator. '
    'Synthesizes Phase, OI, Funding, CVD, Volume into a single operator bias.';


-- ── Extend sol_signal_context with phase columns ─────────────────────────────
-- Backward-compatible additions. All columns nullable.

ALTER TABLE sol_signal_context
    ADD COLUMN IF NOT EXISTS market_phase          VARCHAR(30),
    ADD COLUMN IF NOT EXISTS phase_confidence      FLOAT,
    ADD COLUMN IF NOT EXISTS phase_strength        VARCHAR(20),
    ADD COLUMN IF NOT EXISTS sub_phase             VARCHAR(40),
    ADD COLUMN IF NOT EXISTS accumulation_score    FLOAT,
    ADD COLUMN IF NOT EXISTS distribution_score    FLOAT,
    ADD COLUMN IF NOT EXISTS manipulation_detected BOOLEAN,
    ADD COLUMN IF NOT EXISTS manipulation_type     VARCHAR(20),
    ADD COLUMN IF NOT EXISTS composite_bias        VARCHAR(20),
    ADD COLUMN IF NOT EXISTS oi_classification     VARCHAR(30),
    ADD COLUMN IF NOT EXISTS expansion_probability FLOAT,
    ADD COLUMN IF NOT EXISTS phase_narrative       TEXT;

CREATE INDEX IF NOT EXISTS idx_sol_signal_context_phase
    ON sol_signal_context (market_phase, timeframe);

COMMENT ON COLUMN sol_signal_context.market_phase IS
    'Tier 1 phase context injected at signal context assembly time.';
