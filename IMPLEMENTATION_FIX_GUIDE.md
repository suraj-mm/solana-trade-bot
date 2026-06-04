# BEYORA IMPLEMENTATION FIX GUIDE

**Status: RESEARCH ONLY → Production Ready**  
**Effort: 4-6 weeks engineering + 2-3 weeks validation**

---

## PHASE A: MASTER CONFLUENCE RECONSTRUCTION (Week 1)

### Current State (BROKEN)
```python
# intelligence/confluence/master_confluence.py:175-189
sim_win_rate = 67.9          # HARDCODED
sim_expectancy = 0.82        # HARDCODED
sim_count = 412              # HARDCODED
phase_expectancy = 0.4       # HARDCODED
evidence_confidence = sim_win_rate  # Always 67.9%
```

### Step A1: Query Similarity Engine Results
**File:** `intelligence/confluence/master_confluence.py`  
**Change:** Replace lines 164-201

```python
# BEFORE: Hardcoded simulation
sim_win_rate = 67.9
sim_expectancy = 0.82
sim_count = 412
phase_expectancy = 0.4
evidence_confidence = sim_win_rate

# AFTER: Query actual results
from intelligence.statistical.similarity_engine import SimilarityEngine

# In process_latest() method:
similarity_engine = SimilarityEngine(self.session_factory)
feature_vector = build_feature_vector(direction, phase_ctx, context_snapshot, ...)
similarity_result = await similarity_engine.find_similar(feature_vector, direction)

if similarity_result and similarity_result.matched_setups >= 10:
    evidence_confidence = similarity_result.win_rate * 100
    sim_count = similarity_result.matched_setups
    sim_expectancy = similarity_result.expectancy
else:
    evidence_confidence = 50.0  # Default low confidence
    sim_count = 0
    sim_expectancy = 0.0
```

### Step A2: Validate Confidence Against Historical Data
**File:** New file `intelligence/validators/confidence_validator.py`

```python
async def validate_confluence_confidence(
    evidence_confidence: float,
    similarity_result: SimilarityResult,
    phase_ctx: PhaseContext,
) -> dict:
    """
    Verify that reported confidence matches historical performance.
    
    Returns:
    {
        "is_honest": bool,
        "deviation": float,  # -20 to +20%
        "warning": str if not honest
    }
    """
    if not similarity_result or similarity_result.matched_setups < 10:
        return {"is_honest": False, "warning": "Insufficient matches"}
    
    # Calculate expected confidence
    expected = similarity_result.win_rate * 100
    deviation = abs(evidence_confidence - expected)
    
    is_honest = deviation < 5.0  # Allow <5% deviation
    
    return {
        "is_honest": is_honest,
        "deviation": deviation,
        "warning": f"Confidence {evidence_confidence:.1f}% but similarity says {expected:.1f}%"
    }
```

### Step A3: Log All Confluence Inputs/Outputs
**File:** `intelligence/confluence/master_confluence.py`

```python
logger.info(
    f"[Confluence] direction={direction} | "
    f"sim_matches={sim_count} win_rate={sim_win_rate:.1f}% | "
    f"expectancy={sim_expectancy:.2f}R | "
    f"phase_confidence={phase_expectancy:.2f}R | "
    f"→ confluence_score={evidence_confidence:.1f}"
)
```

**Validation:** Every confluence calculation must log all inputs. Compare logs against database records weekly.

---

## PHASE B: HTF OVERRIDE IMPLEMENTATION (Week 1-2)

### Current State (BROKEN)
```python
# Context applies 0.5x or 1.3x multiplier (context_snapshot.py:56-64)
# NO hard veto gate exists
```

### Step B1: Add HTF Veto in ExecutiveDecisionLayer
**File:** `dos/executive_decision.py`

