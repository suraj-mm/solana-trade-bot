"""
Unit tests for database layer - models, upsert logic, and queries.

Tests:
- ORM model definitions
- UPSERT deduplication (composite key handling)
- DataFrame conversion
- Session management
"""
from __future__ import annotations

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from database.models import Base, SolFeatures, SolOhlcv
from database.repository import _upsert_records, engine as repository_engine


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


def test_duplicate_ohlcv_insertion() -> None:
    """Test UPSERT deduplication: duplicate keys should update, not insert."""
    # Create in-memory SQLite database for testing
    engine = create_engine("sqlite:///:memory:", future=True)
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(bind=engine, expire_on_commit=False, future=True)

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
    # (simulates data correction)
    second = {**first, "close": 51.5}

    original_engine = repository_engine

    try:
        # Temporarily swap engine for testing
        from database import repository

        repository.engine = engine

        with SessionLocal() as session:
            # Insert first record
            _upsert_records(session, SolOhlcv, [first])
            session.commit()

            # Insert second record with same key
            _upsert_records(session, SolOhlcv, [second])
            session.commit()

        # Verify only one record exists with updated close price
        with SessionLocal() as session:
            rows = session.execute(select(SolOhlcv)).scalars().all()
            assert len(rows) == 1, "Should have exactly one record (deduplicated)"
            assert rows[0].close == 51.5, "Close price should be updated"

    finally:
        # Restore original engine
        if original_engine is not None:
            from database import repository as repo_module

            repo_module.engine = original_engine


def test_multiple_records_insertion() -> None:
    """Test inserting multiple records in batch."""
    engine = create_engine("sqlite:///:memory:", future=True)
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(bind=engine, expire_on_commit=False, future=True)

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

    original_engine = repository_engine

    try:
        from database import repository

        repository.engine = engine

        with SessionLocal() as session:
            count = _upsert_records(session, SolOhlcv, records)
            session.commit()
            assert count == 5, "Should insert 5 records"

        with SessionLocal() as session:
            rows = session.execute(select(SolOhlcv)).scalars().all()
            assert len(rows) == 5, "All records should be persisted"

    finally:
        if original_engine is not None:
            from database import repository as repo_module

            repo_module.engine = original_engine


def test_features_insertion() -> None:
    """Test feature record insertion."""
    engine = create_engine("sqlite:///:memory:", future=True)
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(bind=engine, expire_on_commit=False, future=True)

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

    original_engine = repository_engine

    try:
        from database import repository

        repository.engine = engine

        with SessionLocal() as session:
            count = _upsert_records(session, SolFeatures, feature_records)
            session.commit()
            assert count == 2, "Should insert 2 feature records"

        with SessionLocal() as session:
            rows = session.execute(select(SolFeatures)).scalars().all()
            assert len(rows) == 2, "All feature records should persist"
            assert rows[0].vwap == 50.5

    finally:
        if original_engine is not None:
            from database import repository as repo_module

            repo_module.engine = original_engine


def test_empty_batch_insertion() -> None:
    """Test that empty batch returns gracefully."""
    engine = create_engine("sqlite:///:memory:", future=True)
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(bind=engine, expire_on_commit=False, future=True)

    original_engine = repository_engine

    try:
        from database import repository

        repository.engine = engine

        with SessionLocal() as session:
            count = _upsert_records(session, SolOhlcv, [])
            assert count == 0, "Empty batch should return 0"

    finally:
        if original_engine is not None:
            from database import repository as repo_module

            repo_module.engine = original_engine

