"""
SQLAlchemy ORM models for SOLUSDT market data and computed features.

Two primary tables:
- sol_ohlcv: Normalized candlestick data from Binance Futures
- sol_features: Computed technical indicators (VWAP, ATR, RVOL)

Composite primary keys ensure no duplicate candles per timeframe.
"""
from __future__ import annotations

from sqlalchemy import BigInteger, Column, Float, Integer, String, Boolean, DateTime
from sqlalchemy.orm import declarative_base

Base = declarative_base()


class SolOhlcv(Base):
    """
    SOLUSDT OHLCV (candlestick) data from Binance Futures.

    Composite primary key (timestamp, timeframe) prevents duplicate storage.
    Timestamps stored as milliseconds since epoch (Unix timestamp * 1000).

    Attributes:
        timestamp: Candle open time in milliseconds (part of primary key)
        timeframe: Kline interval: 1m, 5m, 15m, 1h, 4h, 1d (part of primary key)
        open: Opening price in USDT
        high: Highest price during candle
        low: Lowest price during candle
        close: Closing price in USDT
        volume: Base asset volume (SOL)
        trade_count: Number of trades in the candle
        quote_asset_volume: Quote asset volume (USDT)
        taker_buy_base: Taker buy base asset volume (SOL)
        taker_buy_quote: Taker buy quote asset volume (USDT)
    """

    __tablename__ = "sol_ohlcv"

    timestamp = Column(BigInteger, primary_key=True, nullable=False, index=True)
    """Candle open time (milliseconds since epoch)"""

    timeframe = Column(String(10), primary_key=True, nullable=False, index=True)
    """Kline interval (1m, 5m, 15m, 1h, 4h, 1d, etc.)"""

    open = Column(Float, nullable=False)
    """Opening price in USDT"""

    high = Column(Float, nullable=False)
    """Highest price during candle in USDT"""

    low = Column(Float, nullable=False)
    """Lowest price during candle in USDT"""

    close = Column(Float, nullable=False)
    """Closing price in USDT"""

    volume = Column(Float, nullable=False)
    """Base asset volume (SOL)"""

    trade_count = Column(Integer, nullable=False)
    """Number of trades executed during candle"""

    quote_asset_volume = Column(Float, nullable=False)
    """Quote asset volume (USDT)"""

    taker_buy_base = Column(Float, nullable=False)
    """Taker buy base asset volume (SOL)"""

    taker_buy_quote = Column(Float, nullable=False)
    """Taker buy quote asset volume (USDT)"""

    def __repr__(self) -> str:
        return (
            f"<SolOhlcv(timestamp={self.timestamp}, timeframe={self.timeframe}, "
            f"close={self.close}, volume={self.volume})>"
        )


class SolFeatures(Base):
    """
    Computed technical features for SOLUSDT market analysis.

    Features are calculated from OHLCV data and stored separately for
    efficient retrieval during strategy development and backtesting.

    Composite primary key (timestamp, timeframe) aligns with sol_ohlcv.

    Attributes:
        timestamp: Candle timestamp in milliseconds (part of primary key)
        timeframe: Kline interval (part of primary key)
        vwap: Volume Weighted Average Price - running average of typical price weighted by volume
        atr_14: Average True Range (14-period) - volatility measure
        rvol: Relative Volume - current volume relative to 20-candle average
    """

    __tablename__ = "sol_features"

    timestamp = Column(BigInteger, primary_key=True, nullable=False, index=True)
    """Candle open time (milliseconds since epoch)"""

    timeframe = Column(String(10), primary_key=True, nullable=False, index=True)
    """Kline interval (1m, 5m, 15m, 1h, 4h, 1d, etc.)"""

    vwap = Column(Float, nullable=False)
    """Volume Weighted Average Price"""

    atr_14 = Column(Float, nullable=False)
    """Average True Range (14-period volatility)"""

    rvol = Column(Float, nullable=False)
    """Relative Volume (current volume / 20-candle average)"""

    def __repr__(self) -> str:
        return (
            f"<SolFeatures(timestamp={self.timestamp}, timeframe={self.timeframe}, "
            f"vwap={self.vwap}, atr_14={self.atr_14}, rvol={self.rvol})>"
        )


