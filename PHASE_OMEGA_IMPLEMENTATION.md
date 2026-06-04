# PHASE Ω.1 IMPLEMENTATION GUIDE
## Decision Chain Forensics Integration

**Objective:** Instrument BEYORA's decision chain to collect runtime evidence.

**Timeline:** Immediate implementation alongside current operations.

---

## ARCHITECTURE OVERVIEW

```
Market Data Feed
    ↓
Feature Store (compute indicators)
    ↓
Phase Engine (market regime)
    ↓
Narrative Engine (story generation)
    ↓
HTF Context (multi-timeframe alignment)
    ↓
Orderflow Analysis
    ↓
Liquidity Engine
    ↓
Similarity Engine
    ↓
Expectancy Engine
    ↓
Self Critic (internal validation)
    ↓
Decision Layer (approval/rejection)
    ↓
Trade Planner (entry/exit)
    ↓
API Transmission
    ↓
Frontend Display
    ↓
[FORENSICS COLLECTOR]
```

---

## INTEGRATION POINTS

### 1. **Market Data Stage**

**Current Code Location:** `collector/historical.py`, `collector/websocket.py`

**Add to Data Source:**
```python
from phase_omega import DecisionTrace, ForensicsCollector
from datetime import datetime

# At the start of signal generation:
collector = ForensicsCollector()
trace = DecisionTrace(
    trace_id=f"signal_{datetime.now().timestamp()}",
    timestamp=datetime.now(),
    symbol="SOLUSDT",
    timeframe="5m",
    price=current_price,
    htf_bias="UNKNOWN",  # Will be updated
    phase="UNKNOWN",     # Will be updated
    signal_type="NO_TRADE",  # Will be updated
    final_confidence=0.0,  # Will be updated
    trade_executed=False,  # Will be updated
)
```

### 2. **Feature Store Stage**

**Current Code Location:** `backend/execution/market_context.py`

**Add Feature Recording:**
```python
# After computing features
stage_output = StageOutput(
    stage=DecisionStage.FEATURE_STORE,
    timestamp=datetime.now(),
    outcome=DecisionOutcome.PASS_THROUGH,
    signal_type="NO_TRADE",
    confidence=0.0,
    evidence={
        "vwap": current_vwap,
        "atr": current_atr,
        "rvol": current_rvol,
        "ohlc": current_ohlc,
    },
    consumers=[DecisionStage.PHASE_ENGINE],
    latency_ms=time_elapsed,
)
trace.stages.append(stage_output)
```

### 3. **Phase Engine Stage**

**Current Code Location:** `ai/model_training.py`, `backend/multi_tf/phase_engine.py`

**Add Phase Recording:**
```python
from phase_omega import EngineDecision, EngineAuthority

phase_decision = EngineDecision(
    engine_name="MarketPhaseEngine",
    authority=EngineAuthority.GOVERNOR,  # Can downgrade confidence
    signal_type="NO_TRADE",  # Phase doesn't generate trades
    confidence=phase_confidence,
    predictive_power=phase_edge_score,  # 0-100
    expectancy_contribution=0,  # Phase doesn't contribute expectancy
    win_rate_contribution=phase_win_rate_boost,
    calibration_contribution=calibration_score,
    decision_impact="APPROVE" if confidence > 0.5 else "DOWNGRADE",
    evidence={
        "phase": detected_phase,
        "phase_strength": phase_strength,
        "gmm_distance": gmm_distance,
        "phase_duration": duration_bars,
    },
    failure_probability=1.0 - phase_confidence,
)

trace.engine_decisions.append(phase_decision)
trace.phase = detected_phase
```

### 4. **HTF Context Stage**

**Current Code Location:** `backend/multi_tf/htf_context.py`

**Add HTF Recording:**
```python
htf_decision = EngineDecision(
    engine_name="HTFContextEngine",
    authority=EngineAuthority.VETO,  # Can block any trade
    signal_type="LONG" if daily_bias == "LONG" else "SHORT" if daily_bias == "SHORT" else "NO_TRADE",
    confidence=htf_confidence,
    predictive_power=htf_edge_score,  # HTF is highest authority
    expectancy_contribution=0,
    win_rate_contribution=win_rate_boost,
    calibration_contribution=calibration_score,
    decision_impact="VETO" if htf_bias != signal_bias else "APPROVE",
    evidence={
        "daily_bias": daily_bias,
        "4h_bias": h4_bias,
        "1h_bias": h1_bias,
        "btc_correlation": btc_corr,
        "dominance": dom_trend,
        "context_score": context_score,
    },
    failure_probability=1.0 - htf_confidence,
)

trace.engine_decisions.append(htf_decision)
trace.htf_bias = daily_bias
```