```python
async def generate_verdict(
    self,
    signal_id: str,
    timestamp_ms: int,
    ai_rank: str,
    probability: float,
    expected_rr: float,
    risk_state: str,
    bias: str,
    htf_governing_bias: str = "NEUTRAL",  # NEW PARAMETER
    htf_alignment: str = "UNKNOWN",       # NEW PARAMETER
) -> dict[str, Any]:
    """
    Calculates final verdict WITH HTF override capability.
    """
    verdict = "NEUTRAL"
    veto_reason = ""
    
    # ── HTF VETO GATE (HARD OVERRIDE) ─────────────────────
    if htf_governing_bias == "BEARISH" and bias == "LONG":
        verdict = "AVOID_TRADING"
        veto_reason = "HTF structure is bearish; cannot trade LONG"
    elif htf_governing_bias == "BULLISH" and bias == "SHORT":
        verdict = "AVOID_TRADING"
        veto_reason = "HTF structure is bullish; cannot trade SHORT"
    # ──────────────────────────────────────────────────────
    elif risk_state == "CRITICAL":
        verdict = "AVOID_TRADING"
        veto_reason = "Risk state is CRITICAL"
    elif ai_rank == "A+" and expected_rr >= 2.5:
        verdict = "HIGH_CONVICTION_LONG" if bias == "BULLISH" else "HIGH_CONVICTION_SHORT"
    elif ai_rank in ["A", "B"] and expected_rr >= 1.5:
        verdict = "MODERATE_LONG" if bias == "BULLISH" else "MODERATE_SHORT"
    else:
        verdict = "NEUTRAL"
    
    reasoning = {
        "ai_rank": ai_rank,
        "bias": bias,
        "htf_bias": htf_governing_bias,
        "htf_veto": veto_reason or "NONE",
        "explanation": f"Signal ranked {ai_rank} under {risk_state} risk with {bias} bias. HTF: {htf_governing_bias}."
    }
    
    return {
        "decision_id": str(uuid.uuid4()),
        "signal_id": signal_id,
        "timestamp": timestamp_ms,
        "verdict": verdict,
        "probability": probability,
        "expected_rr": expected_rr,
        "risk_level": risk_state,
        "reasoning": reasoning,
        "htf_veto_active": bool(veto_reason),
        "htf_veto_reason": veto_reason,
    }
```

### Step B2: Wire HTF Into Orchestrator Call
**File:** `intelligence/orchestrator.py` (line ~1150)

```python
if self.ai_ranker:
    ai_result = await self.ai_ranker.rank(
        target_time,
        timeframe="15m",
        direction=direction_for_plan,
        confluence=confluence_result,
        phase=phase_ctx,
        context=context_snapshot,
        narrative=narrative_ctx,
        orderflow=orderflow_snap,
        similarity=similarity_result,
        retest_quality=retest_quality,
        sweep_snap=sweep_snap,
    )
    
    # NOW: Call Executive Decision with HTF parameters
    htf_veto_verdict = await exec_decision.generate_verdict(
        signal_id=str(uuid.uuid4()),
        timestamp_ms=int(target_time.timestamp() * 1000),
        ai_rank=ai_result.ai_rank_tier,
        probability=ai_result.calibrated_probability,
        expected_rr=confluence_result.confluence_score,  # Placeholder
        risk_state="NORMAL",  # Query risk engine
        bias=direction_for_plan,
        htf_governing_bias=context_snapshot.htf_governing_bias,  # NEW
        htf_alignment=context_snapshot.bias_alignment,            # NEW
    )
```

### Step B3: Test HTF Veto
Create test: `tests/test_htf_override.py`

```python
@pytest.mark.asyncio
async def test_htf_veto_rejects_counter_trend():
    """Verify HTF bearish structure rejects LONG trades."""
    exec_decision = ExecutiveDecisionLayer(session_factory)
    
    verdict = await exec_decision.generate_verdict(
        signal_id="test-1",
        timestamp_ms=int(time.time() * 1000),
        ai_rank="A+",
        probability=0.75,
        expected_rr=3.0,  # Good RR
        risk_state="NORMAL",
        bias="LONG",
        htf_governing_bias="BEARISH",  # HTF is bearish
        htf_alignment="OPPOSED",
    )
    
    assert verdict["verdict"] == "AVOID_TRADING"
    assert "HTF structure is bearish" in verdict["reasoning"]["htf_veto"]
```

---

## PHASE C: WEIGHT CALIBRATION (Week 2-3)