class SolOpenInterest(Base):
    __tablename__ = "sol_open_interest"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    timestamp = Column(BigInteger, nullable=False, unique=True, index=True)
    open_interest = Column(Float, nullable=False)
    oi_delta = Column(Float, nullable=False)
    oi_velocity = Column(Float)
    oi_acceleration = Column(Float)
    rolling_oi_5m = Column(Float)
    rolling_oi_15m = Column(Float)
    rolling_oi_1h = Column(Float)
    divergence_flag = Column(Boolean, default=False)
    divergence_type = Column(String(20))
    created_at = Column(DateTime)


class SolCVD(Base):
    __tablename__ = "sol_cvd"
    timestamp = Column(BigInteger, primary_key=True, index=True)
    timeframe = Column(String(10), primary_key=True, index=True)
    buy_volume = Column(Float)
    sell_volume = Column(Float)
    delta_volume = Column(Float)
    cumulative_delta = Column(Float)
    delta_divergence = Column(Boolean, default=False)
    divergence_type = Column(String(20))
    created_at = Column(DateTime)

class SolOrderbook(Base):
    """Computed orderbook metrics — imbalance, wall detection, spoof signals."""
    __tablename__ = "sol_orderbook"
    timestamp = Column(BigInteger, primary_key=True, index=True)
    bid_pressure = Column(Float)
    ask_pressure = Column(Float)
    imbalance_ratio = Column(Float)
    bid_wall_count = Column(Integer)
    ask_wall_count = Column(Integer)
    wall_persistence = Column(Float)
    liquidity_pull_count = Column(Integer)
    liquidity_pull_volume = Column(Float)
    spoof_flag = Column(Boolean, default=False)
    spoof_confidence = Column(Float)
    created_at = Column(DateTime)

class SolOrderbookSnapshot(Base):
    """Raw order-book depth snapshot (20-level bid/ask serialised as JSON)."""
    __tablename__ = "sol_orderbook_snapshot"
    timestamp = Column(BigInteger, primary_key=True, index=True)
    bid_levels = Column(String, nullable=True)    # JSON list of {price, quantity}
    ask_levels = Column(String, nullable=True)    # JSON list of {price, quantity}
    snapshot_size = Column(Integer, nullable=True)
    created_at = Column(DateTime, nullable=True)

class SolSession(Base):
    __tablename__ = "sol_session"
    timestamp = Column(BigInteger, primary_key=True)
    session_name = Column(String(20))
    session_strength = Column(Float)
    overlap_flag = Column(Boolean)
    transition_flag = Column(Boolean)
    created_at = Column(DateTime)

class SolMarketRegime(Base):
    __tablename__ = "sol_market_regime"
    timestamp = Column(BigInteger, primary_key=True)
    timeframe = Column(String(10), primary_key=True)
    regime = Column(String(20))

class SolEngineHealth(Base):
    __tablename__ = "sol_engine_health"
    timestamp = Column(BigInteger, primary_key=True)
    engine_name = Column(String(50), primary_key=True)
    status = Column(String(20))

try:
    from pgvector.sqlalchemy import Vector
except ImportError:
    # Mock fallback for schema parsing if pgvector isn't installed in env yet
    from sqlalchemy.types import UserDefinedType
    class Vector(UserDefinedType):
        def __init__(self, dim): self.dim = dim
        def get_col_spec(self, **kw): return f"vector({self.dim})"

class SolSetupDNA(Base):
    """
    WAVE 3G SIMILARITY ENGINE
    =========================
    Stores feature embeddings for sub-10ms nearest neighbor search.
    """
    __tablename__ = "sol_setup_dna"
    timestamp = Column(BigInteger, primary_key=True)
    timeframe = Column(String(10), primary_key=True)
    direction = Column(String(10), index=True)
    outcome = Column(String(20), index=True)
    outcome_rr = Column(Float)
    feature_vector = Column(Vector(2000))

