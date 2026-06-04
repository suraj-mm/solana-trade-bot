"""
Decision Operating System (DOS) Package.

Converts 1000 signals, 100 indicators, and 20 models into ONE institutional decision.
"""
from dos.executive_decision import ExecutiveDecisionLayer
from dos.market_narrative import MarketNarrativeEngine
from dos.institutional_heatmap import InstitutionalHeatmap
from dos.signal_quality_terminal import SignalQualityTerminal
from dos.trade_replay import TradeReplaySystem
from dos.explainability_terminal import ExplainableAITerminal
from dos.risk_terminal import RiskCommandCenter

__all__ = [
    "ExecutiveDecisionLayer",
    "MarketNarrativeEngine",
    "InstitutionalHeatmap",
    "SignalQualityTerminal",
    "TradeReplaySystem",
    "ExplainableAITerminal",
    "RiskCommandCenter"
]
