import asyncio
import logging
from unittest.mock import AsyncMock, MagicMock
from intelligence.session import SessionEngine
from datetime import datetime, timezone

logging.basicConfig(level=logging.DEBUG)

async def main():
    mock_session = AsyncMock()
    mock_session.execute = AsyncMock()
    
    mock_session_factory = MagicMock()
    context_manager = MagicMock()
    context_manager.__aenter__ = AsyncMock(return_value=mock_session)
    context_manager.__aexit__ = AsyncMock(return_value=None)
    mock_session_factory.return_value = context_manager
    
    engine = SessionEngine(mock_session_factory)
    
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = [100.0, 120.0, 80.0, 100.0]
    mock_session.execute.return_value = mock_result
    
    ts = datetime(2026, 5, 28, 15, 0, tzinfo=timezone.utc)
    metrics = await engine.compute_session_metrics(ts, current_volume=150.0)
    print(metrics)

asyncio.run(main())