class SolAIRank(Base):
    __tablename__ = "sol_ai_rank"
    timestamp = Column(BigInteger, primary_key=True)
    timeframe = Column(String(10), primary_key=True)
    ai_verdict = Column(String(20))


class SolAccumulation(Base):
    __tablename__ = "sol_accumulation"
    timestamp = Column(BigInteger, primary_key=True)
    timeframe = Column(String(10), primary_key=True)

class SolDistribution(Base):
    __tablename__ = "sol_distribution"
    timestamp = Column(BigInteger, primary_key=True)
    timeframe = Column(String(10), primary_key=True)

class SolManipulation(Base):
    __tablename__ = "sol_manipulation"
    timestamp = Column(BigInteger, primary_key=True)
    timeframe = Column(String(10), primary_key=True)

class SolCompositeOperator(Base):
    __tablename__ = "sol_composite_operator"
    timestamp = Column(BigInteger, primary_key=True)
    timeframe = Column(String(10), primary_key=True)

class SolMarketStructure(Base):
    __tablename__ = "sol_market_structure"
    timestamp = Column(BigInteger, primary_key=True)
    timeframe = Column(String(10), primary_key=True)

class SolBOS(Base):
    """Break-of-Structure events identified by the BOS Engine."""
    __tablename__ = "sol_bos"
    id = Column(BigInteger, primary_key=True, autoincrement=True)
    timestamp = Column(BigInteger, nullable=False, index=True)
    timeframe = Column(String(10), nullable=False, index=True)
    bos_type = Column(String(20), nullable=False)          # BULLISH | BEARISH
    break_price = Column(Float, nullable=False)
    retested = Column(Boolean, default=False)
    strength_score = Column(Float)
    created_at = Column(DateTime)

class SolCHOCH(Base):
    __tablename__ = "sol_choch"
    timestamp = Column(BigInteger, primary_key=True)
    timeframe = Column(String(10), primary_key=True)

class SolLiquidityPool(Base):
    """Liquidity pool zones (equal highs/lows, BSL/SSL)."""
    __tablename__ = "sol_liquidity_pool"
    id = Column(BigInteger, primary_key=True, autoincrement=True)
    timestamp = Column(BigInteger, nullable=False, index=True)
    timeframe = Column(String(10), nullable=False, index=True)
    pool_type = Column(String(20), nullable=False)         # BSL | SSL | EQH | EQL
    price_level = Column(Float, nullable=False)
    swept = Column(Boolean, default=False)
    strength = Column(Float)
    created_at = Column(DateTime)

class SolTrendState(Base):
    __tablename__ = "sol_trend_state"
    timestamp = Column(BigInteger, primary_key=True)
    timeframe = Column(String(10), primary_key=True)

class SolPDArray(Base):
    __tablename__ = "sol_pd_array"
    timestamp = Column(BigInteger, primary_key=True)
    timeframe = Column(String(10), primary_key=True)

class SolConfluenceScore(Base):
    __tablename__ = "sol_confluence_score"
    timestamp = Column(BigInteger, primary_key=True)
    timeframe = Column(String(10), primary_key=True)

class SolStatisticalProfile(Base):
    __tablename__ = "sol_statistical_profile"
    timestamp = Column(BigInteger, primary_key=True)
    timeframe = Column(String(10), primary_key=True)

class SolMarketNarrative(Base):
    __tablename__ = "sol_market_narrative"
    timestamp = Column(BigInteger, primary_key=True)
    timeframe = Column(String(10), primary_key=True)

class SolOrderflowSnapshot(Base):
    __tablename__ = "sol_orderflow_snapshot"
    timestamp = Column(BigInteger, primary_key=True)
    timeframe = Column(String(10), primary_key=True)

class SolContextSnapshot(Base):
    __tablename__ = "sol_context_snapshot"
    timestamp = Column(BigInteger, primary_key=True)
    timeframe = Column(String(10), primary_key=True)

class SolExecutionState(Base):
    __tablename__ = "sol_execution_state"
    timestamp = Column(BigInteger, primary_key=True)
    timeframe = Column(String(10), primary_key=True)

