import asyncio
import logging
from typing import Dict, Any
from backend.trades.trade_repository import TradeRepository
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)

class TradeHistoryManager:
    """
    Acts as the entry point for event-driven signal persistence.
    """
    def __init__(self, session: AsyncSession):
        self.repo = TradeRepository(session)

    async def on_signal_created(self, signal_payload: Dict[str, Any]):
        """
        Triggered asynchronously immediately when the Signal Engine generates a decision.
        """
        logger.info(f"Persisting signal {signal_payload.get('signal_id')} to permanent history.")
        try:
            trade = await self.repo.create_trade_history(signal_payload)
            # Commit handled at higher level or explicitly
            return trade
        except Exception as e:
            logger.error(f"Failed to persist trade history: {e}")
            raise

    async def on_trade_triggered(self, signal_id: str, trigger_time: str):
        """
        Triggered when a pending order is filled.
        """
        from datetime import datetime
        try:
            import uuid
            uid = uuid.UUID(signal_id)
            await self.repo.update_trade_outcome(uid, {"triggered_at": datetime.fromisoformat(trigger_time.replace('Z', '+00:00'))})
        except Exception as e:
            logger.error(f"Failed to update trigger state: {e}")

    async def on_trade_closed(self, signal_id: str, closure_data: Dict[str, Any]):
        """
        Triggered when trade hits TP, SL, or is manually closed.
        """
        try:
            import uuid
            uid = uuid.UUID(signal_id)
            await self.repo.update_trade_outcome(uid, closure_data)
        except Exception as e:
            logger.error(f"Failed to record trade closure: {e}")
