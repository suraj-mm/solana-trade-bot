"""
Phase 4.5 Migration Script
===========================
Creates the 5 new Phase 4.5 tables in whatever database is configured in .env.

Works with:
  - SQLite (dev / in-memory)   — used when DATABASE_URL = sqlite+aiosqlite:///:memory:
  - PostgreSQL (production)     — used when DATABASE_URL = postgresql+asyncpg://...

Run:
    python scripts/migrate_phase45.py
"""
import asyncio
import os
import sys
from pathlib import Path

# Make root importable
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv
load_dotenv(ROOT / ".env")

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite+aiosqlite:///:memory:")

print(f"[migrate_phase45] Target DB: {DATABASE_URL}")

from sqlalchemy.ext.asyncio import create_async_engine
from database.models import Base


async def migrate():
    # For SQLite in-memory we need a file so tables actually persist between calls
    db_url = DATABASE_URL
    if db_url == "sqlite+aiosqlite:///:memory:":
        db_url = "sqlite+aiosqlite:///./beyora_dev.db"
        print(f"[migrate_phase45] Switching to file-based SQLite: {db_url}")

    engine = create_async_engine(db_url, echo=True)

    async with engine.begin() as conn:
        # create_all uses the declarative Base — only creates tables that don't yet exist
        await conn.run_sync(Base.metadata.create_all)

    await engine.dispose()
    print("\n[migrate_phase45] ALL DONE. All tables created (or already existed).")
    print("[migrate_phase45]    New tables from Phase 4.5:")
    for tbl in ["sol_trade_plans", "sol_entry_zones", "sol_retests",
                "sol_execution_states", "sol_market_context"]:
        print(f"    + {tbl}")
    print("[migrate_phase45]    Previous enhancement tables:")
    for tbl in ["trade_history", "alerts", "trade_journal"]:
        print(f"    + {tbl}")


if __name__ == "__main__":
    asyncio.run(migrate())