class SolVolumeProfile(Base):
    __tablename__ = "sol_volume_profile"
    timestamp = Column(BigInteger, primary_key=True)
    timeframe = Column(String(10), primary_key=True)

class SolLiquidationEstimate(Base):
    __tablename__ = "sol_liquidation_estimate"
    timestamp = Column(BigInteger, primary_key=True)
    timeframe = Column(String(10), primary_key=True)

class SolFunding(Base):
    __tablename__ = "sol_funding"
    id = Column(BigInteger, primary_key=True, autoincrement=True)
    timestamp = Column(BigInteger, nullable=False, unique=True, index=True)
    funding_rate = Column(Float, nullable=False)
    funding_delta = Column(Float)
    funding_momentum = Column(Float)
    funding_percentile = Column(Float)
    extreme_zone = Column(String(20))
    rolling_funding_8h = Column(Float)
    rolling_funding_24h = Column(Float)
    squeeze_indicator = Column(Boolean, default=False)
    created_at = Column(DateTime)


class SolFeatureStore(Base):
    __tablename__ = "sol_feature_store"

    timestamp = Column(BigInteger, primary_key=True, index=True)
    feature_version = Column(Integer, primary_key=True, default=1)
    open = Column(Float)
    high = Column(Float)
    low = Column(Float)
    close = Column(Float)
    volume = Column(Float)
    vwap = Column(Float)
    atr = Column(Float)
    rvol = Column(Float)
    open_interest = Column(Float)
    oi_delta = Column(Float)
    oi_velocity = Column(Float)
    funding = Column(Float)
    funding_delta = Column(Float)
    funding_momentum = Column(Float)
    cvd = Column(Float)
    delta_volume = Column(Float)
    orderbook_imbalance = Column(Float)
    bid_pressure = Column(Float)
    ask_pressure = Column(Float)
    session_strength = Column(Float)
    market_regime = Column(String(16))
    created_at = Column(DateTime)


class SolLiquidity(Base):
    __tablename__ = "sol_liquidity"

    timestamp = Column(BigInteger, primary_key=True, index=True)
    timeframe = Column(String(10), primary_key=True)
    liquidity_type = Column(String(20), nullable=False)
    liquidity_level = Column(Float, nullable=False)
    liquidity_strength = Column(Float, nullable=False)
    sweep_status = Column(String(20), nullable=False)
    untapped_flag = Column(Boolean, nullable=False)
    created_at = Column(DateTime, nullable=False)


class SolLiquiditySweep(Base):
    __tablename__ = "sol_liquidity_sweeps"

    timestamp = Column(BigInteger, primary_key=True, index=True)
    timeframe = Column(String(10), primary_key=True)
    sweep_type = Column(String(20), nullable=False)
    aggression_score = Column(Float, nullable=False)
    volume_reaction = Column(String(20))
    cvd_reaction = Column(String(20))
    orderbook_shift = Column(String(20))
    reversal_probability = Column(Float, nullable=False)
    created_at = Column(DateTime, nullable=False)


class SolSweepIntelligence(Base):
    __tablename__ = "sol_sweep_intelligence"

    timestamp = Column(BigInteger, primary_key=True, index=True)
    timeframe = Column(String(10), primary_key=True)
    sweep_type = Column(String(30))
    sweep_class = Column(String(20))
    sweep_intent = Column(String(40))
    intent_confidence = Column(Float)
    acceptance_state = Column(String(20))
    acceptance_score = Column(Float)
    sweep_quality_score = Column(Float)
    trap_type = Column(String(30))
    trap_severity = Column(String(20))
    psychological_pressure = Column(Float)
    counter_thesis = Column(String(500))
    failure_probability = Column(Float)
    confidence_reduction = Column(Float)
    decision_impact = Column(String(30))
    sweep_confidence = Column(Float)
    narrative_summary = Column(String(300))
    created_at = Column(DateTime)


