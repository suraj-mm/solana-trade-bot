"""
PostgreSQL database connection manager and repository layer.

Handles connection pool management, transactional sessions, schema initialization,
and database persistence with atomic UPSERT logic to prevent duplicates.
"""
from __future__ import annotations

import logging
from contextlib import contextmanager
from typing import Any, Generator

import pandas as pd
from sqlalchemy import create_engine, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from project.config.config import DATABASE_URL
from project.database.models import Base, SolFeatures, SolOhlcv

logger = logging.getLogger(__name__)

# Global engine and session factory
engine: Engine | None = None
SessionLocal: sessionmaker | None = None


def _create_engine() -> Engine:
    """
    Create SQLAlchemy engine with PostgreSQL connection pool.

    Configures:
    - UTC timezone for all queries
    - Connection pool pre-ping to detect stale connections
    - Connection recycle every hour
    - Future flag for SQLAlchemy 2.0 behavior

    Returns:
        Configured SQLAlchemy Engine
    """
    return create_engine(
        DATABASE_URL,
        future=True,
        pool_pre_ping=True,
        pool_recycle=3600,  # Recycle connections hourly
        connect_args={"options": "-c timezone=utc"} if "postgresql" in DATABASE_URL else {},
        echo=False,  # Set to True for SQL debugging
    )


def _initialize_session() -> None:
    """Initialize global engine and session factory (singleton pattern)."""
    global engine, SessionLocal
    if engine is None:
        engine = _create_engine()
        SessionLocal = sessionmaker(bind=engine, expire_on_commit=False, future=True)
        # Obfuscate credentials when logging
        obfuscated_url = DATABASE_URL
        if "@" in DATABASE_URL:
            prefix, suffix = DATABASE_URL.split("@", 1)
            db_type = prefix.split("://", 1)[0]
            obfuscated_url = f"{db_type}://****:****@{suffix}"
        logger.info("Database engine initialized with URL: %s", obfuscated_url)


def init_db() -> None:
    """
    Initialize database schema.

    Creates all tables defined in ORM models if they don't exist.
    Safe to call multiple times.
    """
    _initialize_session()
    assert engine is not None, "Engine failed to initialize"
    Base.metadata.create_all(bind=engine)
    logger.info("Database schema initialized.")


@contextmanager
def get_session() -> Generator[Session, None, None]:
    """
    Context manager for database sessions.

    Ensures proper session lifecycle: create -> use -> commit/rollback -> close.

    Yields:
        SQLAlchemy Session
    """
    _initialize_session()
    assert SessionLocal is not None, "Session factory not initialized"

    session = SessionLocal()
    try:
        yield session
        session.commit()
    except SQLAlchemyError as exc:
        session.rollback()
        logger.error("Database error, rolling back: %s", exc, exc_info=True)
        raise
    except Exception as exc:
        session.rollback()
        logger.error("Unexpected error in session, rolling back: %s", exc, exc_info=True)
        raise
    finally:
        session.close()


def _upsert_records(session: Session, model: Any, records: list[dict[str, Any]]) -> int:
    """
    Insert or update records with automatic duplicate handling.

    For PostgreSQL: uses native ON CONFLICT DO UPDATE for atomicity.
    Updates all non-key columns if composite key (timestamp, timeframe) exists.

    Args:
        session: Active SQLAlchemy session
        model: ORM model class (SolOhlcv or SolFeatures)
        records: List of dict records to upsert

    Returns:
        Number of records processed

    Raises:
        SQLAlchemyError: If database operation fails
    """
    if not records:
        return 0

    try:
        _initialize_session()
        assert engine is not None

        if engine.dialect.name == "postgresql":
            # PostgreSQL: Use native UPSERT for atomicity
            stmt = pg_insert(model).values(records)

            # Identify primary key columns
            primary_keys = {column.name for column in model.__table__.primary_key.columns}

            # Build update dict for non-key columns
            update_cols = {
                column.name: getattr(stmt.excluded, column.name)
                for column in model.__table__.columns
                if column.name not in primary_keys
            }

            # Execute: INSERT ON CONFLICT DO UPDATE
            stmt = stmt.on_conflict_do_update(index_elements=list(primary_keys), set_=update_cols)
            session.execute(stmt)
        else:
            # Fallback for other databases (e.g. SQLite for testing): MERGE via session.merge()
            for record in records:
                session.merge(model(**record))

        return len(records)

    except SQLAlchemyError as exc:
        logger.error("Failed to upsert %d %s records: %s", len(records), model.__tablename__, exc, exc_info=True)
        raise


