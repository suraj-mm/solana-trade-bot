"""
Dataset Builder Engine.

Combines `sol_feature_vectors` and `sol_labels` into strict chronologically-split
Parquet datasets. Ensures absolute zero look-ahead bias between train, val, and test.
"""
from __future__ import annotations

import os
import uuid
import logging
from datetime import datetime
from typing import Any

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from database.models import SolDataset, SolFeatureVector, SolLabel
from intelligence.validators import validate_dataset_record
from utils.retry import async_retry

logger = logging.getLogger(__name__)


class DatasetBuilderEngine:
    """
    Compiles raw DB tables into optimized Parquet ML datasets.
    """

    def __init__(self, session_factory: sessionmaker[AsyncSession], data_dir: str = "./data/datasets") -> None:
        self.session_factory = session_factory
        self.data_dir = data_dir
        os.makedirs(self.data_dir, exist_ok=True)
        self.feature_version = "v1.0"

    async def build_dataset(
        self,
        start_ts: int,
        end_ts: int,
        dataset_type: str  # "TRAIN", "VAL", "TEST"
    ) -> str:
        """
        Queries features and labels bounded by the given timestamps and exports to Parquet.
        """
        async with self.session_factory() as session:
            # Query Features
            stmt_f = select(SolFeatureVector).where(
                SolFeatureVector.timestamp >= start_ts,
                SolFeatureVector.timestamp <= end_ts,
                SolFeatureVector.version == self.feature_version
            )
            features = list((await session.execute(stmt_f)).scalars().all())

            if not features:
                logger.warning(f"No features found for {dataset_type} split ({start_ts} to {end_ts})")
                return ""

            # Query Labels (inner join logic in python for now, or via SQLAlchemy joins in prod)
            signal_ids = [f.signal_id for f in features]
            stmt_l = select(SolLabel).where(SolLabel.signal_id.in_(signal_ids))
            labels = list((await session.execute(stmt_l)).scalars().all())
            label_map = {l.signal_id: l for l in labels}

            # Build flat DataFrame
            rows = []
            for f in features:
                lbl = label_map.get(f.signal_id)
                if not lbl or lbl.target_binary is None:
                    continue # Skip unlabelled

                row = {
                    "signal_id": f.signal_id,
                    "timestamp": f.timestamp,
                    "target_binary": lbl.target_binary
                }
                row.update(f.vector_data) # Unpack features
                rows.append(row)

            if not rows:
                return ""

            df = pd.DataFrame(rows)
            df = df.sort_values("timestamp")

            # Save to Parquet
            dataset_id = str(uuid.uuid4())
            file_name = f"{dataset_type.lower()}_{dataset_id}.parquet"
            file_path = os.path.join(self.data_dir, file_name)

            table = pa.Table.from_pandas(df)
            pq.write_table(table, file_path, compression='snappy')

            record_data = {
                "dataset_id": dataset_id,
                "dataset_type": dataset_type,
                "file_path": file_path,
                "feature_version": self.feature_version,
                "row_count": len(df),
                "start_timestamp": start_ts,
                "end_timestamp": end_ts
            }

            validate_dataset_record(record_data)
            await self._persist_record(record_data)
            
            logger.info(f"Built {dataset_type} dataset {dataset_id} with {len(df)} rows.")
            return dataset_id

    @async_retry(retries=3, delay=1.0)
    async def _persist_record(self, data: dict[str, Any]) -> None:
        async with self.session_factory() as session:
            record = SolDataset(
                dataset_id=data["dataset_id"],
                dataset_type=data["dataset_type"],
                file_path=data["file_path"],
                feature_version=data["feature_version"],
                row_count=data["row_count"],
                start_timestamp=data["start_timestamp"],
                end_timestamp=data["end_timestamp"],
                created_at=datetime.utcnow()
            )
            await session.merge(record)
            await session.commit()
