"""
PHASE Ω.8 — NO TRADE FIRST FRAMEWORK

Default state: NO TRADE

Trade generation must be earned through sequential gates:
1. Context Gate — HTF alignment + phase verification
2. Expectancy Gate — Positive expectancy + sample size threshold
3. Similarity Gate — Sufficient historical matches
4. Risk Gate — Position sizing + drawdown checks
5. Execution Gate — Liquidity + entry quality

Failure of any gate → NO TRADE
"""

from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any, Optional
from enum import Enum
import logging
from datetime import datetime

logger = logging.getLogger(__name__)


class GateStatus(Enum):
    """Gate pass/fail status."""
    PASS = "pass"
    FAIL = "fail"
    CONDITIONAL = "conditional"


@dataclass
class ContextGateResult:
    """Context gate evaluation result."""
    status: GateStatus
    htf_bias: str  # LONG / SHORT / WAIT
    phase: str  # Accumulation / Distribution / Manipulation
    phase_confidence: float
    reason: str
    signal_can_proceed: bool
    
    # Evaluation
    htf_aligned: bool = False  # Does signal match HTF bias?
    phase_valid: bool = False  # Is phase reliable?


@dataclass
class ExpectancyGateResult:
    """Expectancy gate evaluation result."""
    status: GateStatus
    expectancy: Optional[float]
    sample_size: int
    win_rate: Optional[float]
    reason: str
    signal_can_proceed: bool
    
    # Thresholds
    min_expectancy_bps: float = 50.0  # Minimum 0.5% expectancy
    min_sample_size: int = 20
    
    # Evaluation
    expectancy_positive: bool = False
    sufficient_samples: bool = False


@dataclass
class SimilarityGateResult:
    """Similarity gate evaluation result."""
    status: GateStatus
    historical_matches: int
    match_accuracy: Optional[float]  # Historical accuracy of similar trades
    reason: str
    signal_can_proceed: bool
    
    # Threshold
    min_matches: int = 5
    
    # Evaluation
    sufficient_matches: bool = False
    match_accuracy_acceptable: bool = False


@dataclass
class RiskGateResult:
    """Risk gate evaluation result."""
    status: GateStatus
    position_size: float
    account_risk: float  # Percentage of account at risk
    current_drawdown: float  # Current DD from peak
    max_allowed_dd: float  # Max DD before no trades
    reason: str
    signal_can_proceed: bool
    
    # Thresholds
    max_account_risk: float = 0.02  # Max 2% per trade
    
    # Evaluation
    risk_acceptable: bool = False
    drawdown_acceptable: bool = False


@dataclass
class ExecutionGateResult:
    """Execution gate evaluation result."""
    status: GateStatus
    available_liquidity: float
    entry_quality_score: float  # 0-100
    entry_slippage: float
    reason: str
    signal_can_proceed: bool
    
    # Thresholds
    min_entry_quality: float = 60.0
    max_slippage: float = 0.001  # 0.1%
    
    # Evaluation
    liquidity_sufficient: bool = False
    entry_quality_acceptable: bool = False
    slippage_acceptable: bool = False


