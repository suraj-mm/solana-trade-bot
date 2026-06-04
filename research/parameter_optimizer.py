"""
Hyperparameter Engine.

Provides systematic parameter optimization (Grid Search, Random Search) for
structural thresholds (FVG depth, Sweep sensitivity) while explicitly tracking
overfitting constraints.
"""
from __future__ import annotations

import logging
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from database.models import SolParameterOptimization
from intelligence.validators import validate_parameter_optimization_record
from utils.retry import async_retry

logger = logging.getLogger(__name__)


class HyperparameterEngine:
    """
    Manages structured hyperparameter search campaigns.
    """

    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory

    async def register_optimization_run(
        self,
        strategy_name: str,
        parameters: dict[str, Any],
        score: float,
        is_overfit: bool = False
    ) -> str:
        """
        Records the outcome of a parameter optimization loop.
        """
        opt_run_id = str(uuid.uuid4())

        record_data = {
            "opt_run_id": opt_run_id,
            "strategy_name": strategy_name,
            "parameters": parameters,
            "score": score,
            "is_overfit": is_overfit
        }

        validate_parameter_optimization_record(record_data)
        await self._persist_record(record_data)
        
        logger.info(f"Recorded Optimization {opt_run_id} | Score: {score:.2f} | Overfit: {is_overfit}")
        return opt_run_id

    @async_retry(retries=3, delay=1.0)
    async def _persist_record(self, data: dict[str, Any]) -> None:
        async with self.session_factory() as session:
            record = SolParameterOptimization(
                opt_run_id=data["opt_run_id"],
                strategy_name=data["strategy_name"],
                parameters=data["parameters"],
                score=data["score"],
                is_overfit=data["is_overfit"],
                created_at=datetime.utcnow()
            )
            await session.merge(record)
            await session.commit()