### Current State (BROKEN)
```python
# intelligence/ai/ai_ranker.py:195-203
# All weights are static:
# Confluence: 33%, Statistical: 20%, Phase: 15%, Narrative: 10%, ...
```

### Step C1: Prepare Training Data
**File:** `scripts/prepare_training_data.py`

```python
async def prepare_ranker_training_data():
    """
    Extract historical signals with outcomes to train AI Ranker weights.
    
    Requirements:
    - 100+ completed setups with recorded outcomes
    - Feature vectors (from SolSetupDNA)
    - Component scores (confluence, statistical, phase, ...)
    - Actual win/loss outcome
    """
    async with SessionLocal() as session:
        # Query completed setups
        stmt = select(SolSetupPerformance).where(
            SolSetupPerformance.outcome.in_(["WIN", "LOSS"]),
            SolSetupPerformance.timestamp > (now - timedelta(days=180))
        ).limit(500)
        
        setups = await session.execute(stmt)
        rows = setups.scalars().all()
        
        # For each setup, reconstruct component scores
        X = []  # [confluence_score, stat_edge, phase, narrative, ...]
        y = []  # [1 if WIN else 0]
        
        for row in rows:
            # Lookup AIRank record for this setup
            ai_record = await session.execute(
                select(SolAIRank)
                .where(SolAIRank.signal_id == row.signal_id)
                .limit(1)
            )
            ai_data = ai_record.scalars().first()
            
            if not ai_data:
                continue
            
            # Extract component scores
            X.append([
                ai_data.ai_confidence,  # Confluence
                ai_data.statistical_edge,
                ai_data.phase_quality,
                ai_data.narrative_strength,
                # ... other components
            ])
            y.append(1 if row.outcome == "WIN" else 0)
        
        return np.array(X), np.array(y)
```

### Step C2: Train Weights
**File:** `scripts/train_ranker_weights.py`

```python
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
import pickle

async def train_weights():
    X, y = await prepare_ranker_training_data()
    
    # Normalize features
    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X)
    
    # Train logistic regression
    model = LogisticRegression(solver='lbfgs', max_iter=1000)
    model.fit(X_scaled, y)
    
    # Extract learned weights
    learned_weights = model.coef_[0]  # Shape: (n_components,)
    
    print("LEARNED WEIGHTS:")
    print(f"Confluence:  {learned_weights[0]:.4f} (was 0.33)")
    print(f"Statistical: {learned_weights[1]:.4f} (was 0.20)")
    print(f"Phase:       {learned_weights[2]:.4f} (was 0.15)")
    print(f"...")
    
    # Save for deployment
    with open('intelligence/ai/learned_weights.pkl', 'wb') as f:
        pickle.dump({'weights': learned_weights, 'scaler': scaler}, f)
```

### Step C3: Deploy Learned Weights
**File:** `intelligence/ai/ai_ranker.py` (modify __init__)

```python
class AIRanker:
    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory
        self.learned_weights = None
        
        # Try to load learned weights; fallback to hardcoded
        try:
            with open('intelligence/ai/learned_weights.pkl', 'rb') as f:
                data = pickle.load(f)
                self.learned_weights = data['weights']
                logger.info(f"[AIRanker] Loaded learned weights from file")
        except FileNotFoundError:
            logger.warning(f"[AIRanker] No learned weights found; using hardcoded")
            self.learned_weights = np.array([0.33, 0.20, 0.15, 0.10, 0.10, 0.07, 0.03, 0.02])
```

---

## PHASE D: EXPECTANCY INTEGRATION (Week 3)

### Current State (BROKEN)
```python
# ExpectancyEngine exists but is NEVER called in signal generation
# intelligence/statistical/expectancy_engine.py exists but is unused
```

### Step D1: Query Expectancy in MasterConfluence
**File:** `intelligence/confluence/master_confluence.py`