class SolTradeTick(Base):
    __tablename__ = "sol_trade_ticks"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    timestamp = Column(BigInteger, nullable=False, index=True)
    trade_id = Column(BigInteger, nullable=False, unique=True, index=True)
    price = Column(Float, nullable=False)
    quantity = Column(Float, nullable=False)
    quote_value = Column(Float, nullable=False)
    is_buyer_aggressor = Column(Boolean, nullable=False)
    is_seller_aggressor = Column(Boolean, nullable=False)
    created_at = Column(DateTime)


# ── Trade Planning / Structure Models ────────────────────────────────────────

class SolOrderblock(Base):
    """Order-block zones identified by the Order Block Engine."""
    __tablename__ = "sol_orderblocks"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    timestamp = Column(BigInteger, nullable=False, index=True)
    timeframe = Column(String(10), nullable=False, index=True)
    ob_type = Column(String(20), nullable=False)          # BULLISH | BEARISH
    high = Column(Float, nullable=False)
    low = Column(Float, nullable=False)
    origin_price = Column(Float)
    mitigation_state = Column(String(20), default="FRESH") # FRESH | PARTIAL | MITIGATED
    strength_score = Column(Float)
    created_at = Column(DateTime)


class SolFVG(Base):
    """Fair-Value Gaps identified by the FVG Engine."""
    __tablename__ = "sol_fvg"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    timestamp = Column(BigInteger, nullable=False, index=True)
    timeframe = Column(String(10), nullable=False, index=True)
    fvg_type = Column(String(20), nullable=False)          # BULLISH | BEARISH
    high = Column(Float, nullable=False)
    low = Column(Float, nullable=False)
    gap_size = Column(Float)
    fill_percentage = Column(Float, default=0.0)
    filled = Column(Boolean, default=False)
    created_at = Column(DateTime)


class SolSwingPoint(Base):
    """Swing highs and lows tracked for structure analysis."""
    __tablename__ = "sol_swing_points"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    timestamp = Column(BigInteger, nullable=False, index=True)
    timeframe = Column(String(10), nullable=False, index=True)
    swing_type = Column(String(10), nullable=False)        # HIGH | LOW
    price = Column(Float, nullable=False)
    broken = Column(Boolean, default=False)
    created_at = Column(DateTime)


class SolTradePlan(Base):
    """Generated trade plans with entry, SL, TP levels and scenario scores."""
    __tablename__ = "sol_trade_plans"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    created_at = Column(DateTime, nullable=False, index=True)
    signal_id = Column(BigInteger, index=True)
    direction = Column(String(10), nullable=False)         # LONG | SHORT
    entry_price = Column(Float, nullable=False)
    stop_loss = Column(Float, nullable=False)
    take_profit_1 = Column(Float)
    take_profit_2 = Column(Float)
    take_profit_3 = Column(Float)
    risk_reward = Column(Float)
    confidence = Column(Float)
    plan_status = Column(String(20), default="PENDING")    # PENDING | ACTIVE | CLOSED | CANCELLED
    invalidation_price = Column(Float)
    notes = Column(String(500))


class SolSetupPerformance(Base):
    """
    PHASE X.3 EDGE DISCOVERY DATABASE
    =================================
    Logs every setup with its market context and trade outcome.
    Used for mathematical expectancy calculation and machine learning.
    """
    __tablename__ = "sol_setup_performance"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    timestamp = Column(BigInteger, nullable=False, index=True)
    setup_type = Column(String(50), nullable=False, index=True)
    
    # Context State
    market_phase = Column(String(50))
    btc_state = Column(String(50))
    session = Column(String(50))
    liquidity_state = Column(String(50))
    fvg_state = Column(String(50))
    orderflow_state = Column(String(50))
    cvd_state = Column(String(50))
    oi_state = Column(String(50))
    funding_state = Column(String(50))

    # Trade Result
    entry_price = Column(Float)
    exit_price = Column(Float)
    realized_rr = Column(Float)
    outcome = Column(String(20)) # WIN | LOSS | BREAK_EVEN
    duration_ms = Column(BigInteger)
    expectancy_contribution = Column(Float)
    created_at = Column(DateTime)

# ==============================================================================
# WAVE 4: EDGE VALIDATION & SHADOW ML PROGRAM
# ==============================================================================

