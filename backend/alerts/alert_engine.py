import logging
from typing import Dict, Any
from backend.alerts.alert_rules import AlertRules
from backend.alerts.alert_dispatcher import AlertDispatcher
from sqlalchemy.ext.asyncio import AsyncSession
import uuid

logger = logging.getLogger(__name__)

class AlertEngine:
    """
    Listens to state changes, evaluates heuristics, and delegates to Dispatcher.
    """
    def __init__(self, session: AsyncSession):
        self.dispatcher = AlertDispatcher(session)

    async def on_state_changed(self, signal_id: str, old_state: Dict[str, Any], new_state: Dict[str, Any]):
        """
        Event subscriber for any state changes in the intelligence engines.
        """
        try:
            alerts = AlertRules.evaluate_all(old_state, new_state)
            uid = uuid.UUID(signal_id) if signal_id else None
            
            for alert in alerts:
                await self.dispatcher.dispatch(uid, alert)
                
        except Exception as e:
            logger.error(f"Alert engine error on state change: {e}")
