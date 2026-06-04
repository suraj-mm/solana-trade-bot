import uuid
import json
import logging
from sqlalchemy.ext.asyncio import AsyncSession
from database.models import Alert
import redis.asyncio as redis
import os

logger = logging.getLogger(__name__)
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379")

class AlertDispatcher:
    """
    Routes alerts to Postgres (permanent storage) and Redis PubSub (real-time).
    """
    def __init__(self, session: AsyncSession):
        self.session = session
        self.redis_client = redis.from_url(REDIS_URL, decode_responses=True)

    async def dispatch(self, signal_id: uuid.UUID, alert_data: dict):
        try:
            # 1. Persist to Database
            alert = Alert(
                id=uuid.uuid4(),
                signal_id=signal_id,
                alert_type=alert_data.get("alert_type"),
                severity=alert_data.get("severity"),
                title=alert_data.get("title"),
                message=alert_data.get("message"),
                alert_score=alert_data.get("alert_score")
            )
            self.session.add(alert)
            await self.session.flush()

            # 2. Publish to Redis (caught by ws_stream.py)
            payload = {
                "event": "NEW_ALERT",
                "data": {
                    "id": str(alert.id),
                    "signal_id": str(alert.signal_id) if alert.signal_id else None,
                    "alert_type": alert.alert_type,
                    "severity": alert.severity,
                    "title": alert.title,
                    "message": alert.message,
                    "created_at": alert.created_at.isoformat() if alert.created_at else None
                }
            }
            await self.redis_client.publish("ui_live_updates", json.dumps(payload))
            logger.info(f"Alert {alert.id} dispatched successfully.")
            
        except Exception as e:
            logger.error(f"Failed to dispatch alert: {e}")