class SolValidatedSignal(Base):
    """
    WAVE 4A: SIGNAL VALIDATION ENGINE
    Tracks every signal generated by BEYORA for statistical proof of edge.
    """
    __tablename__ = "sol_validated_signals"
    
    signal_id = Column(String(50), primary_key=True)
    timestamp = Column(BigInteger, nullable=False, index=True)
    setup_type = Column(String(50), nullable=False)
    direction = Column(String(10), nullable=False)
    
    # Execution
    entry_price = Column(Float)
    stop_loss = Column(Float)
    take_profit = Column(Float)
    
    # Environment State
    market_phase = Column(String(50))
    session = Column(String(50))
    btc_state = Column(String(50))
    funding_rate = Column(Float)
    oi_trend = Column(Float)
    cvd_trend = Column(Float)
    liquidity_state = Column(String(50))
    
    # Scoring
    confluence_score = Column(Float)
    confidence_score = Column(Float)
    
    # Outcome
    outcome = Column(String(20)) # WIN | LOSS | BREAK_EVEN | PENDING
    realized_rr = Column(Float)
    duration_ms = Column(BigInteger)
    
    created_at = Column(DateTime)

class SolShadowPrediction(Base):
    """
    WAVE 4F: SHADOW ML PROGRAM
    Stores observation-only ML predictions for cross-referencing against the Rule Engine.
    """
    __tablename__ = "sol_shadow_predictions"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    signal_id = Column(String(50), index=True)
    timestamp = Column(BigInteger, index=True)
    model_name = Column(String(50)) # XGBoost | LightGBM
    
    predicted_probability = Column(Float)
    expected_rr = Column(Float)
    expected_outcome = Column(String(20))
    expected_drawdown = Column(Float)
    
    created_at = Column(DateTime)

class SolEdgeScore(Base):
    """
    WAVE 4H: EDGE SCORE ENGINE
    Rolling 0-100 edge quality metric.
    """
    __tablename__ = "sol_edge_scores"
    
    timestamp = Column(BigInteger, primary_key=True)
    edge_score = Column(Float, nullable=False)
    expectancy_component = Column(Float)
    consistency_component = Column(Float)
    calibration_component = Column(Float)
    durability_component = Column(Float)
    readiness_status = Column(String(50))
    
    created_at = Column(DateTime)


# ==============================================================================
# BEYORA EVOLUTION — NARRATIVE-FIRST DECISION ARCHITECTURE
# New tables for Tiers 2.6 – 2.9 (additive only, no existing tables modified)
# ==============================================================================

class SolParticipantState(Base):
    """
    TIER 2.6 — PARTICIPANT ENGINE
    Answers: Who is trapped?
    Markets move because participants become trapped.
    """
    __tablename__ = "sol_participant_state"

    timestamp = Column(BigInteger, primary_key=True, index=True)
    timeframe = Column(String(10), primary_key=True, index=True)

    # Primary classification
    participant_state = Column(String(30), nullable=False)   # LONGS_TRAPPED | SHORTS_TRAPPED | BOTH_TRAPPED | NOBODY_TRAPPED
    trap_strength_score = Column(Float, nullable=False)       # 0–100

    # Sub-scores
    funding_signal = Column(String(20))       # LONG_HEAVY | SHORT_HEAVY | NEUTRAL
    oi_signal = Column(String(20))            # EXPANDING | CONTRACTING | NEUTRAL
    liquidation_signal = Column(String(20))   # LONG_RISK | SHORT_RISK | LOW_RISK
    cvd_signal = Column(String(20))           # BUY_DOMINATED | SELL_DOMINATED | BALANCED
    sweep_signal = Column(String(20))         # BSL_SWEPT | SSL_SWEPT | NONE
    velocity_signal = Column(String(20))      # FAST_UP | FAST_DOWN | SLOW

    # Narrative
    participant_summary = Column(String(300))

    created_at = Column(DateTime)