### 5. **Liquidity Engine Stage**

**Current Code Location:** `intelligence/liquidity.py`, `intelligence/bos.py`

**Add Liquidity Recording:**
```python
liquidity_decision = EngineDecision(
    engine_name="LiquidityEngine",
    authority=EngineAuthority.EXECUTION,  # Core to trade generation
    signal_type=sweep_direction,  # LONG / SHORT if sweep detected
    confidence=sweep_confidence,
    predictive_power=sweep_edge_score,  # Highest predictive power in crypto
    expectancy_contribution=sweep_expectancy,
    win_rate_contribution=sweep_win_rate,
    calibration_contribution=calibration_score,
    decision_impact=sweep_impact,  # How much does this change outcome?
    evidence={
        "sweep_type": sweep_class,
        "sweep_intent": sweep_intent,
        "pool_imbalance": imbalance_ratio,
        "sweep_magnitude": sweep_mag,
        "historical_win_rate": similar_sweeps_win_rate,
        "failure_probability": failure_prob,
    },
    failure_probability=failure_prob,
)

trace.engine_decisions.append(liquidity_decision)
```

### 6. **Similarity Engine Stage**

**Current Code Location:** `ai/similarity.py` (if exists)

**Add Similarity Recording:**
```python
similarity_decision = EngineDecision(
    engine_name="SimilarityEngine",
    authority=EngineAuthority.GOVERNOR,  # Can downgrade
    signal_type=signal_type,
    confidence=similarity_score,
    predictive_power=similarity_edge,
    expectancy_contribution=similarity_expectancy,
    win_rate_contribution=0,
    calibration_contribution=calibration_score,
    decision_impact="GOVERNOR" if matches_found >= 5 else "DOWNGRADE",
    evidence={
        "similar_trades": matches_found,
        "match_accuracy": historical_accuracy,
        "match_win_rate": match_win_rate,
        "min_matches_required": 5,
    },
    failure_probability=1.0 - similarity_score,
)

trace.engine_decisions.append(similarity_decision)
trace.similar_trades = get_similar_trade_details()
```

### 7. **Expectancy Engine Stage**

**Current Code Location:** `ai/probability_engine.py`

**Add Expectancy Recording:**
```python
expectancy_decision = EngineDecision(
    engine_name="ExpectancyEngine",
    authority=EngineAuthority.GOVERNOR,  # Can block negative expectancy
    signal_type=signal_type,
    confidence=expectancy_confidence,
    predictive_power=expectancy_edge,
    expectancy_contribution=expectancy_bps,
    win_rate_contribution=0,
    calibration_contribution=calibration_score,
    decision_impact="VETO" if expectancy < 0 else "APPROVE",
    evidence={
        "expectancy": expectancy_bps,
        "sample_size": sample_count,
        "win_rate": win_rate,
        "loss_rate": loss_rate,
        "avg_win": avg_win_size,
        "avg_loss": avg_loss_size,
    },
    failure_probability=1.0 - expectancy_confidence,
)

trace.engine_decisions.append(expectancy_decision)
trace.expectancy = expectancy_bps / 10000.0  # Convert to percentage
```

### 8. **Self Critic Stage**

**Current Code Location:** `intelligence/signal_quality_terminal.py` (if exists)

**Add Critic Recording:**
```python
critic_decision = EngineDecision(
    engine_name="SelfCriticEngine",
    authority=EngineAuthority.ADVISOR,  # No direct veto
    signal_type=signal_type,
    confidence=critic_score,
    predictive_power=critic_edge,
    expectancy_contribution=0,
    win_rate_contribution=critic_contribution,
    calibration_contribution=calibration_score,
    decision_impact="DOWNGRADE" if critic_score < 0.5 else "APPROVE",
    evidence={
        "confluence": confluence_count,
        "counter_thesis": counter_thesis_detected,
        "risk_reward_ratio": rr_ratio,
        "time_alignment": time_score,
    },
    failure_probability=1.0 - critic_score,
)

trace.engine_decisions.append(critic_decision)
```

