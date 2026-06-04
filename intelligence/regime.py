"""
Market Regime Engine for SOLUSDT Binance Futures
PHASE 2.2 Market Context Intelligence Layer

- Classifies TRENDING, RANGING, VOLATILE, LOW_VOL
- Uses ATR, ADX, volatility percentile, RVOL
- Detects regime transitions, persistence
- Persists to sol_market_regime (PostgreSQL)
- Async, production-grade, batch, retry, logging, validation
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from typing import Dict, Any, Optional

import pandas as pd
from sqlalchemy import select, delete as sa_delete
from sqlalchemy.ext.asyncio import AsyncSession

from database.models import SolMarketRegime, SolOhlcv
from intelligence.validators import validate_regime_record
from utils.retry import async_retry

logger = logging.getLogger(__name__)

REGIME_TRENDING = "TRENDING"
REGIME_RANGING = "RANGING"
REGIME_VOLATILE = "VOLATILE"
REGIME_LOW_VOL = "LOW_VOL"


class RegimeEngine:
    """
    Async engine for market regime classification and persistence.
    """

    def __init__(self, db: AsyncSession):
        self.db = db
        self._last_regime: Optional[str] = None

    async def fetch_historical_ohlcv(self, limit: int = 100) -> pd.DataFrame:
        """
        Fetch latest OHLCV data from database to compute technical indicators.
        """
        try:
            stmt = (
                select(SolOhlcv)
                .where(SolOhlcv.timeframe == "1m")
                .order_by(SolOhlcv.timestamp.desc())
                .limit(limit)
            )
            res = await self.db.execute(stmt)
            records = res.scalars().all()
            if not records:
                return pd.DataFrame()

            data = [
                {
                    "timestamp": r.timestamp,
                    "open": r.open,
                    "high": r.high,
                    "low": r.low,
                    "close": r.close,
                    "volume": r.volume,
                }
                for r in reversed(records)
            ]
            return pd.DataFrame(data)
        except Exception as e:
            logger.error(f"Failed to fetch historical OHLCV for regime: {e}", exc_info=True)
            return pd.DataFrame()

    @staticmethod
    def classify_regime(atr: float, adx: float, vol_pct: float, rvol: float) -> str:
        if atr > 1.5 and rvol > 1.5:
            return REGIME_VOLATILE
        if atr < 0.7 and rvol < 0.8:
            return REGIME_LOW_VOL
        if adx > 25 and atr > 0 and rvol > 1.2:
            return REGIME_TRENDING
        if adx < 18 and vol_pct < 60 and rvol < 1.1:
            return REGIME_RANGING
        # Fallback: choose most likely
        if adx >= 20:
            return REGIME_TRENDING
        return REGIME_RANGING


    def detect_transition(self, regime: str) -> bool:
        if self._last_regime is None:
            self._last_regime = regime
            return False
        if regime != self._last_regime:
            self._last_regime = regime
            return True
        return False

    def compute_confidence(
        self, atr: float, adx: float, vol_pct: float, rvol: float, regime: str
    ) -> float:
        # Example: higher ADX/ATR/RVOL = higher confidence for trending/volatile
        if regime == REGIME_TRENDING:
            return float(min(1.0, max(0.1, (adx - 20) / 20 + (rvol - 1.0) / 2)))
        if regime == REGIME_VOLATILE:
            return float(min(1.0, max(0.1, (atr - 1.0) / 2 + (rvol - 1.0) / 2)))
        if regime == REGIME_RANGING:
            return float(min(1.0, max(0.1, (18 - adx) / 18 + (1.1 - rvol))))
        if regime == REGIME_LOW_VOL:
            return float(min(1.0, max(0.1, (0.8 - rvol) + (0.7 - atr))))
        return 0.5

    @async_retry(retries=3, delay=2, backoff=2, logger=logger)
    async def persist(self, record: Dict[str, Any]):
        validate_regime_record(record)
        ts = record["timestamp"]
        await self.db.execute(sa_delete(SolMarketRegime).where(SolMarketRegime.timestamp == ts))
        await self.db.execute(SolMarketRegime.__table__.insert().values(**record))
        await self.db.commit()

    async def process(self, ts: datetime, features: Dict[str, Any]) -> Dict[str, Any]:
        atr = float(features.get("atr", 0))
        adx = float(features.get("adx", 0))
        vol_pct = float(features.get("volatility_percentile", 0))
        rvol = float(features.get("rvol", 0))
        regime = self.classify_regime(atr, adx, vol_pct, rvol)
        transition = self.detect_transition(regime)
        confidence = self.compute_confidence(atr, adx, vol_pct, rvol, regime)
        record = {
            "timestamp": int(ts.timestamp() * 1000),
            "market_regime": regime,
            "atr": atr,
            "adx": adx,
            "volatility_percentile": vol_pct,
            "rvol": rvol,
            "confidence_score": confidence,
            "created_at": datetime.now(timezone.utc),
        }
        try:
            await self.persist(record)
            logger.info(f"Regime record persisted: {record}")
        except Exception as e:
            logger.error(f"Regime persist failed: {e}")
        return record

    async def process_latest(self, ts: datetime) -> Dict[str, Any]:
        """
        Fetch latest OHLCV, compute metrics, classify regime, persist, and return the record.
        """
        df = await self.fetch_historical_ohlcv(limit=100)
        if df.empty or len(df) < 30:
            logger.warning("Not enough OHLCV data to classify market regime")
            # Return a default fallback record
            record = {
                "timestamp": int(ts.timestamp() * 1000),
                "market_regime": REGIME_RANGING,
                "atr": 0.0,
                "adx": 0.0,
                "volatility_percentile": 50.0,
                "rvol": 1.0,
                "confidence_score": 0.5,
                "created_at": datetime.now(timezone.utc),
            }
            try:
                await self.persist(record)
            except Exception as e:
                logger.error(f"Regime default persist failed: {e}")
            return record

        # Compute technical indicators using features.indicators
        from features.indicators import compute_atr, compute_rvol, compute_adx

        atr_series = compute_atr(df, period=14)
        adx_series = compute_adx(df, period=14)
        rvol_series = compute_rvol(df, window=20)

        # Volatility percentile: rank of current std_20 of log returns in the last 100 candles
        close = df["close"]
        std_20 = close.pct_change().rolling(20).std()
        if len(std_20.dropna()) > 0:
            vol_pct = float(std_20.rank(pct=True).dropna().iloc[-1] * 100)
        else:
            vol_pct = 50.0

        atr = float(atr_series.iloc[-1]) if not atr_series.empty and not pd.isna(atr_series.iloc[-1]) else 0.0
        adx = float(adx_series.iloc[-1]) if not adx_series.empty and not pd.isna(adx_series.iloc[-1]) else 0.0
        rvol = float(rvol_series.iloc[-1]) if not rvol_series.empty and not pd.isna(rvol_series.iloc[-1]) else 1.0

        return await self.process(
            ts,
            {
                "atr": atr,
                "adx": adx,
                "volatility_percentile": vol_pct,
                "rvol": rvol,
            },
        )

    async def run(self, feature_provider, poll_interval: int = 60):
        """
        Main loop: poll features, classify regime, persist.
        feature_provider: async callable returning feature dict
        """
        while True:
            ts = datetime.now(timezone.utc)
            features = await feature_provider(ts)
            await self.process(ts, features)
            await asyncio.sleep(poll_interval)

