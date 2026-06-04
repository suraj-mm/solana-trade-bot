"""
Unit tests for Phase 4.2 Signal Lifecycle & Analytics Layer.
"""
import pytest
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock

from intelligence.signal_state import SignalStateEngine
from intelligence.trade_lifecycle import TradeLifecycleEngine
from intelligence.execution_filter import ExecutionFilterEngine
from intelligence.alerts import AlertEngine
from intelligence.signal_store import SignalStoreEngine
from intelligence.signal_analytics import SignalAnalyticsEngine


@pytest.mark.asyncio
class TestPhase4_2Engines:

    async def test_signal_state_engine(self):
        """Test Signal State Engine transitions."""
        session_factory = MagicMock()
        engine = SignalStateEngine(session_factory)
        
        assert hasattr(engine, "process_latest")
        assert hasattr(engine, "transition_state")
        assert "PENDING" in engine.VALID_TRANSITIONS

    async def test_trade_lifecycle_engine(self):
        """Test Trade Lifecycle Engine."""
        session_factory = MagicMock()
        engine = TradeLifecycleEngine(session_factory)
        
        assert hasattr(engine, "process_latest")
        assert hasattr(engine, "_persist_record")
        assert engine.max_pending_age_minutes > 0

    async def test_execution_filter_engine(self):
        """Test Execution Filter Engine."""
        session_factory = MagicMock()
        engine = ExecutionFilterEngine(session_factory)
        
        assert hasattr(engine, "process_latest")
        assert hasattr(engine, "_persist_record")
        assert engine.max_acceptable_spread_bps > 0.0

    async def test_alert_engine(self):
        """Test Alert Engine."""
        session_factory = MagicMock()
        engine = AlertEngine(session_factory)
        
        assert hasattr(engine, "process_latest")
        assert hasattr(engine, "_dispatch_alert")

    async def test_signal_store_engine(self):
        """Test Signal Store Engine."""
        session_factory = MagicMock()
        engine = SignalStoreEngine(session_factory)
        
        assert hasattr(engine, "process_latest")
        assert hasattr(engine, "_persist_record")

    async def test_signal_analytics_engine(self):
        """Test Signal Analytics Engine."""
        session_factory = MagicMock()
        engine = SignalAnalyticsEngine(session_factory)
        
        assert hasattr(engine, "process_latest")
        assert hasattr(engine, "_persist_record")
