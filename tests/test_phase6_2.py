"""
Unit tests for Phase 6.2 AI Governance, Regime Adaptation & Model Monitoring.
"""
import pytest
from unittest.mock import MagicMock, AsyncMock

def get_mock_session_factory():
    session = AsyncMock()
    session_factory = MagicMock()
    session_factory.return_value.__aenter__.return_value = session
    return session_factory

from ai.regime_ai import RegimeAwareAIEngine
from ai.session_ai import SessionAwareAIEngine
from ai.online_monitor import OnlineLearningMonitor
from ai.ensemble import EnsembleEngine
from ai.signal_ranker import SignalRanker
from ai.explainability import ExplainabilityEngine
from ai.ai_analytics import AiAnalyticsEngine


@pytest.mark.asyncio
class TestPhase6_2Engines:

    async def test_regime_aware_engine(self):
        session_factory = get_mock_session_factory()
        engine = RegimeAwareAIEngine(session_factory)
        
        result = await engine.evaluate_regime_signal(1234567890, {}, "VOLATILE")
        assert result["regime"] == "VOLATILE"
        assert "model_version" in result
        
    async def test_session_aware_engine(self):
        session_factory = get_mock_session_factory()
        engine = SessionAwareAIEngine(session_factory)
        
        result = await engine.evaluate_session_signal(1234567890, {}, "ASIA")
        assert result["session_name"] == "ASIA"
        assert "model_version" in result
        
    async def test_online_monitor(self):
        session_factory = get_mock_session_factory()
        engine = OnlineLearningMonitor(session_factory)
        
        # Test drift checking logic
        is_alert = await engine.check_drift("model-123", 1234567890, {})
        assert isinstance(is_alert, bool)

    async def test_ensemble_engine(self):
        session_factory = get_mock_session_factory()
        engine = EnsembleEngine(session_factory)
        
        predictions = [
            {"model_id": "xgboost_v1", "prob_win": 0.8, "expected_rr": 2.5},
            {"model_id": "lightgbm_v1", "prob_win": 0.6, "expected_rr": 1.5}
        ]
        
        result = await engine.aggregate_predictions("sig-123", 1234567890, predictions)
        assert result["final_prob_win"] > 0
        assert len(result["constituent_models"]) == 2

    async def test_signal_ranker(self):
        session_factory = get_mock_session_factory()
        engine = SignalRanker(session_factory)
        
        ensemble_data = {"final_prob_win": 0.85, "final_expected_rr": 3.0}
        
        # Should be A+
        result = await engine.rank_signal("sig-123", 1234567890, ensemble_data, "GOOD", "GOOD")
        assert result["final_rank"] == "A+"
        
        # Should be demoted to B because of poor regime fit
        result_demoted = await engine.rank_signal("sig-123", 1234567890, ensemble_data, "POOR", "GOOD")
        assert result_demoted["final_rank"] == "B"

    async def test_explainability_engine(self):
        session_factory = get_mock_session_factory()
        engine = ExplainabilityEngine(session_factory)
        
        result = await engine.generate_explanation("sig-123", "model-123", {})
        assert "explanation_text" in result
        assert "oi" in result["explanation_text"].lower()

    async def test_ai_analytics_engine(self):
        session_factory = get_mock_session_factory()
        engine = AiAnalyticsEngine(session_factory)
        
        result = await engine.generate_performance_report("model-123", 1234567890)
        assert "accuracy" in result
        assert "roc_auc" in result
