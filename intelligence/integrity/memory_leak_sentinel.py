"""
PHASE 11.1 MODULE 3: MEMORY LEAK SENTINEL
=========================================
Detects resource leaks (RAM, CPU, thread count) to protect long-term durability.
Alerts if memory growth exceeds expected trend.
"""
from __future__ import annotations
import logging
import psutil
import os
import threading
import gc
from typing import Dict, Any

logger = logging.getLogger(__name__)

class MemoryLeakSentinel:
    def __init__(self):
        self.process = psutil.Process(os.getpid())
        self.baseline_memory = self.process.memory_info().rss
        self.baseline_threads = threading.active_count()

    def check_resources(self) -> Dict[str, Any]:
        """
        Monitors resource integrity.
        """
        try:
            current_memory = self.process.memory_info().rss
            current_threads = threading.active_count()
            cpu_usage = self.process.cpu_percent(interval=0.1)
            
            # Convert to MB
            mem_mb = current_memory / (1024 * 1024)
            base_mb = self.baseline_memory / (1024 * 1024)
            
            mem_growth = current_memory - self.baseline_memory
            mem_growth_pct = (mem_growth / self.baseline_memory) * 100 if self.baseline_memory > 0 else 0
            
            alerts = []
            status = "PASS"

            # Arbitrary limits for BEYORA integrity check
            if mem_growth_pct > 150.0:  # 150% growth is highly suspicious of a leak
                alerts.append(f"Memory Leak Detected: Grew from {base_mb:.1f}MB to {mem_mb:.1f}MB (+{mem_growth_pct:.1f}%)")
                status = "FAIL"

            if cpu_usage > 90.0:
                alerts.append(f"CPU Bottleneck: {cpu_usage}% utilization.")
                status = "WARNING" if status == "PASS" else "FAIL"

            if current_threads > (self.baseline_threads + 50):
                alerts.append(f"Thread Leak Detected: Active threads rose from {self.baseline_threads} to {current_threads}.")
                status = "FAIL"

            # Count uncollected objects
            gc.collect()
            garbage_count = len(gc.garbage)
            if garbage_count > 100:
                alerts.append(f"Uncollectable Garbage Detected: {garbage_count} objects.")
                status = "FAIL"

            return {
                "status": status,
                "metrics": {
                    "memory_mb": round(mem_mb, 1),
                    "memory_growth_pct": round(mem_growth_pct, 1),
                    "cpu_usage_pct": round(cpu_usage, 1),
                    "active_threads": current_threads,
                    "garbage_objects": garbage_count
                },
                "alerts": alerts
            }

        except Exception as e:
            logger.error(f"[MemorySentinel] Check failed: {e}")
            return {"status": "ERROR"}