### 9. **Decision Layer Stage**

**Current Code Location:** `backend/execution/trade_planner.py`

**Add Decision Recording:**
```python
# After all engines have voted:
trace.final_confidence = calculate_final_confidence(trace.engine_decisions)
trace.signal_type = determine_final_signal(trace.engine_decisions)

# Build approval/rejection paths
for decision in trace.engine_decisions:
    if decision.decision_impact == "VETO":
        trace.veto_path.append(decision.engine_name)
    elif decision.decision_impact in ["APPROVE", "EXECUTION"]:
        trace.approval_path.append(decision.engine_name)
    elif decision.decision_impact == "DOWNGRADE":
        trace.downgrade_path.append(decision.engine_name)

stage_output = StageOutput(
    stage=DecisionStage.DECISION_LAYER,
    timestamp=datetime.now(),
    outcome=DecisionOutcome.APPROVED if trace.signal_type != "NO_TRADE" else DecisionOutcome.REJECTED,
    signal_type=trace.signal_type,
    confidence=trace.final_confidence,
    evidence={
        "approval_path": trace.approval_path,
        "veto_path": trace.veto_path,
        "downgrade_path": trace.downgrade_path,
    },
    consumers=[DecisionStage.TRADE_PLANNER],
    latency_ms=total_latency,
)

trace.stages.append(stage_output)
```

### 10. **Trade Planner Stage**

**Current Code Location:** `backend/execution/trade_planner.py`

**Add Planning Recording:**
```python
if trace.signal_type != "NO_TRADE":
    # Record planned trade
    plan = create_trade_plan(trace.signal_type, price, context)
    
    stage_output = StageOutput(
        stage=DecisionStage.TRADE_PLANNER,
        timestamp=datetime.now(),
        outcome=DecisionOutcome.APPROVED,
        signal_type=trace.signal_type,
        confidence=trace.final_confidence,
        evidence={
            "entry_price": plan.entry,
            "stop_loss": plan.stop,
            "take_profit": plan.tp,
            "risk_reward": plan.rr_ratio,
            "position_size": plan.quantity,
        },
        consumers=[DecisionStage.API, DecisionStage.FRONTEND],
        latency_ms=planning_latency,
    )
    
    trace.stages.append(stage_output)
else:
    # Record rejection
    stage_output = StageOutput(
        stage=DecisionStage.TRADE_PLANNER,
        timestamp=datetime.now(),
        outcome=DecisionOutcome.REJECTED,
        signal_type="NO_TRADE",
        confidence=0.0,
        evidence={"reason": "No trade signal"},
        consumers=[],
        latency_ms=0,
    )
    
    trace.stages.append(stage_output)
```

### 11. **Execution Recording**

**Current Code Location:** `api/terminal_api.py`

**Add Execution Recording:**
```python
# After trade is placed (or rejected):
trace.trade_executed = trade_was_placed
trace.trade_id = trade_id if trade_was_placed else None

# Collect forensics
collector.record_trace(trace)

# Log for debugging
logger.info(f"""
TRACE {trace.trace_id}:
  Signal: {trace.signal_type} @ {trace.price}
  Confidence: {trace.final_confidence:.2%}
  Approved by: {', '.join(trace.approval_path)}
  Rejected by: {', '.join(trace.veto_path)}
  Executed: {trace.trade_executed}
""")
```

---

## FORENSICS COLLECTION

### Create Collector Instance

```python
# In your main initialization:
from phase_omega import ForensicsCollector

forensics_collector = ForensicsCollector(
    data_dir="phase_omega/traces"
)

# Store in global context or pass to decision engine
```

### Record Every Trace

```python
# At the end of signal generation:
forensics_collector.record_trace(trace)

# This creates:
# - phase_omega/traces/trace_<trace_id>.json
# - Each trace contains complete decision history
```

### Analyze Periodically

