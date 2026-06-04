"""
Feature Store Engine for SOLUSDT Binance Futures
PHASE 2.2 Market Context + Feature Intelligence Layer

- Aligns and synchronizes all engineered features
- Handles missing features, nulls, deduplication
- Batch inserts to sol_feature_store (PostgreSQL)
- Feature versioning, optimized queries
- Async, production-grade, retry, logging, validation
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional

from sqlalchemy import select, and_, desc, delete as sa_delete
from sqlalchemy.ext.asyncio import AsyncSession

from database.models import (
    SolFeatureStore,
    SolOhlcv,
    SolFeatures,
    SolOpenInterest,
    SolFunding,
    SolCVD,
    SolOrderbook,
    SolSession,
    SolMarketRegime,
)
from intelligence.validators import validate_feature_store_record
from utils.retry import async_retry

logger = logging.getLogger(__name__)

FEATURE_COLUMNS = [
    "open",
    "high",
    "low",
    "close",
    "volume",
    "vwap",
    "atr",
    "rvol",
    "open_interest",
    "oi_delta",
    "oi_velocity",
    "funding",
    "funding_delta",
    "funding_momentum",
    "cvd",
    "delta_volume",
    "orderbook_imbalance",
    "bid_pressure",
    "ask_pressure",
    "session_strength",
    "market_regime",
]


class FeatureStoreEngine:
    """
    Async engine for feature alignment, validation, batch insert, and persistence.
    """

    def __init__(self, db: AsyncSession, feature_version: int = 1):
        self.db = db
        self.feature_version = feature_version

    def align_features(self, feature_dicts: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Aligns features from multiple sources by timestamp. Handles missing/nulls.
        """
        aligned = {col: None for col in FEATURE_COLUMNS}
        for fd in feature_dicts:
            for k, v in fd.items():
                if k in aligned and v is not None:
                    aligned[k] = v
        return aligned

    def validate_alignment(self, aligned: Dict[str, Any]) -> None:
        missing = [k for k, v in aligned.items() if v is None and k not in ("market_regime",)]
        if missing:
            logger.warning(f"Missing features: {missing}")
        validate_feature_store_record(aligned)

    @async_retry(retries=3, delay=2, backoff=2, logger=logger)
    async def persist(self, record: Dict[str, Any]):
        ts = record["timestamp"]
        await self.db.execute(sa_delete(SolFeatureStore).where(SolFeatureStore.timestamp == ts))
        await self.db.execute(SolFeatureStore.__table__.insert().values(**record))
        await self.db.commit()

    async def collect_features(self, ts_ms: int) -> Dict[str, Any]:
        """
        Query all individual tables for values at/before the target timestamp (forward-fill).
        """
        features = {col: None for col in FEATURE_COLUMNS}

        # 1. OHLCV
        stmt = select(SolOhlcv).where(and_(SolOhlcv.timeframe == "1m", SolOhlcv.timestamp <= ts_ms)).order_by(desc(SolOhlcv.timestamp)).limit(1)
        res = await self.db.execute(stmt)
        ohlcv = res.scalars().first()
        if ohlcv:
            features["open"] = ohlcv.open
            features["high"] = ohlcv.high
            features["low"] = ohlcv.low
            features["close"] = ohlcv.close
            features["volume"] = ohlcv.volume

        # 2. Technical indicators
        stmt = select(SolFeatures).where(and_(SolFeatures.timeframe == "1m", SolFeatures.timestamp <= ts_ms)).order_by(desc(SolFeatures.timestamp)).limit(1)
        res = await self.db.execute(stmt)
        feat = res.scalars().first()
        if feat:
            features["vwap"] = feat.vwap
            features["atr"] = feat.atr_14
            features["rvol"] = feat.rvol

        # 3. Open Interest
        stmt = select(SolOpenInterest).where(SolOpenInterest.timestamp <= ts_ms).order_by(desc(SolOpenInterest.timestamp)).limit(1)
        res = await self.db.execute(stmt)
        oi = res.scalars().first()
        if oi:
            features["open_interest"] = oi.open_interest
            features["oi_delta"] = oi.oi_delta
            features["oi_velocity"] = oi.oi_velocity

        # 4. Funding
        stmt = select(SolFunding).where(SolFunding.timestamp <= ts_ms).order_by(desc(SolFunding.timestamp)).limit(1)
        res = await self.db.execute(stmt)
        fund = res.scalars().first()
        if fund:
            features["funding"] = fund.funding_rate
            features["funding_delta"] = fund.funding_delta
            features["funding_momentum"] = fund.funding_momentum

        # 5. CVD
        stmt = select(SolCVD).where(and_(SolCVD.timeframe == "1m", SolCVD.timestamp <= ts_ms)).order_by(desc(SolCVD.timestamp)).limit(1)
        res = await self.db.execute(stmt)
        cvd_rec = res.scalars().first()
        if cvd_rec:
            features["cvd"] = cvd_rec.cumulative_delta
            features["delta_volume"] = cvd_rec.delta_volume

        # 6. Orderbook
        stmt = select(SolOrderbook).where(SolOrderbook.timestamp <= ts_ms).order_by(desc(SolOrderbook.timestamp)).limit(1)
        res = await self.db.execute(stmt)
        ob = res.scalars().first()
        if ob:
            features["orderbook_imbalance"] = ob.imbalance_ratio
            features["bid_pressure"] = ob.bid_pressure
            features["ask_pressure"] = ob.ask_pressure

        # 7. Session
        stmt = select(SolSession).where(SolSession.timestamp <= ts_ms).order_by(desc(SolSession.timestamp)).limit(1)
        res = await self.db.execute(stmt)
        sess = res.scalars().first()
        if sess:
            features["session_strength"] = sess.session_strength

        # 8. Regime
        stmt = select(SolMarketRegime).where(SolMarketRegime.timestamp <= ts_ms).order_by(desc(SolMarketRegime.timestamp)).limit(1)
        res = await self.db.execute(stmt)
        reg = res.scalars().first()
        if reg:
            features["market_regime"] = reg.market_regime

        return features

    async def collect_and_persist_latest(self, ts: datetime) -> Dict[str, Any]:
        """
        Orchestrates collection, validation, and persistence of the feature store for the latest minute.
        """
        ts_ms = int(ts.timestamp() * 1000)
        features = await self.collect_features(ts_ms)
        features["timestamp"] = ts_ms
        features["feature_version"] = self.feature_version
        features["created_at"] = datetime.now(timezone.utc)

        self.validate_alignment(features)
        await self.persist(features)
        logger.info(f"Feature store record persisted for timestamp: {ts_ms}")
        return features

    async def process(self, ts: datetime, feature_dicts: List[Dict[str, Any]]):
        aligned = self.align_features(feature_dicts)
        aligned["timestamp"] = int(ts.timestamp() * 1000)
        aligned["feature_version"] = self.feature_version
        aligned["created_at"] = datetime.now(timezone.utc)
        self.validate_alignment(aligned)
        try:
            await self.persist(aligned)
            logger.info(f"Feature store record persisted: {aligned}")
        except Exception as e:
            logger.error(f"Feature store persist failed: {e}")

    async def batch_process(self, ts_list: List[datetime], batch_feature_dicts: List[List[Dict[str, Any]]]):
        records = []
        for ts, feature_dicts in zip(ts_list, batch_feature_dicts):
            aligned = self.align_features(feature_dicts)
            aligned["timestamp"] = int(ts.timestamp() * 1000)
            aligned["feature_version"] = self.feature_version
            aligned["created_at"] = datetime.now(timezone.utc)
            try:
                self.validate_alignment(aligned)
                records.append(aligned)
            except Exception as e:
                logger.error(f"Feature store validation failed: {e}")
        if records:
            try:
                for rec in records:
                    ts = rec["timestamp"]
                    await self.db.execute(sa_delete(SolFeatureStore).where(SolFeatureStore.timestamp == ts))
                    await self.db.execute(SolFeatureStore.__table__.insert().values(**rec))
                await self.db.commit()
                logger.info(f"Batch feature store records persisted: {len(records)}")
            except Exception as e:
                logger.error(f"Batch feature store persist failed: {e}")

    async def get_latest_features(self, limit: int = 100) -> List[Dict[str, Any]]:
        stmt = select(SolFeatureStore).order_by(desc(SolFeatureStore.timestamp)).limit(limit)
        res = await self.db.execute(stmt)
        records = res.scalars().all()
        return [
            {col: getattr(r, col) for col in FEATURE_COLUMNS + ["timestamp", "feature_version", "created_at"]}
            for r in records
        ]

    async def get_features_range(self, start_time: datetime, end_time: datetime) -> List[Dict[str, Any]]:
        start_ms = int(start_time.timestamp() * 1000)
        end_ms = int(end_time.timestamp() * 1000)
        stmt = (
            select(SolFeatureStore)
            .where(and_(SolFeatureStore.timestamp >= start_ms, SolFeatureStore.timestamp <= end_ms))
            .order_by(SolFeatureStore.timestamp.asc())
        )
        res = await self.db.execute(stmt)
        records = res.scalars().all()
        return [
            {col: getattr(r, col) for col in FEATURE_COLUMNS + ["timestamp", "feature_version", "created_at"]}
            for r in records
        ]

    async def run(self, feature_providers: List, poll_interval: int = 60):
        while True:
            ts = datetime.now(timezone.utc)
            feature_dicts = [await provider(ts) for provider in feature_providers]
            await self.process(ts, feature_dicts)
            await asyncio.sleep(poll_interval)

