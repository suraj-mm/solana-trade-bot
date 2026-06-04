"""
PHASE Ω — DECISION CHAIN FORENSICS

Core infrastructure for tracing every decision from market data to trade execution.

Every signal must be fully traceable:
- WHY LONG / WHY SHORT / WHY NO TRADE
- WHO APPROVED / WHO REJECTED / WHO VETOED
- Expected Win Rate
- Historical Expectancy
- Similarity Match Count
- HTF Alignment
- Phase Reliability
"""

from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any, Optional
from enum import Enum
from datetime import datetime
import json
import logging
from pathlib import Path

logger = logging.getLogger(__name__)


class DecisionStage(Enum):
    """Stages in the decision chain."""
    MARKET_DATA = "market_data"
    FEATURE_STORE = "feature_store"
    PHASE_ENGINE = "phase_engine"
    NARRATIVE_ENGINE = "narrative_engine"
    HTF_CONTEXT = "htf_context"
    ORDERFLOW = "orderflow"
    LIQUIDITY = "liquidity"
    SIMILARITY = "similarity"
    EXPECTANCY = "expectancy"
    SELF_CRITIC = "self_critic"
    DECISION_LAYER = "decision_layer"
    TRADE_PLANNER = "trade_planner"
    API = "api"
    FRONTEND = "frontend"


class EngineAuthority(Enum):
    """Authority levels for engines."""
    VETO = "veto"  # Can block trades
    GOVERNOR = "governor"  # Can reject/downgrade
    ADVISOR = "advisor"  # Provides input but no veto
    EXECUTION = "execution"  # Core to trade generation
    DECORATIVE = "decorative"  # Generated but unused


class DecisionOutcome(Enum):
    """Possible decision outcomes at each stage."""
    APPROVED = "approved"
    REJECTED = "rejected"
    VETOED = "vetoed"
    DOWNGRADED = "downgraded"
    PASS_THROUGH = "pass_through"


@dataclass
class StageInput:
    """Input to a decision stage."""
    stage: DecisionStage
    timestamp: datetime
    data: dict[str, Any]
    latency_ms: float


@dataclass
class StageOutput:
    """Output from a decision stage."""
    stage: DecisionStage
    timestamp: datetime
    outcome: DecisionOutcome
    signal_type: str  # LONG / SHORT / NO_TRADE
    confidence: float  # 0.0 - 1.0
    evidence: dict[str, Any]
    consumers: list[DecisionStage]  # Which stages consume this
    latency_ms: float


@dataclass
class EngineDecision:
    """Decision record from a single engine."""
    engine_name: str
    authority: EngineAuthority
    signal_type: str  # LONG / SHORT / NO_TRADE
    confidence: float
    predictive_power: float  # 0-100
    expectancy_contribution: float  # Basis points
    win_rate_contribution: float  # Percentage
    calibration_contribution: float  # 0-100
    decision_impact: str  # VETO / APPROVE / DOWNGRADE / NEUTRAL
    evidence: dict[str, Any]
    failure_probability: float  # 0.0 - 1.0


@dataclass
class DecisionTrace:
    """Complete trace of a single trade decision."""
    trace_id: str
    timestamp: datetime
    
    # Market snapshot
    symbol: str
    timeframe: str
    price: float
    htf_bias: str  # LONG / SHORT / WAIT
    phase: str  # Accumulation / Distribution / Manipulation
    
    # Signal generation
    signal_type: str  # LONG / SHORT / NO_TRADE
    final_confidence: float
    
    # Outcome
    trade_executed: bool
    
    # Chain stages
    stages: list[StageInput | StageOutput] = field(default_factory=list)
    
    # Engine decisions
    engine_decisions: list[EngineDecision] = field(default_factory=list)
    
    trade_id: Optional[str] = None
    
    # Forensics
    approval_path: list[str] = field(default_factory=list)  # Which engines approved
    veto_path: list[str] = field(default_factory=list)  # Which engines vetoed
    downgrade_path: list[str] = field(default_factory=list)  # Which engines downgraded
    
    # Historical validation
    similar_trades: list[dict] = field(default_factory=list)
    expectancy: Optional[float] = None
    win_probability: Optional[float] = None
    
    def to_dict(self) -> dict[str, Any]:
        """Convert trace to dictionary for serialization."""
        return {
            "trace_id": self.trace_id,
            "timestamp": self.timestamp.isoformat(),
            "symbol": self.symbol,
            "timeframe": self.timeframe,
            "price": self.price,
            "htf_bias": self.htf_bias,
            "phase": self.phase,
            "signal_type": self.signal_type,
            "final_confidence": self.final_confidence,
            "trade_executed": self.trade_executed,
            "trade_id": self.trade_id,
            "approval_path": self.approval_path,
            "veto_path": self.veto_path,
            "downgrade_path": self.downgrade_path,
            "engine_decisions": [
                {
                    "engine_name": ed.engine_name,
                    "authority": ed.authority.value,
                    "signal_type": ed.signal_type,
                    "confidence": ed.confidence,
                    "predictive_power": ed.predictive_power,
                    "expectancy_contribution": ed.expectancy_contribution,
                    "win_rate_contribution": ed.win_rate_contribution,
                    "calibration_contribution": ed.calibration_contribution,
                    "decision_impact": ed.decision_impact,
                    "failure_probability": ed.failure_probability,
                    "evidence": ed.evidence,
                }
                for ed in self.engine_decisions
            ],
            "similar_trades": self.similar_trades,
            "expectancy": self.expectancy,
            "win_probability": self.win_probability,
        }


class ForensicsCollector:
    """Collects decision chain traces for forensic analysis."""
    
    def __init__(self, data_dir: Path | str = "phase_omega/traces"):
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.traces: list[DecisionTrace] = []
    
    def record_trace(self, trace: DecisionTrace) -> None:
        """Record a complete decision trace."""
        self.traces.append(trace)
        
        # Persist to disk
        trace_file = self.data_dir / f"trace_{trace.trace_id}.json"
        with open(trace_file, "w") as f:
            json.dump(trace.to_dict(), f, indent=2)
        
        logger.info(f"Recorded trace {trace.trace_id}: {trace.signal_type} @ {trace.price}")
    
    def get_traces(self, signal_type: Optional[str] = None) -> list[DecisionTrace]:
        """Get all traces, optionally filtered by signal type."""
        if signal_type:
            return [t for t in self.traces if t.signal_type == signal_type]
        return self.traces
    
    def analyze_approval_patterns(self) -> dict[str, int]:
        """Analyze which engines approve trades most frequently."""
        patterns = {}
        for trace in self.traces:
            for engine in trace.approval_path:
                patterns[engine] = patterns.get(engine, 0) + 1
        return patterns
    
    def analyze_failure_patterns(self) -> dict[str, int]:
        """Analyze which engines frequently approve losing trades."""
        patterns = {}
        losing_traces = [t for t in self.traces if t.trade_executed and not t.trade_id]
        for trace in losing_traces:
            for engine in trace.approval_path:
                patterns[engine] = patterns.get(engine, 0) + 1
        return patterns
    
    def export_summary(self, output_file: Path | str) -> None:
        """Export forensics summary."""
        summary = {
            "total_traces": len(self.traces),
            "approved": len([t for t in self.traces if t.trade_executed]),
            "rejected": len([t for t in self.traces if not t.trade_executed]),
            "approval_patterns": self.analyze_approval_patterns(),
            "failure_patterns": self.analyze_failure_patterns(),
        }
        
        with open(output_file, "w") as f:
            json.dump(summary, f, indent=2)
        
        logger.info(f"Exported forensics summary to {output_file}")
