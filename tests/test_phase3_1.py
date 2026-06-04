"""
Unit tests for Phase 3.1 Market Structure & Liquidity Intelligence Layer.
"""
import pytest
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock
from intelligence.structure import SwingStructureEngine
from intelligence.bos import BOSEngine
from intelligence.choch import CHOCHEngine
from intelligence.liquidity import LiquidityEngine
from intelligence.sweeps import SweepsEngine
from intelligence.fvg import FVGEngine


@pytest.mark.asyncio
class TestPhase3_1Engines:

    async def test_swing_structure_engine(self):
        """Test Swing Structure Engine detection logic."""
        session_factory = MagicMock()
        engine = SwingStructureEngine(session_factory)
        engine._handle_swing = AsyncMock()

        # Mock database results could be placed here to test threshold logic
        # For simplicity of this stub, we just verify initialization and method signatures.
        assert engine.max_retries == 3
        assert hasattr(engine, "process_latest")

    async def test_bos_engine(self):
        """Test Break of Structure Engine."""
        session_factory = MagicMock()
        engine = BOSEngine(session_factory)
        
        assert hasattr(engine, "process_latest")
        assert hasattr(engine, "_validate_and_persist_bos")

    async def test_choch_engine(self):
        """Test Change of Character Engine."""
        session_factory = MagicMock()
        engine = CHOCHEngine(session_factory)
        
        assert hasattr(engine, "process_latest")
        assert hasattr(engine, "_validate_and_persist_choch")

    async def test_liquidity_engine(self):
        """Test Liquidity Engine."""
        session_factory = MagicMock()
        engine = LiquidityEngine(session_factory)
        
        assert hasattr(engine, "process_latest")
        assert hasattr(engine, "_update_liquidity")

    async def test_sweeps_engine(self):
        """Test Liquidity Sweeps Engine."""
        session_factory = MagicMock()
        engine = SweepsEngine(session_factory)
        
        assert hasattr(engine, "process_latest")
        assert hasattr(engine, "_validate_and_persist_sweep")

    async def test_fvg_engine(self):
        """Test Fair Value Gap Engine."""
        session_factory = MagicMock()
        engine = FVGEngine(session_factory)
        
        assert hasattr(engine, "process_latest")
        assert hasattr(engine, "_check_new_fvg")
        assert hasattr(engine, "_check_mitigation")
