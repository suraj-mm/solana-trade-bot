import uuid
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from database.models import TradeJournal

class JournalRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create_journal_entry(self, journal_data: dict) -> TradeJournal:
        """
        Creates a forensic snapshot of the market state at trade execution.
        """
        entry = TradeJournal(
            signal_id=journal_data.get('signal_id'),
            market_snapshot=journal_data.get('market_snapshot', {}),
            ai_snapshot=journal_data.get('ai_snapshot', {}),
            structure_snapshot=journal_data.get('structure_snapshot', {}),
            feature_snapshot=journal_data.get('feature_snapshot', {}),
            risk_snapshot=journal_data.get('risk_snapshot', {}),
            narrative_snapshot=journal_data.get('narrative_snapshot', {})
        )
        self.session.add(entry)
        await self.session.flush()
        return entry

    async def get_journal_by_signal_id(self, signal_id: uuid.UUID) -> Optional[TradeJournal]:
        stmt = select(TradeJournal).where(TradeJournal.signal_id == signal_id)
        result = await self.session.execute(stmt)
        return result.scalars().first()
