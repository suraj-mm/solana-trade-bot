"""
Phase 5.1 Research, Backtesting, Expectancy, and Edge Discovery Infrastructure.
"""

from research.replay_engine import ReplayEngine
from research.backtester import BacktestEngine
from research.trade_outcomes import TradeOutcomeEngine
from research.expectancy import ExpectancyEngine
from research.feature_performance import FeaturePerformanceEngine
from research.regime_analytics import RegimeAnalyticsEngine
from research.session_analytics import SessionAnalyticsEngine

# Phase 5.2 Engines
from research.structure_analytics import StructureAnalyticsEngine
from research.monte_carlo import MonteCarloEngine
from research.parameter_optimizer import HyperparameterEngine
from research.walk_forward import WalkForwardEngine
from research.signal_quality import SignalQualityEngine
from research.kill_switch import KillSwitchEngine

__all__ = [
    "ReplayEngine",
    "BacktestEngine",
    "TradeOutcomeEngine",
    "ExpectancyEngine",
    "FeaturePerformanceEngine",
    "RegimeAnalyticsEngine",
    "SessionAnalyticsEngine",
    "StructureAnalyticsEngine",
    "MonteCarloEngine",
    "HyperparameterEngine",
    "WalkForwardEngine",
    "SignalQualityEngine",
    "KillSwitchEngine"
]
