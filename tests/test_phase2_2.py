"""
Unit tests for Phase 2.2 Market Context + Feature Intelligence Layer.

Covers:
1. SessionEngine (bounds, transitions, overlaps, dynamic scaling, persistence)
2. RegimeEngine (classification, confidence scores, persistence)
3. FeatureStoreEngine (alignment, validation, persistence, retrieval APIs)
"""
from __future__ import annotations

from datetime import datetime, timezone, timedelta
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from intelligence.session import SessionEngine
from intelligence.regime import RegimeEngine, REGIME_TRENDING, REGIME_RANGING, REGIME_VOLATILE, REGIME_LOW_VOL
from intelligence.feature_store import FeatureStoreEngine


@pytest.fixture
def mock_session() -> AsyncMock:
    """Mock database AsyncSession."""
    session = AsyncMock(spec=AsyncSession)
    session.execute = AsyncMock()
    session.commit = AsyncMock()
    return session


@pytest.fixture
def mock_session_factory(mock_session) -> MagicMock:
    """Mock sessionmaker factory that supports async context manager style."""
    factory = MagicMock()
    
    # Enable async with factory() as session
    context_manager = MagicMock()
    context_manager.__aenter__ = AsyncMock(return_value=mock_session)
    context_manager.__aexit__ = AsyncMock(return_value=None)
    
    factory.return_value = context_manager
    return factory


class TestSessionEngine:
    """Tests for SessionEngine."""

    def test_get_active_sessions(self) -> None:
        """Test standard active trading session hour boundaries."""
        # Hour 2 UTC: ASIA active
        ts_asia = datetime(2026, 5, 28, 2, 0, tzinfo=timezone.utc)
        active = SessionEngine.get_active_sessions(ts_asia)
        names = [s["name"] for s in active]
        assert "ASIA" in names
        assert "LONDON" not in names
        assert "NEW_YORK" not in names

        # Hour 7 UTC: ASIA and LONDON overlap
        ts_overlap = datetime(2026, 5, 28, 7, 30, tzinfo=timezone.utc)
        active = SessionEngine.get_active_sessions(ts_overlap)
        names = [s["name"] for s in active]
        assert "ASIA" in names
        assert "LONDON" in names

        # Hour 15 UTC: LONDON and NEW_YORK overlap
        ts_ny_ldn = datetime(2026, 5, 28, 15, 0, tzinfo=timezone.utc)
        active = SessionEngine.get_active_sessions(ts_ny_ldn)
        names = [s["name"] for s in active]
        assert "LONDON" in names
        assert "NEW_YORK" in names

        # Hour 23 UTC: BRIDGE hour (no active formal session definitions)
        ts_bridge = datetime(2026, 5, 28, 23, 0, tzinfo=timezone.utc)
        active = SessionEngine.get_active_sessions(ts_bridge)
        assert len(active) == 0

    def test_detect_overlap(self) -> None:
        """Test overlap flag detection."""
        single_sess = [{"name": "ASIA"}]
        assert SessionEngine.detect_overlap(single_sess) is False

        multi_sess = [{"name": "LONDON"}, {"name": "NEW_YORK"}]
        assert SessionEngine.detect_overlap(multi_sess) is True

    def test_detect_transition(self, mock_session_factory) -> None:
        """Test session transitions are detected correctly."""
        engine = SessionEngine(mock_session_factory)
        
        # First call sets state, should return False
        assert engine.detect_transition("ASIA") is False
        # Same session, should return False
        assert engine.detect_transition("ASIA") is False
        # Transition to LONDON, should return True
        assert engine.detect_transition("LONDON") is True
        # Same session, should return False
        assert engine.detect_transition("LONDON") is False

    @pytest.mark.asyncio
    async def test_compute_session_metrics(self, mock_session, mock_session_factory) -> None:
        """Test session metrics computation and volume scaling."""
        engine = SessionEngine(mock_session_factory)
        
        # Mock historical rolling volume query
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = [100.0, 120.0, 80.0, 100.0]
        mock_session.execute.return_value = mock_result

        ts = datetime(2026, 5, 28, 15, 0, tzinfo=timezone.utc)  # NY & LONDON active
        metrics = await engine.compute_session_metrics(ts, current_volume=160.0)

        assert metrics["timestamp"] == int(ts.timestamp() * 1000)
        assert "NEW_YORK" in metrics["session_name"]
        assert "LONDON" in metrics["session_name"]
        assert metrics["overlap_flag"] is True
        assert metrics["liquidity_regime"] == "EXPANSION"  # 160 > 1.5 * 100

    @pytest.mark.asyncio
    async def test_persist_session_data(self, mock_session, mock_session_factory) -> None:
        """Test persistence of session metrics."""
        engine = SessionEngine(mock_session_factory)
        record = {
            "timestamp": 1622505600000,
            "session_name": "ASIA",
            "session_strength": 1.25,
            "overlap_flag": False,
            "transition_flag": True,
        }

        success = await engine.persist_session_data(record)
        assert success is True
        assert mock_session.execute.called
        assert mock_session.commit.called