```python
# Every 100 signals:
patterns = forensics_collector.analyze_approval_patterns()
failures = forensics_collector.analyze_failure_patterns()

print("Engine Approval Distribution:")
for engine, count in sorted(patterns.items(), key=lambda x: -x[1]):
    print(f"  {engine}: {count} trades")

print("\nEngine Failure Distribution (approved losing trades):")
for engine, count in sorted(failures.items(), key=lambda x: -x[1]):
    print(f"  {engine}: {count} losses")

# Export summary for Phase Ω analysis
forensics_collector.export_summary("phase_omega/forensics_summary.json")
```

---

## GATE INTEGRATION

### Integrate 5-Gate Framework

**Location:** `backend/execution/validators.py`

```python
from phase_omega import GateEvaluator, TradeGateMatrix
from datetime import datetime

def validate_trade_signal(
    signal_type: str,
    signal_confidence: float,
    htf_bias: str,
    phase: str,
    phase_confidence: float,
    expectancy: float,
    sample_size: int,
    historical_matches: int,
    position_size: float,
    account_risk: float,
    entry_quality: float,
) -> TradeGateMatrix:
    """
    Evaluate signal against all 5 gates.
    Returns NO_TRADE if ANY gate fails.
    """
    
    # Gate 1: Context
    context_gate = GateEvaluator.evaluate_context_gate(
        signal_type=signal_type,
        htf_bias=htf_bias,
        phase=phase,
        phase_confidence=phase_confidence,
    )
    
    # Gate 2: Expectancy
    expectancy_gate = GateEvaluator.evaluate_expectancy_gate(
        expectancy=expectancy,
        sample_size=sample_size,
        win_rate=None,
    )
    
    # Gate 3: Similarity
    similarity_gate = GateEvaluator.evaluate_similarity_gate(
        historical_matches=historical_matches,
        match_accuracy=None,
    )
    
    # Gate 4: Risk
    risk_gate = GateEvaluator.evaluate_risk_gate(
        position_size=position_size,
        account_risk=account_risk,
        current_drawdown=get_current_drawdown(),
        max_allowed_dd=get_max_allowed_dd(),
    )
    
    # Gate 5: Execution
    execution_gate = GateEvaluator.evaluate_execution_gate(
        available_liquidity=get_available_liquidity(),
        entry_quality_score=entry_quality,
        entry_slippage=get_estimated_slippage(),
    )
    
    # Combine into matrix
    gate_matrix = TradeGateMatrix(
        signal_id=f"signal_{datetime.now().timestamp()}",
        timestamp=datetime.now(),
        signal_type=signal_type,
        signal_confidence=signal_confidence,
        price=get_current_price(),
        context_gate=context_gate,
        expectancy_gate=expectancy_gate,
        similarity_gate=similarity_gate,
        risk_gate=risk_gate,
        execution_gate=execution_gate,
    )
    
    return gate_matrix


# Usage in trade generation:
def generate_trade_signal(context):
    signal = generate_signal(context)
    
    # Validate against gates
    gate_matrix = validate_trade_signal(
        signal_type=signal.type,
        signal_confidence=signal.confidence,
        # ... other params
    )
    
    # Execute only if all gates pass
    if gate_matrix.all_gates_pass:
        execute_trade(signal)
        return signal
    else:
        logger.warning(f"Trade blocked by gates: {gate_matrix.failed_gates}")
        return None
```

---

## EVIDENCE COLLECTION CHECKLIST

### For Every Engine, Collect:

- [ ] Engine name
- [ ] Authority level (VETO/GOVERNOR/ADVISOR/EXECUTION/DECORATIVE)
- [ ] Signal type (LONG/SHORT/NO_TRADE)
- [ ] Confidence value (0.0 - 1.0)
- [ ] Predictive power score (0-100)
- [ ] Expectancy contribution (basis points)
- [ ] Win rate contribution (percentage)
- [ ] Calibration contribution (0-100)
- [ ] Decision impact (APPROVE/REJECT/DOWNGRADE/VETO)
- [ ] Evidence dictionary with engine-specific data
- [ ] Failure probability (0.0 - 1.0)

### For Every Signal, Collect:

