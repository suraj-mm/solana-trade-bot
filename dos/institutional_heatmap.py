"""
Institutional Heatmap.

Quantifies and ranks high-interest liquidity zones, liquidation clusters,
and historical order blocks into a scoring matrix.
"""
from __future__ import annotations

import logging
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from database.models import SolHeatmapZone
from intelligence.validators import validate_heatmap_zone_record
from utils.retry import async_retry

logger = logging.getLogger(__name__)


class InstitutionalHeatmap:
    """
    Identifies high-priority price levels where institutional interest resides.
    """

    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory

    async def register_zone(
        self,
        timestamp_ms: int,
        price_level: float,
        zone_type: str,
        volume_cluster: float
    ) -> dict[str, Any]:
        """
        Scores a zone's intensity based on volume and type.
        """
        # Calculate intensity score (0.0 to 1.0)
        base_intensity = 0.5
        if zone_type == "LIQUIDITY_POOL":
            base_intensity = 0.8
        elif zone_type == "FVG":
            base_intensity = 0.6
            
        intensity_score = min(1.0, base_intensity + (volume_cluster * 0.001))
        
        zone_id = str(uuid.uuid4())

        record_data = {
            "zone_id": zone_id,
            "timestamp": timestamp_ms,
            "price_level": price_level,
            "zone_type": zone_type,
            "intensity_score": round(intensity_score, 3)
        }

        validate_heatmap_zone_record(record_data)
        await self._persist_record(record_data)
        
        logger.debug(f"Registered {zone_type} Zone at {price_level} (Intensity: {intensity_score})")
        return record_data

    @async_retry(retries=3, delay=1.0)
    async def _persist_record(self, data: dict[str, Any]) -> None:
        async with self.session_factory() as session:
            record = SolHeatmapZone(
                zone_id=data["zone_id"],
                timestamp=data["timestamp"],
                price_level=data["price_level"],
                zone_type=data["zone_type"],
                intensity_score=data["intensity_score"],
                created_at=datetime.utcnow()
            )
            await session.merge(record)
            await session.commit()