```python
from intelligence.statistical.expectancy_engine import ExpectancyEngine

async def process_latest(...):
    # ... existing code ...
    
    # NEW: Query expectancy for this setup type
    expectancy_engine = ExpectancyEngine(self.session_factory)
    setup_type = f"{phase_ctx.phase}_{direction}"  # e.g., "ACCUMULATION_LONG"
    
    edge_metrics = await expectancy_engine.compute_edge(
        setup_type=setup_type,
        min_trades=30
    )
    
    # If expectancy is negative, NO_TRADE regardless of confluence
    if edge_metrics['expectancy'] < 0.0 and edge_metrics['is_verified']:
        logger.warning(
            f"[Confluence] Setup type {setup_type} has negative expectancy "
            f"({edge_metrics['expectancy']:.3f}R). Blocking trade."
        )
        return ConfluenceResult(
            direction=direction,
            confluence_score=0.0,
            setup_quality="F",
            trade_verdict="NO_TRADE",
            verdict_basis=f"Negative expectancy: {edge_metrics['expectancy']:.3f}R"
        )
```

### Step D2: Add Expectancy to AI Ranker
**File:** `intelligence/ai/ai_ranker.py`

```python
async def rank(..., edge_metrics=None, **kwargs):
    # ... existing code ...
    
    # If edge_metrics provided and expectancy is negative, veto
    if edge_metrics and edge_metrics['expectancy'] < 0:
        return AIRankResult(
            ai_rank_score=0.0,
            ai_rank_tier="F",
            ai_verdict="AVOID",
            ai_reasoning=f"Negative expectancy: {edge_metrics['expectancy']:.3f}R"
        )
```

---

## PHASE E: BACKTESTING & VALIDATION (Week 4-5)

### Step E1: Enable Signal History Recording
**File:** `intelligence/orchestrator.py`

```python
# After signal is generated, record it:
signal_record = SolValidatedSignal(
    timestamp=ts_ms,
    timeframe="15m",
    direction=direction_for_plan,
    # All intelligence inputs:
    confluence_score=confluence_result.confluence_score,
    ai_rank=ai_result.ai_rank_tier,
    similarity_matches=similarity_result.matched_setups if similarity_result else 0,
    similarity_win_rate=similarity_result.win_rate if similarity_result else 0.0,
    phase_confidence=phase_ctx.phase_confidence,
    narrative_confidence=narrative_ctx.narrative_confidence,
    # ... etc ...
)
await session.merge(signal_record)
await session.commit()
```

### Step E2: Run Backtest
**File:** `scripts/backtest_fixed_system.py`

```python
async def backtest_system():
    """
    Backtest the fixed system against historical data.
    """
    async with SessionLocal() as session:
        # Get all signals from last 3 months
        signals = await session.execute(
            select(SolValidatedSignal)
            .where(SolValidatedSignal.timestamp > (now - timedelta(days=90)))
        )
        
        signal_list = signals.scalars().all()
        
        # For each signal, calculate outcome
        results = {
            "total_signals": len(signal_list),
            "won": 0,
            "lost": 0,
            "win_rate": 0.0,
            "profit_factor": 0.0,
        }
        
        for signal in signal_list:
            outcome = await get_signal_outcome(signal)
            if outcome == "WIN":
                results["won"] += 1
            elif outcome == "LOSS":
                results["lost"] += 1
        
        results["win_rate"] = results["won"] / len(signal_list)
        
        print(f"BACKTEST RESULTS:")
        print(f"Total Signals: {results['total_signals']}")
        print(f"Win Rate: {results['win_rate']:.1%}")
        print(f"Wins: {results['won']}")
        print(f"Losses: {results['lost']}")
```

### Step E3: Compare Forward Performance
**Validation Criterion:**

- Backtest win rate >= 55%
- Forward test (out-of-sample) win rate >= 50% (allow -5% degradation)
- If forward test < 50%, investigate:
  - Regime change?
  - Data contamination?
  - Overfitting in Phase C?

---

## PHASE F: PRODUCTION RELEASE (Week 6)

### Step F1: Feature Flag for Safe Rollout
**File:** `intelligence/orchestrator.py`

```python
# At startup:
USE_LEGACY_CONFLUENCE = os.getenv("USE_LEGACY_CONFLUENCE", "false").lower() == "true"

# In process_latest():
if USE_LEGACY_CONFLUENCE:
    confluence_result = await self.master_confluence_legacy.process_latest(...)
else:
    confluence_result = await self.master_confluence.process_latest(...)  # NEW
```

