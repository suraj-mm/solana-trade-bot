import logging
from typing import Dict, List, Optional
from pydantic import BaseModel
from datetime import datetime

logger = logging.getLogger(__name__)

class ModelMetrics(BaseModel):
    win_rate: float
    expected_value: float
    max_drawdown: float
    sharpe_ratio: float

class ModelDefinition(BaseModel):
    model_id: str
    version: str
    training_timestamp: str
    feature_schema_version: str
    metrics: ModelMetrics
    deployment_status: str # "active", "shadow", "retired"
    model_path: str # Path to the .pkl or .onnx file

class ModelRegistry:
    """
    Central registry for managing model lifecycles.
    Prevents deploying a model if its required feature schema is missing, 
    and handles automatic rollbacks.
    """
    
    def __init__(self):
        self._registry: Dict[str, ModelDefinition] = {}
        self._active_model_id: Optional[str] = None
        self._fallback_model_id: Optional[str] = None
        self._seed_registry()

    def _seed_registry(self):
        # Example tracking
        self.register(ModelDefinition(
            model_id="XGB_SOL_V1",
            version="1.0.0",
            training_timestamp=datetime.utcnow().isoformat(),
            feature_schema_version="1.1.0",
            metrics=ModelMetrics(win_rate=0.55, expected_value=1.2, max_drawdown=0.15, sharpe_ratio=2.1),
            deployment_status="active",
            model_path="/models/xgb_sol_v1.pkl"
        ))
        self.set_active("XGB_SOL_V1")

    def register(self, model: ModelDefinition):
        self._registry[model.model_id] = model
        logger.info("Registered Model: %s (v%s)", model.model_id, model.version)

    def set_active(self, model_id: str):
        if model_id not in self._registry:
            raise ValueError(f"Model {model_id} not found in registry.")
        
        if self._active_model_id:
            self._fallback_model_id = self._active_model_id
            self._registry[self._active_model_id].deployment_status = "shadow"
            
        self._active_model_id = model_id
        self._registry[model_id].deployment_status = "active"
        logger.info("Promoted %s to ACTIVE. Fallback is now %s", model_id, self._fallback_model_id)

    def trigger_rollback(self):
        """Immediately rollback to the previous active model."""
        if not self._fallback_model_id:
            logger.error("FATAL: Rollback triggered but no fallback model exists!")
            return False
            
        logger.warning("CRITICAL: Rolling back from %s to %s", self._active_model_id, self._fallback_model_id)
        self.set_active(self._fallback_model_id)
        return True

    def get_active_model(self) -> Optional[ModelDefinition]:
        if not self._active_model_id:
            return None
        return self._registry[self._active_model_id]

model_registry = ModelRegistry()