class SolPathState(Base):
    """
    TIER 2.7 — PATH OF LEAST RESISTANCE ENGINE
    Answers: Which direction is easier for price?
    """
    __tablename__ = "sol_path_state"

    timestamp = Column(BigInteger, primary_key=True, index=True)
    timeframe = Column(String(10), primary_key=True, index=True)

    # Directional probabilities
    upside_probability = Column(Float, nullable=False)    # 0–100
    downside_probability = Column(Float, nullable=False)  # 0–100

    # Composite pressure score: positive = upside easier, negative = downside easier
    directional_pressure = Column(Float, nullable=False)  # -100 to +100

    # Component scores
    liquidity_bias = Column(String(20))    # ABOVE_PRICE | BELOW_PRICE | BALANCED
    structure_bias = Column(String(20))    # BULLISH | BEARISH | NEUTRAL
    orderflow_bias = Column(String(20))    # BUY | SELL | NEUTRAL
    oi_bias = Column(String(20))           # LONG_HEAVY | SHORT_HEAVY | NEUTRAL
    funding_bias = Column(String(20))      # POSITIVE | NEGATIVE | NEUTRAL
    volume_bias = Column(String(20))       # ABOVE_POC | BELOW_POC | AT_POC

    # Verdict
    easier_direction = Column(String(10))  # UP | DOWN | NEUTRAL
    path_confidence = Column(Float)        # 0–100

    # Narrative
    path_summary = Column(String(300))

    created_at = Column(DateTime)


class SolScenarioSet(Base):
    """
    TIER 2.8 — SCENARIO ENGINE
    Answers: What futures are realistically possible?
    Generates 3 competing market outcomes. No single-path thinking.
    """
    __tablename__ = "sol_scenario_set"

    timestamp = Column(BigInteger, primary_key=True, index=True)
    timeframe = Column(String(10), primary_key=True, index=True)

    # Scenario A (highest probability)
    scenario_a_label = Column(String(80))
    scenario_a_probability = Column(Float)
    scenario_a_description = Column(String(300))
    scenario_a_direction = Column(String(10))   # LONG | SHORT | NEUTRAL

    # Scenario B
    scenario_b_label = Column(String(80))
    scenario_b_probability = Column(Float)
    scenario_b_description = Column(String(300))
    scenario_b_direction = Column(String(10))

    # Scenario C (tail risk)
    scenario_c_label = Column(String(80))
    scenario_c_probability = Column(Float)
    scenario_c_description = Column(String(300))
    scenario_c_direction = Column(String(10))

    # Dominant scenario
    primary_scenario = Column(String(80))      # label of A/B/C
    scenario_confidence = Column(Float)        # confidence in primary scenario

    created_at = Column(DateTime)


class SolTradeEligibility(Base):
    """
    TIER 2.9 — TRADE ELIGIBILITY ENGINE
    Answers: Should we trade at all?
    This engine may veto any signal. Its verdict gates Tier 9+.
    """
    __tablename__ = "sol_trade_eligibility"

    timestamp = Column(BigInteger, primary_key=True, index=True)
    timeframe = Column(String(10), primary_key=True, index=True)

    # Primary verdict
    verdict = Column(String(20), nullable=False)  # TRADE_ALLOWED | WAIT | NO_TRADE | INVALIDATED

    # Reason chain
    blocking_factor = Column(String(80))     # Which engine/condition blocked trading
    reason = Column(String(300))             # Human-readable reason

    # Input states captured for audit
    narrative_state = Column(String(30))
    participant_state = Column(String(30))
    easier_direction = Column(String(10))
    primary_scenario = Column(String(80))
    market_phase = Column(String(30))
    session = Column(String(20))
    regime = Column(String(20))

    # Eligibility component scores
    narrative_ok = Column(Boolean, default=False)
    participant_ok = Column(Boolean, default=False)
    path_ok = Column(Boolean, default=False)
    scenario_ok = Column(Boolean, default=False)
    phase_ok = Column(Boolean, default=False)
    session_ok = Column(Boolean, default=False)

    # Overall eligibility score (% of conditions passed)
    eligibility_score = Column(Float)

    created_at = Column(DateTime)
