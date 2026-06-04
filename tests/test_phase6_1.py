"""
Unit tests for Phase 6.1 AI Ranking and Adaptive Intelligence Layer.
"""
import pytest
from unittest.mock import MagicMock, AsyncMock

def get_mock_session_factory():
    session = AsyncMock()
    session_factory = MagicMock()
    session_factory.return_value.__aenter__.return_value = session
    return session_factory

from ai.feature_vector import FeatureVectorEngine
from ai.label_generator import LabelGeneratorEngine
from ai.probability_engine import ProbabilityEngine
from ai.calibration import CalibrationEngine


@pytest.mark.asyncio
class TestPhase6_1Engines:

    async def test_feature_vector_engine(self):
        session_factory = get_mock_session_factory()
        engine = FeatureVectorEngine(session_factory)
        
        raw = {
            "oi_delta": 4.5,
            "cvd": -100.2
        }
        
        feature_id = await engine.generate_vector("sig-123", 1234567890, raw)
        assert feature_id is not None
        assert isinstance(feature_id, str)

    async def test_label_generator_engine(self):
        session_factory = get_mock_session_factory()
        engine = LabelGeneratorEngine(session_factory)
        
        # Test A+ WIN label
        label_id = await engine.generate_labels("sig-123", "WIN", 50.0, 2.5, -0.1)
        assert label_id is not None
        
        # Test BREAKEVEN label
        label_id = await engine.generate_labels("sig-456", "BREAKEVEN", 0.0, 0.0, -1.0)
        assert label_id is not None

    async def test_probability_engine(self):
        session_factory = get_mock_session_factory()
        engine = ProbabilityEngine(session_factory)
        
        result = await engine.evaluate_signal("sig-123", {"oi_delta": 4.5}, "model-123")
        assert "prob_win" in result
        assert "predicted_quality" in result

    async def test_calibration_engine(self):
        session_factory = get_mock_session_factory()
        engine = CalibrationEngine(session_factory)
        
        await engine.evaluate_calibration("model-123")
        # Should not raise exception
        assert True
