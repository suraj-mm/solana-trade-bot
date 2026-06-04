"""
Feature Vector Engine.

Converts raw deterministic signals and historical intelligence context into
a flat, normalized, numerical feature vector strictly optimized for tree-based ML models.
"""
from __future__ import annotations

import logging
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from database.models import SolFeatureVector
from intelligence.validators import validate_feature_vector_record
from utils.retry import async_retry

logger = logging.getLogger(__name__)


class FeatureVectorEngine:
    """
    Transforms market data into ML-ready numerical vectors.
    """

    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory
        self.version = "v1.0"

    async def generate_vector(
        self,
        signal_id: str,
        timestamp_ms: int,
        raw_features: dict[str, Any]
    ) -> str:
        """
        Takes raw dictionaries from the Signal Store and constructs the numerical vector.
        Handles missing values (imputation) and basic scaling if required.
        """
        # Define expected schema
        expected_keys = [
            "oi_delta", "oi_velocity", "funding_rate", "funding_momentum", 
            "cvd", "delta_volume", "rvol", "atr_norm", "regime_encoded", 
            "session_encoded", "bos_quality", "sweep_quality", "fvg_quality", 
            "orderblock_quality", "trend_strength", "vwap_distance"
        ]

        vector_data = {}
        for key in expected_keys:
            # Simple imputation (0.0 or appropriate defaults)
            val = raw_features.get(key)
            if val is None:
                # In production, use median imputation or let XGBoost handle NaNs natively.
                # For XGBoost, explicitly preserving None (NaN) is often better than 0.
                vector_data[key] = None
            else:
                try:
                    vector_data[key] = float(val)
                except (ValueError, TypeError):
                    vector_data[key] = None

        feature_id = str(uuid.uuid4())

        record_data = {
            "feature_id": feature_id,
            "signal_id": signal_id,
            "timestamp": timestamp_ms,
            "vector_data": vector_data,
            "version": self.version
        }

        validate_feature_vector_record(record_data)
        await self._persist_record(record_data)
        
        logger.debug(f"Generated feature vector {feature_id} for signal {signal_id}")
        return feature_id

    @async_retry(retries=3, delay=1.0)
    async def _persist_record(self, data: dict[str, Any]) -> None:
        async with self.session_factory() as session:
            record = SolFeatureVector(
                feature_id=data["feature_id"],
                signal_id=data["signal_id"],
                timestamp=data["timestamp"],
                vector_data=data["vector_data"],
                version=data["version"],
                created_at=datetime.utcnow()
            )
            await session.merge(record)
            await session.commit()
