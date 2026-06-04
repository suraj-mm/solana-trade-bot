"""
Unit tests for Phase 3.2 Structural Confluence & Decision Intelligence Layer.
"""
import pytest
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock
from intelligence.orderblocks import OrderBlockEngine
from intelligence.pd_array import PDArrayEngine
from intelligence.trend_state import TrendStateEngine
from intelligence.structure_confluence import ConfluenceEngine
from intelligence.structure_store import StructureStoreEngine


@pytest.mark.asyncio
class TestPhase3_2Engines:

    async def test_orderblock_engine(self):
        """Test Order Block Engine."""
        session_factory = MagicMock()
        engine = OrderBlockEngine(session_factory)
        
        assert hasattr(engine, "process_latest")
        assert hasattr(engine, "_check_new_orderblock")
        assert hasattr(engine, "_check_mitigation")

    async def test_pd_array_engine(self):
        """Test PD Array Engine."""
        session_factory = MagicMock()
        engine = PDArrayEngine(session_factory)
        
        assert hasattr(engine, "process_latest")
        assert hasattr(engine, "_persist_record")

    async def test_trend_state_engine(self):
        """Test Trend State Engine."""
        session_factory = MagicMock()
        engine = TrendStateEngine(session_factory)
        
        assert hasattr(engine, "process_latest")
        assert hasattr(engine, "_persist_record")

    async def test_confluence_engine(self):
        """Test Structural Confluence Engine."""
        session_factory = MagicMock()
        engine = ConfluenceEngine(session_factory)
        
        assert hasattr(engine, "process_latest")
        assert hasattr(engine, "_persist_record")
        assert engine.max_score == sum(engine.weights.values())

    async def test_structure_store_engine(self):
        """Test Structural Event Store Engine."""
        session_factory = MagicMock()
        engine = StructureStoreEngine(session_factory)
        
        assert hasattr(engine, "process_latest")
        assert hasattr(engine, "_persist_event")
