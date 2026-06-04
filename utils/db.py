"""
Portable database utilities for BEYORA.

Provides dialect-agnostic upsert that works on both SQLite (dev) and
PostgreSQL (production) without requiring engine-level dialect detection
in every caller.
"""
from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import delete as sa_delete
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)


async def upsert(
    session: AsyncSession,
    model_class: Any,
    conflict_columns: list[str],
    values: dict[str, Any],
) -> None:
    """
    Portable async upsert for SQLAlchemy ORM models.

    On PostgreSQL: uses INSERT ... ON CONFLICT DO UPDATE.
    On SQLite (and everything else): uses DELETE then INSERT.

    Args:
        session:           Active async SQLAlchemy session.
        model_class:       SQLAlchemy ORM class (e.g. SolOrderbook).
        conflict_columns:  Column name(s) that form the unique key.
        values:            Dict of column -> value to insert/update.
    """
    dialect = session.bind.dialect.name if session.bind else "sqlite"

    if dialect == "postgresql":
        from sqlalchemy.dialects.postgresql import insert as pg_insert
        stmt = pg_insert(model_class.__table__).values(**values)
        update_cols = {k: v for k, v in values.items() if k not in conflict_columns}
        if update_cols:
            stmt = stmt.on_conflict_do_update(
                index_elements=conflict_columns,
                set_=update_cols,
            )
        else:
            stmt = stmt.on_conflict_do_nothing(index_elements=conflict_columns)
        await session.execute(stmt)
    else:
        # Portable fallback: delete then insert (atomic within the same transaction)
        where_clauses = [
            getattr(model_class, col) == values[col]
            for col in conflict_columns
        ]
        await session.execute(sa_delete(model_class).where(*where_clauses))
        await session.execute(model_class.__table__.insert().values(**values))
