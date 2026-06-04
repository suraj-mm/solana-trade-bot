"""
Unit tests for Phase 4.1 Signal Context & Risk Decision Layer.
"""
import pytest
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock
from intelligence.signal_context import SignalContextEngine
from intelligence.trade_candidates import TradeCandidateEngine
from intelligence.signal_scoring import SignalScoringEngine
from intelligence.risk_engine import RiskEngine
from intelligence.signal_validator import SignalValidationEngine


@pytest.mark.asyncio
class TestPhase4_1Engines:

    async def test_signal_context_engine(self):
        """Test Signal Context Engine."""
        session_factory = MagicMock()
        engine = SignalContextEngine(session_factory)
        
        assert hasattr(engine, "process_latest")
        assert hasattr(engine, "_persist_record")

    async def test_trade_candidate_engine(self):
        """Test Trade Candidate Engine."""
        session_factory = MagicMock()
        engine = TradeCandidateEngine(session_factory)
        
        assert hasattr(engine, "process_latest")
        assert hasattr(engine, "_evaluate_candidate")
        assert hasattr(engine, "_persist_record")

    async def test_signal_scoring_engine(self):
        """Test Signal Scoring Engine."""
        session_factory = MagicMock()
        engine = SignalScoringEngine(session_factory)
        
        assert hasattr(engine, "process_latest")
        assert hasattr(engine, "_persist_record")
        assert "TREND" in engine.base_weights

    async def test_risk_engine(self):
        """Test Risk Engine."""
        session_factory = MagicMock()
        engine = RiskEngine(session_factory)
        
        assert hasattr(engine, "process_latest")
        assert hasattr(engine, "_persist_record")
        assert engine.base_atr_multiplier > 0

    async def test_signal_validation_engine(self):
        """Test Signal Validation Engine."""
        session_factory = MagicMock()
        engine = SignalValidationEngine(session_factory)
        
        assert hasattr(engine, "process_latest")
        assert hasattr(engine, "_persist_record")