**Deployment:**
1. Deploy code with `USE_LEGACY_CONFLUENCE=true` (run on old logic)
2. Run new system in parallel, log both outputs
3. Compare outputs for 1 week
4. If metrics look good, flip `USE_LEGACY_CONFLUENCE=false`
5. Keep toggle for 2 weeks, then remove

### Step F2: Audit Trail Logging
**File:** `intelligence/orchestrator.py`

```python
# Log all decision inputs/outputs to audit database:
audit_record = {
    "timestamp": ts_ms,
    "phase": phase_ctx.phase,
    "confluence_score_raw": confluence_result.confluence_score,
    "confluence_score_source": "similarity_engine" if similarity_result else "legacy",
    "ai_rank": ai_result.ai_rank_tier,
    "htf_bias": context_snapshot.htf_governing_bias,
    "final_verdict": exec_decision_verdict,
    "trade_executed": bool(trade_plan_set),
}

await log_audit_record(audit_record)
```

### Step F3: Weekly Calibration Review
**Cron Job:** Every Monday 8am UTC

```python
async def weekly_calibration_review():
    """
    Review last week's performance:
    - Win rate vs. backtest
    - Signal quality metrics
    - HTF veto rate
    - Confluence honesty (vs. similarity)
    """
    week_ago = now - timedelta(days=7)
    
    signals = await get_signals_since(week_ago)
    
    # Calculate metrics
    win_rate = sum(1 for s in signals if s.outcome == "WIN") / len(signals)
    
    report = {
        "week_ending": now.date(),
        "total_signals": len(signals),
        "win_rate": win_rate,
        "confluence_honest": check_confluence_honesty(signals),
        "htf_veto_rate": sum(1 for s in signals if s.htf_veto_active) / len(signals),
    }
    
    logger.info(f"[Weekly Review] {report}")
    
    # Alert if win_rate < 50%
    if win_rate < 0.50:
        logger.error(f"[ALERT] Win rate dropped to {win_rate:.0%}")
```

---

## VERIFICATION CHECKLIST

Before moving to MICRO_CAPITAL status:

- [ ] Master Confluence queries SimilarityEngine (not hardcoded)
- [ ] HTF veto gate implemented in ExecutiveDecisionLayer
- [ ] HTF veto tested and confirmed to block counter-trend trades
- [ ] AI Ranker weights learned from 100+ historical signals
- [ ] Expectancy engine wired into decision flow
- [ ] Expectancy blocks trades with negative statistical edge
- [ ] 90-day backtest shows >= 55% win rate
- [ ] 30-day forward test shows >= 50% win rate (degradation < 5%)
- [ ] Audit trail logging captures all inputs/outputs
- [ ] Weekly calibration review scheduled and monitored
- [ ] Professional trader code review completed (non-biased)
- [ ] Paper trading 50+ setups with actual outcomes recorded

---

## DEPLOYMENT TIMELINE

```
Week 1: Phase A (Confluence) + Phase B (HTF) in parallel
Week 2: Phase B continued + Phase C weight calibration
Week 3: Phase C continued + Phase D (Expectancy)
Week 4-5: Phase E (Backtesting & Validation)
Week 6: Phase F (Production Release with feature flag)

Post-Deployment: 4 weeks of monitoring + weekly calibration
```

## ESTIMATED EFFORT

- **Engineering:** 80-100 hours (4-6 weeks)
- **Backtesting:** 20-30 hours (2-3 weeks, parallel)
- **Validation:** 40-60 hours (4-6 weeks after deployment)
- **Total:** 140-190 hours

## GO/NO-GO DECISION POINT

After Phase E (Week 5): Review backtest + forward test results. Only proceed to Phase F if:
- [ ] Backtest win rate >= 55%
- [ ] Forward test win rate >= 50%
- [ ] No data integrity issues found
- [ ] Professional trader sign-off obtained

---

**Next Step:** Start Phase A immediately. Target completion: Week 1 end.
