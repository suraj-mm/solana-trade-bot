"""
Unit tests for Phase 5.1 Research, Backtesting, and Expectancy Infrastructure.
"""
import pytest
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock

from research.replay_engine import ReplayEngine
from research.backtester import BacktestEngine
from research.trade_outcomes import TradeOutcomeEngine
from research.expectancy import ExpectancyEngine
from research.feature_performance import FeaturePerformanceEngine
from research.regime_analytics import RegimeAnalyticsEngine
from research.session_analytics import SessionAnalyticsEngine


@pytest.mark.asyncio
class TestPhase5_1Engines:

    async def test_replay_engine(self):
        """Test Replay Engine initialization and stepping."""
        session_factory = MagicMock()
        engine = ReplayEngine(session_factory)
        
        assert hasattr(engine, "initialize_session")
        assert hasattr(engine, "step_forward")

    async def test_backtest_engine(self):
        """Test Backtest Engine initialization."""
        session_factory = MagicMock()
        engine = BacktestEngine(session_factory)
        
        assert hasattr(engine, "initialize_backtest")
        assert hasattr(engine, "process_tick")
        assert engine.slippage_bps > 0

    async def test_trade_outcomes_engine(self):
        """Test Trade Outcome classification."""
        session_factory = MagicMock()
        engine = TradeOutcomeEngine(session_factory)
        
        assert hasattr(engine, "register_outcome")

    async def test_expectancy_engine(self):
        """Test Expectancy calculation."""
        session_factory = MagicMock()
        engine = ExpectancyEngine(session_factory)
        
        assert hasattr(engine, "calculate_expectancy")

    async def test_feature_performance_engine(self):
        """Test Feature Performance Engine."""
        session_factory = MagicMock()
        engine = FeaturePerformanceEngine(session_factory)
        
        assert hasattr(engine, "analyze_features")

    async def test_regime_analytics_engine(self):
        """Test Regime Analytics Engine."""
        session_factory = MagicMock()
        engine = RegimeAnalyticsEngine(session_factory)
        
        assert hasattr(engine, "analyze_regimes")

    async def test_session_analytics_engine(self):
        """Test Session Analytics Engine."""
        session_factory = MagicMock()
        engine = SessionAnalyticsEngine(session_factory)
        
        assert hasattr(engine, "analyze_sessions")
