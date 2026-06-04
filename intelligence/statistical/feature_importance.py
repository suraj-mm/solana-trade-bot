"""
Feature Importance Engine — Phase X.3 (Tier 14)
===============================================
Measures the actual statistical usefulness of every feature before ML deployment.
Uses Mutual Information (Information Gain) to rank features by their predictive power
on trade outcomes (WIN vs LOSS).

Dead features with zero information gain must be identified and removed from the pipeline.
"""
from __future__ import annotations

import logging
from typing import Dict, Any, List

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.ext.asyncio import AsyncSession

from database.models import SolSetupPerformance

logger = logging.getLogger(__name__)

class FeatureImportanceEngine:
    """
    Ranks categorical and continuous features by Mutual Information.
    """
    
    def __init__(self, session_factory: sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory

    async def calculate_importance(self) -> Dict[str, Any]:
        """
        Fetches all verified setups and calculates Mutual Information (Information Gain)
        for context features (Phase, Session, Liquidity State, etc.) against the Outcome.
        """
        async with self.session_factory() as session:
            stmt = select(SolSetupPerformance).where(SolSetupPerformance.outcome.in_(["WIN", "LOSS"]))
            rows = list((await session.execute(stmt)).scalars().all())

        if len(rows) < 100:
            logger.warning(f"[FeatureImportance] Insufficient data ({len(rows)}/100). Scores may be noisy.")
            if len(rows) < 10:
                return {"status": "INSUFFICIENT_DATA"}

        try:
            from sklearn.feature_selection import mutual_info_classif
            from sklearn.preprocessing import LabelEncoder
        except ImportError:
            logger.error("scikit-learn is required for Feature Importance.")
            return {"status": "MISSING_DEPENDENCIES"}

        # Prepare dataset
        features = ["market_phase", "btc_state", "session", "liquidity_state", "fvg_state", "orderflow_state", "cvd_state"]
        
        # We must encode categorical strings to integers for sklearn
        X_raw = {f: [] for f in features}
        y_raw = []

        for r in rows:
            # Skip rows with missing critical features
            if not r.market_phase or not r.session:
                continue
                
            X_raw["market_phase"].append(r.market_phase)
            X_raw["btc_state"].append(r.btc_state or "UNKNOWN")
            X_raw["session"].append(r.session)
            X_raw["liquidity_state"].append(r.liquidity_state or "NONE")
            X_raw["fvg_state"].append(r.fvg_state or "NONE")
            X_raw["orderflow_state"].append(r.orderflow_state or "NEUTRAL")
            X_raw["cvd_state"].append(r.cvd_state or "NEUTRAL")
            
            y_raw.append(1 if r.outcome == "WIN" else 0)

        if len(y_raw) < 10:
            return {"status": "INSUFFICIENT_DATA"}

        # Encode features
        encoders = {}
        X_encoded = np.zeros((len(y_raw), len(features)))
        
        for i, f in enumerate(features):
            le = LabelEncoder()
            X_encoded[:, i] = le.fit_transform(X_raw[f])
            encoders[f] = le

        y = np.array(y_raw)

        # Calculate Mutual Information (Information Gain)
        # All of these are categorical features (discrete=True)
        mi_scores = mutual_info_classif(X_encoded, y, discrete_features=True, random_state=42)

        # Rank features
        feature_scores = {}
        for f, score in zip(features, mi_scores):
            feature_scores[f] = round(float(score), 4)

        # Sort descending
        ranked = sorted(feature_scores.items(), key=lambda x: x[1], reverse=True)

        dead_features = [f for f, s in ranked if s < 0.001]
        best_features = [f for f, s in ranked if s > 0.05]

        report = {
            "status": "COMPUTED",
            "sample_size": len(y_raw),
            "information_gain": {f: s for f, s in ranked},
            "most_valuable": best_features,
            "dead_features": dead_features
        }

        logger.info(f"[FeatureImportance] Top Feature: {ranked[0][0]} (IG: {ranked[0][1]})")
        return report
