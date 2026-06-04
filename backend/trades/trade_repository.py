import uuid
from typing import List, Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update
from database.models import TradeHistory

class TradeRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create_trade_history(self, trade_data: dict) -> TradeHistory:
        """
        Append-only creation of trade history.
        """
        trade = TradeHistory(
            id=uuid.uuid4(),
            signal_id=trade_data.get('signal_id'),
            symbol=trade_data.get('symbol'),
            direction=trade_data.get('direction'),
            entry_price=trade_data.get('entry_price'),
            stop_loss=trade_data.get('stop_loss'),
            tp1=trade_data.get('tp1'),
            tp2=trade_data.get('tp2'),
            tp3=trade_data.get('tp3'),
            confidence_score=trade_data.get('confidence_score'),
            signal_grade=trade_data.get('signal_grade'),
            reasoning=trade_data.get('reasoning'),
            market_regime=trade_data.get('market_regime'),
            session_name=trade_data.get('session_name'),
            model_version=trade_data.get('model_version'),
            feature_snapshot=trade_data.get('feature_snapshot')
        )
        self.session.add(trade)
        await self.session.flush()
        return trade

    async def get_trade_by_signal_id(self, signal_id: uuid.UUID) -> Optional[TradeHistory]:
        stmt = select(TradeHistory).where(TradeHistory.signal_id == signal_id)
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def update_trade_outcome(self, signal_id: uuid.UUID, outcome_data: dict) -> Optional[TradeHistory]:
        """
        Updates the trade lifecycle incrementally (e.g., triggered_at, closed_at, outcome).
        """
        stmt = (
            update(TradeHistory)
            .where(TradeHistory.signal_id == signal_id)
            .values(**outcome_data)
            .returning(TradeHistory)
        )
        result = await self.session.execute(stmt)
        await self.session.flush()
        return result.scalars().first()

    async def list_history(self, limit: int = 100) -> List[TradeHistory]:
        stmt = select(TradeHistory).order_by(TradeHistory.created_at.desc()).limit(limit)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
