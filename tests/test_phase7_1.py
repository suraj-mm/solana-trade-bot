"""
Unit tests for Phase 7.1 Decision Operating System.
"""
import pytest
from unittest.mock import MagicMock, AsyncMock

def get_mock_session_factory():
    session = AsyncMock()
    session_factory = MagicMock()
    session_factory.return_value.__aenter__.return_value = session
    return session_factory

from dos.executive_decision import ExecutiveDecisionLayer
from dos.market_narrative import MarketNarrativeEngine
from dos.institutional_heatmap import InstitutionalHeatmap
from dos.signal_quality_terminal import SignalQualityTerminal
from dos.trade_replay import TradeReplaySystem
from dos.explainability_terminal import ExplainableAITerminal
from dos.risk_terminal import RiskCommandCenter


@pytest.mark.asyncio
class TestPhase7_1Engines:

    async def test_executive_decision(self):
        session_factory = get_mock_session_factory()
        engine = ExecutiveDecisionLayer(session_factory)
        
        result = await engine.generate_verdict("sig-123", 1234567890, "A+", 0.85, 3.0, "SAFE", "BULLISH")
        assert result["verdict"] == "HIGH_CONVICTION_LONG"
        
        result_critical = await engine.generate_verdict("sig-123", 1234567890, "A+", 0.85, 3.0, "CRITICAL", "BULLISH")
        assert result_critical["verdict"] == "AVOID_TRADING"

    async def test_market_narrative(self):
        session_factory = get_mock_session_factory()
        engine = MarketNarrativeEngine(session_factory)
        
        result = await engine.generate_narrative(1234567890, "TRENDING", "BULLISH", {"oi_increasing": True, "cvd_bullish": True})
        assert "expanding" in result["narrative_text"]
        assert "Open interest is increasing" in result["narrative_text"]

    async def test_institutional_heatmap(self):
        session_factory = get_mock_session_factory()
        engine = InstitutionalHeatmap(session_factory)
        
        result = await engine.register_zone(1234567890, 150.50, "LIQUIDITY_POOL", 100.0)
        assert result["intensity_score"] > 0.8
        assert result["zone_type"] == "LIQUIDITY_POOL"

    async def test_signal_quality_terminal(self):
        session_factory = get_mock_session_factory()
        engine = SignalQualityTerminal(session_factory)
        
        result = await engine.register_terminal_state("sig-123", 1234567890, "A", {"win_rate": 0.65, "sample_size": 150})
        assert result["reliability_score"] == 0.65
        assert result["current_rank"] == "A"

    async def test_trade_replay(self):
        session_factory = get_mock_session_factory()
        engine = TradeReplaySystem(session_factory)
        
        result = await engine.generate_replay("sig-123", 1234567890, {"trend": "UP"}, {"rank": "A+"})
        assert "market_structure" in result["reconstruction_data"]
        assert result["reconstruction_data"]["ai_reasoning"]["rank"] == "A+"

    async def test_explainable_ai(self):
        session_factory = get_mock_session_factory()
        engine = ExplainableAITerminal(session_factory)
        
        result = await engine.format_explanation("sig-123", 1234567890, 0.88, {"oi_expansion": 0.15, "random_feature": -0.05})
        assert "OI Expansion" in result["top_contributors"]
        assert "Random_feature" not in result["top_contributors"]

    async def test_risk_command_center(self):
        session_factory = get_mock_session_factory()
        engine = RiskCommandCenter(session_factory)
        
        result_safe = await engine.evaluate_system_risk(1234567890, 0.01, 0.2)
        assert result_safe["current_risk_state"] == "SAFE"
        
        result_critical = await engine.evaluate_system_risk(1234567890, 0.06, 0.9)
        assert result_critical["current_risk_state"] == "CRITICAL"
