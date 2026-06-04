"""
PHASE Ω — DECISION AUTHORITY RECONSTRUCTION

BEYORA TRUTH OVER ARCHITECTURE PROGRAM

Objective: Stop building. Stop adding features. Prove that existing intelligence genuinely controls decisions.

This package contains the complete infrastructure for Phase Ω:
- forensics.py: Decision chain forensics infrastructure
- authority.py: Engine authority certification
- gates.py: No Trade First Framework with 5 sequential gates
- orchestrator.py: Main coordinator for all 12 phases

Core principle: All architecture claims are FALSE until proven by runtime execution.
"""

from phase_omega.forensics import (
    DecisionTrace,
    ForensicsCollector,
    EngineDecision,
    DecisionStage,
    EngineAuthority,
)
from phase_omega.authority import (
    AuthorityMatrix,
    AuthorityCertifier,
    AuthorityMetrics,
    EngineType,
)
from phase_omega.gates import (
    TradeGateMatrix,
    GateEvaluator,
    ContextGateResult,
    ExpectancyGateResult,
    SimilarityGateResult,
    RiskGateResult,
    ExecutionGateResult,
)
from phase_omega.orchestrator import PhaseOmegaOrchestrator

__all__ = [
    "DecisionTrace",
    "ForensicsCollector",
    "EngineDecision",
    "DecisionStage",
    "EngineAuthority",
    "AuthorityMatrix",
    "AuthorityCertifier",
    "AuthorityMetrics",
    "EngineType",
    "TradeGateMatrix",
    "GateEvaluator",
    "ContextGateResult",
    "ExpectancyGateResult",
    "SimilarityGateResult",
    "RiskGateResult",
    "ExecutionGateResult",
    "PhaseOmegaOrchestrator",
]
