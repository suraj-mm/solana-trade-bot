"""
Unit tests for Phase 5.2 Advanced Research, Edge Validation, and Strategy Governance.
"""
import pytest
from unittest.mock import MagicMock, AsyncMock
from fastapi.testclient import TestClient

from research.structure_analytics import StructureAnalyticsEngine
from research.monte_carlo import MonteCarloEngine
from research.parameter_optimizer import HyperparameterEngine
from research.walk_forward import WalkForwardEngine
from research.signal_quality import SignalQualityEngine
from research.kill_switch import KillSwitchEngine
from research.analytics_api import app, get_db


@pytest.mark.asyncio
class TestPhase5_2Engines:

    async def test_structure_analytics_engine(self):
        session_factory = MagicMock()
        engine = StructureAnalyticsEngine(session_factory)
        assert hasattr(engine, "analyze_structures")

    async def test_monte_carlo_engine(self):
        session_factory = MagicMock()
        engine = MonteCarloEngine(session_factory)
        assert hasattr(engine, "run_simulation")

    async def test_hyperparameter_engine(self):
        session_factory = MagicMock()
        engine = HyperparameterEngine(session_factory)
        assert hasattr(engine, "register_optimization_run")

    async def test_walk_forward_engine(self):
        session_factory = MagicMock()
        engine = WalkForwardEngine(session_factory)
        assert hasattr(engine, "register_walk_forward_run")

    async def test_signal_quality_engine(self):
        session_factory = MagicMock()
        engine = SignalQualityEngine(session_factory)
        
        # Test logical tiering
        tier = await engine.rank_signal("test-sig", 0.6, 85.0)
        assert tier == "A+"
        
        tier = await engine.rank_signal("test-sig", -0.1, 50.0)
        assert tier == "LOW"

    async def test_kill_switch_engine(self):
        session_factory = MagicMock()
        engine = KillSwitchEngine(session_factory)
        
        # Drawdown > 15% should DISABLE
        status = await engine.evaluate_strategy_health("test_strat", 16.0, 0.5)
        assert status == "DISABLED"
        
        # Expectancy < 0 should RESTRICT
        status = await engine.evaluate_strategy_health("test_strat", 5.0, -0.1)
        assert status == "RESTRICTED"
        
        # Drawdown > 10.5% (70% of 15) should WARNING
        status = await engine.evaluate_strategy_health("test_strat", 11.0, 0.5)
        assert status == "WARNING"
        
        # Healthy
        status = await engine.evaluate_strategy_health("test_strat", 2.0, 0.5)
        assert status == "SAFE"


def test_analytics_api():
    async def override_get_db():
        session = AsyncMock()
        yield session

    app.dependency_overrides[get_db] = override_get_db
    
    client = TestClient(app)
    
    # Test health check
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "analytics_api"}
    
    # Test secure endpoint without key
    response = client.get("/api/v1/strategy/status/test")
    assert response.status_code == 403