def insert_ohlcv(records: list[dict[str, Any]]) -> int:
    """
    Insert or update OHLCV candle records.

    Deduplicates on (timestamp, timeframe) composite key.
    Updates existing candles if new data arrives.

    Args:
        records: List of OHLCV record dicts

    Returns:
        Number of records processed
    """
    if not records:
        return 0

    with get_session() as session:
        count = _upsert_records(session, SolOhlcv, records)
        logger.info("Inserted/updated %d OHLCV records.", count)
        return count


def insert_features(records: list[dict[str, Any]]) -> int:
    """
    Insert or update feature records (VWAP, ATR, RVOL).

    Args:
        records: List of feature record dicts

    Returns:
        Number of records processed
    """
    if not records:
        return 0

    with get_session() as session:
        count = _upsert_records(session, SolFeatures, records)
        logger.info("Inserted/updated %d feature records.", count)
        return count


def fetch_ohlcv_dataframe(timeframe: str, limit: int = 500) -> pd.DataFrame:
    """
    Fetch OHLCV candles as pandas DataFrame.

    Retrieves the most recent candles for a given timeframe,
    sorted chronologically ascending.

    Args:
        timeframe: Kline interval (e.g., '1m', '5m', '1h')
        limit: Maximum number of candles to fetch (default: 500)

    Returns:
        DataFrame with columns: timestamp, open, high, low, close, volume,
        trade_count, quote_asset_volume, taker_buy_base, taker_buy_quote
    """
    with get_session() as session:
        stmt = (
            select(SolOhlcv)
            .where(SolOhlcv.timeframe == timeframe)
            .order_by(SolOhlcv.timestamp.desc())
            .limit(limit)
        )
        result = session.execute(stmt).scalars().all()

    if not result:
        logger.warning("No OHLCV records found for timeframe: %s", timeframe)
        return pd.DataFrame()

    data = [
        {
            "timestamp": row.timestamp,
            "open": row.open,
            "high": row.high,
            "low": row.low,
            "close": row.close,
            "volume": row.volume,
            "trade_count": row.trade_count,
            "quote_asset_volume": row.quote_asset_volume,
            "taker_buy_base": row.taker_buy_base,
            "taker_buy_quote": row.taker_buy_quote,
        }
        for row in result
    ]

    frame = pd.DataFrame(data)
    frame = frame.sort_values("timestamp").reset_index(drop=True)
    logger.info("Fetched %d candles for timeframe %s", len(frame), timeframe)
    return frame


def fetch_features_dataframe(timeframe: str, limit: int = 500) -> pd.DataFrame:
    """
    Fetch computed feature records as pandas DataFrame.

    Args:
        timeframe: Kline interval
        limit: Maximum records to fetch

    Returns:
        DataFrame with columns: timestamp, vwap, atr_14, rvol
    """
    with get_session() as session:
        stmt = (
            select(SolFeatures)
            .where(SolFeatures.timeframe == timeframe)
            .order_by(SolFeatures.timestamp.desc())
            .limit(limit)
        )
        result = session.execute(stmt).scalars().all()

    if not result:
        return pd.DataFrame()

    data = [
        {
            "timestamp": row.timestamp,
            "vwap": row.vwap,
            "atr_14": row.atr_14,
            "rvol": row.rvol,
        }
        for row in result
    ]

    frame = pd.DataFrame(data)
    return frame.sort_values("timestamp").reset_index(drop=True)


def get_candle_count(timeframe: str) -> int:
    """
    Get total candle count for a timeframe.

    Args:
        timeframe: Kline interval

    Returns:
        Total number of candles stored
    """
    with get_session() as session:
        count = session.query(SolOhlcv).filter(SolOhlcv.timeframe == timeframe).count()
        logger.info("Found %d candles for timeframe %s", count, timeframe)
        return count
