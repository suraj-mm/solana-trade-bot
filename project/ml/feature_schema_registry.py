import logging
from typing import Dict, List, Optional
from pydantic import BaseModel

logger = logging.getLogger(__name__)

class FeatureDefinition(BaseModel):
    feature_name: str
    version: str
    datatype: str
    dependencies: List[str]
    model_compatibility: List[str]
    description: str

class FeatureSchemaRegistry:
    """
    Central registry for all ML features to prevent silent breakage.
    If the live data stream lacks a dependency, the model inference is explicitly halted.
    """
    
    def __init__(self):
        self._registry: Dict[str, FeatureDefinition] = {}
        self._register_core_features()

    def _register_core_features(self):
        # Example registrations for Phase 6 Models
        self.register(FeatureDefinition(
            feature_name="cvd_1m_rolling_100",
            version="1.0.0",
            datatype="float32",
            dependencies=["volume", "taker_buy_base"],
            model_compatibility=["XGB_SOL_V1", "LGBM_SOL_V2"],
            description="100-period rolling sum of Cumulative Volume Delta on 1m timeframe."
        ))
        self.register(FeatureDefinition(
            feature_name="liquidity_sweep_5m",
            version="1.1.0",
            datatype="boolean",
            dependencies=["high", "low", "liquidation_events"],
            model_compatibility=["XGB_SOL_V1"],
            description="True if price sweeps a local 50-period high/low and rejects within 5m."
        ))

    def register(self, feature: FeatureDefinition):
        if feature.feature_name in self._registry:
            logger.warning("Overwriting existing feature schema: %s", feature.feature_name)
        self._registry[feature.feature_name] = feature
        logger.debug("Registered feature schema: %s (v%s)", feature.feature_name, feature.version)

    def get_feature(self, feature_name: str) -> Optional[FeatureDefinition]:
        return self._registry.get(feature_name)

    def validate_dataset(self, available_columns: List[str], required_features: List[str]) -> bool:
        """Ensure the incoming live dataset satisfies the schema for the requested features."""
        for feat_name in required_features:
            feat = self.get_feature(feat_name)
            if not feat:
                logger.error("FATAL: Feature '%s' is not registered in the schema registry.", feat_name)
                return False
            for dep in feat.dependencies:
                if dep not in available_columns:
                    logger.error("FATAL: Missing dependency '%s' for feature '%s'. Inference blocked.", dep, feat_name)
                    return False
        return True

registry = FeatureSchemaRegistry()