- [ ] Trace ID (unique identifier)
- [ ] Timestamp
- [ ] Symbol, timeframe, price
- [ ] HTF bias
- [ ] Market phase
- [ ] Final signal type
- [ ] Final confidence
- [ ] All engine decisions
- [ ] Approval path (which engines approved)
- [ ] Veto path (which engines blocked)
- [ ] Downgrade path (which engines downgraded)
- [ ] Similar trades (historical validation)
- [ ] Expected expectancy
- [ ] Win probability
- [ ] Trade execution status

---

## TESTING VERIFICATION

### Unit Test Template

```python
def test_forensics_collection():
    """Verify forensics collection works correctly."""
    from phase_omega import ForensicsCollector, DecisionTrace
    from datetime import datetime
    
    collector = ForensicsCollector()
    
    trace = DecisionTrace(
        trace_id="test_001",
        timestamp=datetime.now(),
        symbol="SOLUSDT",
        timeframe="5m",
        price=142.50,
        htf_bias="LONG",
        phase="Accumulation",
        signal_type="LONG",
        final_confidence=0.75,
        trade_executed=True,
    )
    
    collector.record_trace(trace)
    
    # Verify trace was saved
    assert (collector.data_dir / "trace_test_001.json").exists()
    
    # Verify it can be retrieved
    traces = collector.get_traces(signal_type="LONG")
    assert len(traces) == 1
    assert traces[0].trace_id == "test_001"


def test_gate_framework():
    """Verify gate evaluation works correctly."""
    from phase_omega import GateEvaluator, TradeGateMatrix
    
    # Should pass context gate
    context_gate = GateEvaluator.evaluate_context_gate(
        signal_type="LONG",
        htf_bias="LONG",
        phase="Accumulation",
        phase_confidence=0.85,
    )
    assert context_gate.signal_can_proceed is True
    
    # Should fail context gate (misaligned)
    context_gate = GateEvaluator.evaluate_context_gate(
        signal_type="LONG",
        htf_bias="SHORT",
        phase="Accumulation",
        phase_confidence=0.85,
    )
    assert context_gate.signal_can_proceed is False


def test_authority_assignment():
    """Verify authority assignment logic."""
    from phase_omega import AuthorityMetrics, AuthorityCertifier, EngineType
    
    metrics = AuthorityMetrics(
        engine_type=EngineType.HTF_CONTEXT,
        engine_name="HTFContextEngine",
        predictive_power=80.0,
        expectancy_contribution=500.0,
        win_rate_contribution=15.0,
        calibration_accuracy=85.0,
        decision_impact=75.0,
        veto_probability=0.4,
    )
    
    authority = AuthorityCertifier.assign_authority(metrics)
    assert authority == "VETO"
```

---

## DEPLOYMENT CHECKLIST

- [ ] Create `phase_omega/` package
- [ ] Copy forensics infrastructure files
- [ ] Integrate EngineDecision recording in all engines
- [ ] Integrate DecisionTrace recording in decision layer
- [ ] Add ForensicsCollector to main initialization
- [ ] Test trace collection with unit tests
- [ ] Integrate 5-gate validation framework
- [ ] Add gate matrix logging
- [ ] Set up trace file exports
- [ ] Configure periodic analysis runs
- [ ] Verify no performance degradation
- [ ] Monitor trace volume and storage
- [ ] Generate first forensics summary after 100 signals

---

## NEXT PHASE: Phase Ω.2 - Authority Certification

Once you have 200+ traces collected:

```python
from phase_omega import AuthorityMatrix, AuthorityCertifier

# Analyze all traces
approval_patterns = forensics_collector.analyze_approval_patterns()
failure_patterns = forensics_collector.analyze_failure_patterns()

# Build authority matrix
matrix = AuthorityMatrix(
    generated_at=datetime.now(),
    period="last_200_trades",
)

# For each engine, calculate metrics and assign authority
for engine_name in all_engines:
    metrics = calculate_authority_metrics(
        engine_name,
        forensics_collector,
        approval_patterns,
        failure_patterns,
    )
    authority = AuthorityCertifier.assign_authority(metrics)
    matrix.engines.append(metrics)
    
    if authority == "VETO":
        matrix.veto_engines.append(engine_name)
    # ... etc

# Export report
matrix.export_markdown("phase_omega/reports/authority_matrix.md")
```

---

**Implementation Ready: Phase Ω.1 Decision Chain Forensics**
