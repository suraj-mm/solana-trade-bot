"""
Unit tests for database layer - models, upsert logic, and queries.

Uses an in-memory SQLite instance to test database actions in isolation.
"""
from __future__ import annotations

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from project.database.models import Base, SolFeatures, SolOhlcv
from project.database import db


@pytest.fixture
def mock_db():
    """Fixture to create an in-memory SQLite database and patch project.database.db."""
    engine = create_engine("sqlite:///:memory:", future=True)
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(bind=engine, expire_on_commit=False, future=True)
    
    # Store original values
    original_engine = db.engine
    original_session_local = db.SessionLocal
    
    # Swap with mocked SQLite
    db.engine = engine
    db.SessionLocal = SessionLocal
    
    yield engine, SessionLocal
    
    # Restore original values
    db.engine = original_engine
    db.SessionLocal = original_session_local


def test_sol_ohlcv_model() -> None:
    """Test SolOhlcv ORM model creation and attributes."""
    record = SolOhlcv(
        timestamp=1622505600000,
        timeframe="1m",
        open=50.0,
        high=52.0,
        low=49.5,
        close=51.5,
        volume=10000.0,
        trade_count=100,
        quote_asset_volume=500000.0,
        taker_buy_base=5000.0,
        taker_buy_quote=250000.0,
    )

    assert record.timestamp == 1622505600000
    assert record.timeframe == "1m"
    assert record.close == 51.5
    assert record.volume == 10000.0
    assert record.trade_count == 100


def test_sol_features_model() -> None:
    """Test SolFeatures ORM model."""
    record = SolFeatures(
        timestamp=1622505600000,
        timeframe="1m",
        vwap=50.5,
        atr_14=1.2,
        rvol=1.05,
    )

    assert record.timestamp == 1622505600000
    assert record.timeframe == "1m"
    assert record.vwap == 50.5
    assert record.atr_14 == 1.2
    assert record.rvol == 1.05


def test_duplicate_ohlcv_insertion(mock_db) -> None:
    """Test UPSERT deduplication: duplicate keys should update, not insert."""
    engine, SessionLocal = mock_db

    # First record
    first = {
        "timestamp": 1000,
        "timeframe": "1m",
        "open": 50.0,
        "high": 52.0,
        "low": 49.5,
        "close": 51.0,
        "volume": 10000.0,
        "trade_count": 100,
        "quote_asset_volume": 500000.0,
        "taker_buy_base": 5000.0,
        "taker_buy_quote": 250000.0,
    }

    # Second record with same timestamp/timeframe but different close price
    # (simulates data correction/update)
    second = {**first, "close": 51.5}

    # Insert first record
    db.insert_ohlcv([first])

    # Insert second record with same key
    db.insert_ohlcv([second])

    # Verify only one record exists with updated close price
    with SessionLocal() as session:
        rows = session.execute(select(SolOhlcv)).scalars().all()
        assert len(rows) == 1, "Should have exactly one record (deduplicated)"
        assert rows[0].close == 51.5, "Close price should be updated"


def test_multiple_records_insertion(mock_db) -> None:
    """Test inserting multiple records in batch."""
    engine, SessionLocal = mock_db

    records = [
        {
            "timestamp": 1000 + i * 60000,
            "timeframe": "1m",
            "open": 50.0 + i,
            "high": 52.0 + i,
            "low": 49.5 + i,
            "close": 51.0 + i,
            "volume": 10000.0,
            "trade_count": 100,
            "quote_asset_volume": 500000.0,
            "taker_buy_base": 5000.0,
            "taker_buy_quote": 250000.0,
        }
        for i in range(5)
    ]

    count = db.insert_ohlcv(records)
    assert count == 5, "Should insert 5 records"

    with SessionLocal() as session:
        rows = session.execute(select(SolOhlcv)).scalars().all()
        assert len(rows) == 5, "All records should be persisted"


def test_features_insertion(mock_db) -> None:
    """Test feature record insertion."""
    engine, SessionLocal = mock_db

    feature_records = [
        {
            "timestamp": 1000,
            "timeframe": "1m",
            "vwap": 50.5,
            "atr_14": 1.2,
            "rvol": 1.05,
        },
        {
            "timestamp": 60000,
            "timeframe": "1m",
            "vwap": 51.0,
            "atr_14": 1.3,
            "rvol": 1.1,
        },
    ]

    count = db.insert_features(feature_records)
    assert count == 2, "Should insert 2 feature records"

    with SessionLocal() as session:
        rows = session.execute(select(SolFeatures)).scalars().all()
        assert len(rows) == 2, "All feature records should persist"
        assert rows[0].vwap == 50.5


def test_empty_batch_insertion(mock_db) -> None:
    """Test that empty batch returns gracefully."""
    engine, SessionLocal = mock_db
    count = db.insert_ohlcv([])
    assert count == 0, "Empty batch should return 0"