@dataclass
class TradeGateMatrix:
    """Complete gate evaluation for a trade signal."""
    signal_id: str
    timestamp: datetime
    signal_type: str  # LONG / SHORT / NO_TRADE
    signal_confidence: float
    price: float
    context_gate: ContextGateResult
    expectancy_gate: ExpectancyGateResult
    similarity_gate: SimilarityGateResult
    risk_gate: RiskGateResult
    execution_gate: ExecutionGateResult
    
    # Final decision
    all_gates_pass: bool = field(init=False)
    failed_gates: list[str] = field(default_factory=list, init=False)
    final_decision: str = field(default="NO_TRADE", init=False)
    
    def __post_init__(self):
        """Evaluate all gates and determine final decision."""
        self.all_gates_pass = (
            self.context_gate.signal_can_proceed and
            self.expectancy_gate.signal_can_proceed and
            self.similarity_gate.signal_can_proceed and
            self.risk_gate.signal_can_proceed and
            self.execution_gate.signal_can_proceed
        )
        
        # Track failed gates
        if not self.context_gate.signal_can_proceed:
            self.failed_gates.append("CONTEXT")
        if not self.expectancy_gate.signal_can_proceed:
            self.failed_gates.append("EXPECTANCY")
        if not self.similarity_gate.signal_can_proceed:
            self.failed_gates.append("SIMILARITY")
        if not self.risk_gate.signal_can_proceed:
            self.failed_gates.append("RISK")
        if not self.execution_gate.signal_can_proceed:
            self.failed_gates.append("EXECUTION")
        
        # Set final decision
        if self.all_gates_pass and self.signal_type != "NO_TRADE":
            self.final_decision = self.signal_type
        else:
            self.final_decision = "NO_TRADE"
    
    def to_dict(self) -> dict[str, Any]:
        """Export to dictionary."""
        return {
            "signal_id": self.signal_id,
            "timestamp": self.timestamp.isoformat(),
            "signal_type": self.signal_type,
            "signal_confidence": self.signal_confidence,
            "price": self.price,
            "context_gate": {
                "status": self.context_gate.status.value,
                "htf_bias": self.context_gate.htf_bias,
                "phase": self.context_gate.phase,
                "htf_aligned": self.context_gate.htf_aligned,
                "phase_valid": self.context_gate.phase_valid,
                "can_proceed": self.context_gate.signal_can_proceed,
                "reason": self.context_gate.reason,
            },
            "expectancy_gate": {
                "status": self.expectancy_gate.status.value,
                "expectancy": self.expectancy_gate.expectancy,
                "sample_size": self.expectancy_gate.sample_size,
                "win_rate": self.expectancy_gate.win_rate,
                "can_proceed": self.expectancy_gate.signal_can_proceed,
                "reason": self.expectancy_gate.reason,
            },
            "similarity_gate": {
                "status": self.similarity_gate.status.value,
                "historical_matches": self.similarity_gate.historical_matches,
                "can_proceed": self.similarity_gate.signal_can_proceed,
                "reason": self.similarity_gate.reason,
            },
            "risk_gate": {
                "status": self.risk_gate.status.value,
                "account_risk": self.risk_gate.account_risk,
                "drawdown": self.risk_gate.current_drawdown,
                "can_proceed": self.risk_gate.signal_can_proceed,
                "reason": self.risk_gate.reason,
            },
            "execution_gate": {
                "status": self.execution_gate.status.value,
                "entry_quality": self.execution_gate.entry_quality_score,
                "can_proceed": self.execution_gate.signal_can_proceed,
                "reason": self.execution_gate.reason,
            },
            "all_gates_pass": self.all_gates_pass,
            "failed_gates": self.failed_gates,
            "final_decision": self.final_decision,
        }


class GateEvaluator:
    """Evaluates trade signals against all gates."""
    
    @staticmethod
    def evaluate_context_gate(
        signal_type: str,
        htf_bias: str,
        phase: str,
        phase_confidence: float,
    ) -> ContextGateResult:
        """Evaluate context gate: HTF alignment + phase verification."""
        
        # Signal must align with HTF bias
        htf_aligned = (
            (signal_type == "LONG" and htf_bias == "LONG") or
            (signal_type == "SHORT" and htf_bias == "SHORT") or
            (htf_bias == "WAIT" and signal_type == "NO_TRADE")
        )
        
        # Phase must be valid (not UNKNOWN)
        phase_valid = phase != "UNKNOWN"
        
        can_proceed = htf_aligned and phase_valid and phase_confidence >= 0.5
        
        reason = ""
        if not htf_aligned:
            reason = f"Signal {signal_type} not aligned with HTF bias {htf_bias}"
        elif not phase_valid:
            reason = "Phase is UNKNOWN"
        elif phase_confidence < 0.5:
            reason = f"Phase confidence too low: {phase_confidence:.2f}"
        else:
            reason = f"HTF-aligned: {signal_type} during {phase} phase"
        
        return ContextGateResult(
            status=GateStatus.PASS if can_proceed else GateStatus.FAIL,
            htf_bias=htf_bias,
            phase=phase,
            phase_confidence=phase_confidence,
            htf_aligned=htf_aligned,
            phase_valid=phase_valid,
            reason=reason,
            signal_can_proceed=can_proceed,
        )
    
    @staticmethod
    def evaluate_expectancy_gate(
        expectancy: Optional[float],
        sample_size: int,
        win_rate: Optional[float],
        min_expectancy_bps: float = 50.0,
        min_sample_size: int = 20,
    ) -> ExpectancyGateResult:
        """Evaluate expectancy gate: positive expectancy + sufficient samples."""
        
        expectancy_positive = expectancy is not None and expectancy >= min_expectancy_bps
        sufficient_samples = sample_size >= min_sample_size
        
        can_proceed = expectancy_positive and sufficient_samples
        
        reason = ""
        if expectancy is None:
            reason = "No expectancy data available"
        elif expectancy < min_expectancy_bps:
            reason = f"Expectancy {expectancy:.0f} bps below threshold {min_expectancy_bps:.0f}"
        elif sample_size < min_sample_size:
            reason = f"Sample size {sample_size} below threshold {min_sample_size}"
        else:
            reason = f"Expectancy {expectancy:.0f} bps with {sample_size} samples"
        
        return ExpectancyGateResult(
            status=GateStatus.PASS if can_proceed else GateStatus.FAIL,
            expectancy=expectancy,
            sample_size=sample_size,
            win_rate=win_rate,
            min_expectancy_bps=min_expectancy_bps,
            min_sample_size=min_sample_size,
            expectancy_positive=expectancy_positive,
            sufficient_samples=sufficient_samples,
            reason=reason,
            signal_can_proceed=can_proceed,
        )
