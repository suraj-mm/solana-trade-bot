import asyncio
from database.models import Base
from sqlalchemy.ext.asyncio import create_async_engine

async def init():
    engine = create_async_engine('sqlite+aiosqlite:///beyora.db')
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    print("Database initialized successfully.")

if __name__ == "__main__":
    asyncio.run(init())
