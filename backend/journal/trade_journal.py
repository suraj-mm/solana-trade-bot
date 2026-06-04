import logging
from typing import Dict, Any
from backend.journal.journal_repository import JournalRepository
from sqlalchemy.ext.asyncio import AsyncSession
import uuid

logger = logging.getLogger(__name__)

class TradeJournalManager:
    """
    Coordinates the assembly of the forensic database snapshot.
    """
    def __init__(self, session: AsyncSession):
        self.repo = JournalRepository(session)

    async def record_snapshot(self, signal_payload: Dict[str, Any]):
        """
        Gathers all required snapshots at the moment of trade execution.
        In a full implementation, this might query various engines to pull current state.
        For event-driven, the payload should contain the assembled state.
        """
        try:
            signal_id = signal_payload.get("signal_id")
            if not signal_id:
                logger.warning("No signal ID provided for journal snapshot.")
                return
                
            uid = uuid.UUID(signal_id)
            
            journal_data = {
                "signal_id": uid,
                "market_snapshot": signal_payload.get("market_snapshot", {}),
                "ai_snapshot": signal_payload.get("ai_snapshot", {}),
                "structure_snapshot": signal_payload.get("structure_snapshot", {}),
                "feature_snapshot": signal_payload.get("feature_snapshot", {}),
                "risk_snapshot": signal_payload.get("risk_snapshot", {}),
                "narrative_snapshot": signal_payload.get("narrative_snapshot", {})
            }
            
            await self.repo.create_journal_entry(journal_data)
            logger.info(f"Forensic journal snapshot recorded for {signal_id}")
            
        except Exception as e:
            logger.error(f"Failed to record trade journal: {e}")
            raise