class TestRegimeEngine:
    """Tests for RegimeEngine."""

    def test_classify_regime(self) -> None:
        """Test market regime classification rules."""
        # Trending: ADX > 25, RVOL > 1.2
        assert RegimeEngine.classify_regime(atr=1.0, adx=28, vol_pct=70, rvol=1.3) == REGIME_TRENDING
        
        # Ranging: ADX < 18, RVOL < 1.1, vol_pct < 60
        assert RegimeEngine.classify_regime(atr=0.8, adx=15, vol_pct=40, rvol=0.9) == REGIME_RANGING

        # Volatile: ATR > 1.5, RVOL > 1.5
        assert RegimeEngine.classify_regime(atr=1.8, adx=20, vol_pct=85, rvol=1.6) == REGIME_VOLATILE

        # Low Vol: ATR < 0.7, RVOL < 0.8
        assert RegimeEngine.classify_regime(atr=0.5, adx=12, vol_pct=10, rvol=0.6) == REGIME_LOW_VOL

    def test_compute_confidence(self, mock_session) -> None:
        """Test regime confidence score calculation."""
        engine = RegimeEngine(mock_session)
        conf_trend = engine.compute_confidence(atr=1.0, adx=30, vol_pct=80, rvol=1.4, regime=REGIME_TRENDING)
        assert 0.1 <= conf_trend <= 1.0

        conf_range = engine.compute_confidence(atr=0.8, adx=14, vol_pct=30, rvol=0.9, regime=REGIME_RANGING)
        assert 0.1 <= conf_range <= 1.0

    @pytest.mark.asyncio
    async def test_persist(self, mock_session) -> None:
        """Test regime record persistence."""
        engine = RegimeEngine(mock_session)
        record = {
            "timestamp": 1622505600000,
            "market_regime": "TRENDING",
            "atr": 1.2,
            "adx": 28.5,
            "volatility_percentile": 75.0,
            "rvol": 1.35,
            "confidence_score": 0.85,
            "created_at": datetime.now(timezone.utc),
        }

        await engine.persist(record)
        assert mock_session.execute.called
        assert mock_session.commit.called


class TestFeatureStoreEngine:
    """Tests for FeatureStoreEngine."""

    def test_align_features(self, mock_session) -> None:
        """Test feature dictionary alignment."""
        engine = FeatureStoreEngine(mock_session)
        ohlcv_dict = {"open": 50.0, "high": 51.0, "low": 49.0, "close": 50.5, "volume": 1000.0}
        indicator_dict = {"vwap": 50.2, "atr": 1.1, "rvol": 1.05}
        session_dict = {"session_strength": 1.5, "market_regime": "RANGING"}

        aligned = engine.align_features([ohlcv_dict, indicator_dict, session_dict])

        assert aligned["open"] == 50.0
        assert aligned["vwap"] == 50.2
        assert aligned["session_strength"] == 1.5
        assert aligned["market_regime"] == "RANGING"

    @pytest.mark.asyncio
    async def test_persist(self, mock_session) -> None:
        """Test aligned feature record persistence."""
        engine = FeatureStoreEngine(mock_session)
        record = {
            "timestamp": 1622505600000,
            "open": 50.0,
            "high": 51.0,
            "low": 49.0,
            "close": 50.5,
            "volume": 1000.0,
            "vwap": 50.2,
            "atr": 1.1,
            "rvol": 1.05,
            "open_interest": 50000000.0,
            "oi_delta": 10000.0,
            "oi_velocity": 166.0,
            "funding": 0.0001,
            "funding_delta": 0.0,
            "funding_momentum": 0.0,
            "cvd": 12000.0,
            "delta_volume": 1500.0,
            "orderbook_imbalance": 0.55,
            "bid_pressure": 1.2,
            "ask_pressure": 0.9,
            "session_strength": 1.5,
            "market_regime": "TRENDING",
            "feature_version": 1,
            "created_at": datetime.now(timezone.utc),
        }

        await engine.persist(record)
        assert mock_session.execute.called
        assert mock_session.commit.called

    @pytest.mark.asyncio
    async def test_feature_retrieval_apis(self, mock_session) -> None:
        """Test get_latest_features and get_features_range query methods."""
        engine = FeatureStoreEngine(mock_session)

        # Mock database results
        mock_result = MagicMock()
        mock_record = MagicMock()
        mock_record.timestamp = 1622505600000
        mock_record.feature_version = 1
        for col in ["open", "high", "low", "close", "volume", "vwap", "atr", "rvol", 
                    "open_interest", "oi_delta", "oi_velocity", "funding", "funding_delta", 
                    "funding_momentum", "cvd", "delta_volume", "orderbook_imbalance", 
                    "bid_pressure", "ask_pressure", "session_strength", "market_regime"]:
            setattr(mock_record, col, None)
        mock_record.created_at = datetime.now(timezone.utc)
        mock_result.scalars.return_value.all.return_value = [mock_record]
        mock_session.execute.return_value = mock_result

        latest = await engine.get_latest_features(limit=5)
        assert len(latest) == 1
        assert latest[0]["timestamp"] == 1622505600000

        ranged = await engine.get_features_range(
            start_time=datetime.now() - timedelta(hours=1),
            end_time=datetime.now()
        )
        assert len(ranged) == 1
        assert ranged[0]["timestamp"] == 1622505600000
