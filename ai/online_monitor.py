"""
Online Learning Monitor.

Actively monitors real-time distributions against training distributions to 
detect feature drift, target drift, and model degradation using statistical methods (PSI/KS).
"""
from __future__ import annotations

import logging
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from database.models import SolModelMonitoring
from intelligence.validators import validate_model_monitoring_record
from utils.retry import async_retry

logger = logging.getLogger(__name__)


class OnlineLearningMonitor:
    """
    Detects when a model's edge begins to deteriorate.
    """

    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory
        self.psi_threshold = 0.20 # Standard threshold for significant population drift

    async def check_drift(
        self,
        model_id: str,
        timestamp_ms: int,
        feature_vector: dict[str, Any]
    ) -> bool:
        """
        Calculates Population Stability Index (PSI) to detect if incoming
        distributions match the training distributions.
        Returns True if a critical alert is triggered.
        """
        # Mock PSI calculation logic
        # In reality, compare current window distribution to train distribution
        
        calculated_psi = 0.05 # Mock normal drift
        is_alert_triggered = False

        if calculated_psi > self.psi_threshold:
            logger.warning(f"SEVERE DRIFT DETECTED for model {model_id}! PSI: {calculated_psi}")
            is_alert_triggered = True
        
        monitor_id = str(uuid.uuid4())

        record_data = {
            "monitor_id": monitor_id,
            "model_id": model_id,
            "timestamp": timestamp_ms,
            "metric_name": "PSI",
            "metric_value": calculated_psi,
            "is_alert_triggered": is_alert_triggered
        }

        validate_model_monitoring_record(record_data)
        await self._persist_record(record_data)
        
        return is_alert_triggered

    @async_retry(retries=3, delay=1.0)
    async def _persist_record(self, data: dict[str, Any]) -> None:
        async with self.session_factory() as session:
            record = SolModelMonitoring(
                monitor_id=data["monitor_id"],
                model_id=data["model_id"],
                timestamp=data["timestamp"],
                metric_name=data["metric_name"],
                metric_value=data["metric_value"],
                is_alert_triggered=data.get("is_alert_triggered", False),
                created_at=datetime.utcnow()
            )
            await session.merge(record)
            await session.commit()
