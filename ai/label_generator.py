"""
Label Generation Engine.

Examines historical trade outcomes and generates both binary (1=WIN, 0=LOSS)
and multi-class (A+, A, B, C) target labels for the machine learning models.
"""
from __future__ import annotations

import logging
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from database.models import SolLabel
from intelligence.validators import validate_label_record
from utils.retry import async_retry

logger = logging.getLogger(__name__)


class LabelGeneratorEngine:
    """
    Constructs target variables from trade outcomes.
    """

    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory
        self.version = "v1.0"

    async def generate_labels(
        self,
        signal_id: str,
        outcome_category: str, # "WIN", "LOSS", "BREAKEVEN"
        pnl: float,
        rr_achieved: float,
        max_adverse_excursion: float
    ) -> str:
        """
        Calculates the appropriate target labels based on execution outcomes.
        """
        # Binary target
        target_binary = 1 if outcome_category == "WIN" else 0

        # Multi-class target based on efficiency (PnL vs Heat taken)
        target_multiclass = "C" # Default weak
        
        if outcome_category == "WIN":
            if rr_achieved > 2.0 and abs(max_adverse_excursion) < 0.5: # Example thresholds
                target_multiclass = "A+"
            elif rr_achieved > 1.0:
                target_multiclass = "A"
            else:
                target_multiclass = "B"
        elif outcome_category == "BREAKEVEN":
            target_multiclass = "C"

        label_id = str(uuid.uuid4())

        record_data = {
            "label_id": label_id,
            "signal_id": signal_id,
            "target_binary": target_binary,
            "target_multiclass": target_multiclass,
            "pnl_achieved": pnl,
            "rr_achieved": rr_achieved,
            "version": self.version
        }

        validate_label_record(record_data)
        await self._persist_record(record_data)
        
        logger.debug(f"Generated Label {label_id} for {signal_id} -> Bin:{target_binary}, Class:{target_multiclass}")
        return label_id


    @async_retry(retries=3, delay=1.0)
    async def _persist_record(self, data: dict[str, Any]) -> None:
        async with self.session_factory() as session:
            record = SolLabel(
                label_id=data["label_id"],
                signal_id=data["signal_id"],
                target_binary=data["target_binary"],
                target_multiclass=data["target_multiclass"],
                pnl_achieved=data["pnl_achieved"],
                rr_achieved=data["rr_achieved"],
                version=data["version"],
                created_at=datetime.utcnow()
            )
            await session.merge(record)
            await session.commit()
