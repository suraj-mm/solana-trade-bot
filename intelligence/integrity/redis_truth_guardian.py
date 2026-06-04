"""
PHASE 11.1 MODULE 4: REDIS TRUTH GUARDIAN
=========================================
Prevents stale-state trading. 
Disables signal generation if no tick is received for >1500ms.
"""
from __future__ import annotations
import logging
import time
from typing import Dict, Any

logger = logging.getLogger(__name__)

class RedisTruthGuardian:
    def __init__(self):
        self.last_tick_ms = int(time.time() * 1000)
        self.last_publish_ms = int(time.time() * 1000)
        self.last_consume_ms = int(time.time() * 1000)
        self.is_safe_mode = False

    def update_tick(self):
        self.last_tick_ms = int(time.time() * 1000)
        
    def update_publish(self):
        self.last_publish_ms = int(time.time() * 1000)
        
    def update_consume(self):
        self.last_consume_ms = int(time.time() * 1000)

    def check_redis_integrity(self) -> Dict[str, Any]:
        now_ms = int(time.time() * 1000)
        
        tick_lag = now_ms - self.last_tick_ms
        publish_lag = now_ms - self.last_publish_ms
        consume_lag = now_ms - self.last_consume_ms
        
        alerts = []
        
        # If no tick received for >1500ms, raise CRITICAL alert and place system into SAFE MODE.
        if tick_lag > 1500:
            alerts.append(f"CRITICAL: Tick lag is {tick_lag}ms (Limit: 1500ms).")
            self.is_safe_mode = True
        else:
            self.is_safe_mode = False
            
        if publish_lag > 5000:
            alerts.append(f"WARNING: Publish lag is {publish_lag}ms.")
            
        if consume_lag > 5000:
            alerts.append(f"WARNING: Consume lag is {consume_lag}ms.")

        return {
            "status": "PASS" if not self.is_safe_mode and len(alerts) == 0 else "FAIL" if self.is_safe_mode else "WARNING",
            "safe_mode_active": self.is_safe_mode,
            "metrics": {
                "tick_lag_ms": tick_lag,
                "publish_lag_ms": publish_lag,
                "consume_lag_ms": consume_lag
            },
            "alerts": alerts
        }
