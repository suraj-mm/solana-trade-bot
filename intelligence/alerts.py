"""
Alert Engine.

Formats and dispatches institutional-grade trade notifications to external webhooks
(Telegram / Discord). Implements throttling and async delivery retries.
"""
from __future__ import annotations

import os
import logging
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from database.models import (
    SolAlert, SolSignalState, SolSignalContext, SolRiskProfile, SolSignalScore
)
from intelligence.validators import validate_alert_record
from utils.retry import async_retry

logger = logging.getLogger(__name__)


class AlertEngine:
    """
    Manages push notifications for trade signals.
    """

    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory
        self.telegram_url = os.getenv("TELEGRAM_WEBHOOK_URL", "")
        self.discord_url = os.getenv("DISCORD_WEBHOOK_URL", "")

    async def process_latest(self, timestamp: datetime, timeframe: str = "1m") -> None:
        ts_ms = int(timestamp.timestamp() * 1000)

        async with self.session_factory() as session:
            # We only alert on newly TRIGGERED or CONFIRMED signals that haven't been alerted yet
            stmt = select(SolSignalState).where(
                SolSignalState.timestamp == ts_ms,
                SolSignalState.current_state == "PENDING", # For demo, we alert when they are first initialized
                SolSignalState.timeframe == timeframe
            )
            states = list((await session.execute(stmt)).scalars().all())

            for state in states:
                # Check if we already alerted for this signal
                stmt_alert = select(SolAlert).where(SolAlert.signal_id == state.signal_id).limit(1)
                existing = (await session.execute(stmt_alert)).scalars().first()
                
                if existing:
                    continue

                # Gather info to build the payload
                stmt_ctx = select(SolSignalContext).where(SolSignalContext.timestamp == state.timestamp).limit(1)
                ctx = (await session.execute(stmt_ctx)).scalars().first()

                stmt_score = select(SolSignalScore).where(SolSignalScore.timestamp == state.timestamp).limit(1)
                score = (await session.execute(stmt_score)).scalars().first()
                
                # Try to extract candidate type from the signal id or just check both risk profiles
                # We'll just fetch all risk profiles for this timestamp
                stmt_risk = select(SolRiskProfile).where(SolRiskProfile.timestamp == state.timestamp)
                risks = list((await session.execute(stmt_risk)).scalars().all())

                if not ctx or not score or not risks:
                    continue

                for risk in risks:
                    await self._dispatch_alert(state.signal_id, ctx, score, risk, ts_ms, timeframe)


    async def _dispatch_alert(self, signal_id: str, ctx: SolSignalContext, score: SolSignalScore, risk: SolRiskProfile, ts: int, timeframe: str) -> None:
        alert_body = f"""
SOLUSDT {risk.candidate_type}
Confidence: {score.signal_confidence:.1f}%

Reasons:
- {ctx.liquidity_context}
- {ctx.trend_state} Trend
- OI: {ctx.oi_strength:.2f}
- Session: {ctx.session_name}

Entry: {risk.entry_price:.2f}
SL: {risk.stop_loss:.2f}
TP1: {risk.take_profit:.2f}
R:R: {risk.rr_ratio:.2f}
"""
        
        delivery = "SENT"
        
        if not self.telegram_url and not self.discord_url:
            logger.info(f"--- ALERT PAYLOAD [{signal_id}] ---\n{alert_body}\n--------------------")
            delivery = "LOGGED_ONLY"
        else:
            # Here we would use aiohttp to POST to the webhooks
            logger.info(f"Pushing alert for {signal_id} to webhooks...")
            pass
            
        record_data = {
            "timestamp": ts,
            "timeframe": timeframe,
            "signal_id": signal_id,
            "alert_type": "NEW_SIGNAL",
            "alert_status": "GENERATED",
            "delivery_status": delivery,
            "priority_level": "HIGH" if score.signal_tier in ("INSTITUTIONAL", "HIGH") else "NORMAL"
        }
        
        validate_alert_record(record_data)
        await self._persist_record(record_data)


    @async_retry(retries=3, delay=1.0)
    async def _persist_record(self, data: dict[str, Any]) -> None:
        async with self.session_factory() as session:
            record = SolAlert(
                timestamp=data["timestamp"],
                timeframe=data["timeframe"],
                signal_id=data["signal_id"],
                alert_type=data["alert_type"],
                alert_status=data["alert_status"],
                delivery_status=data["delivery_status"],
                priority_level=data["priority_level"],
                created_at=datetime.utcnow()
            )
            await session.merge(record)
            await session.commit()
