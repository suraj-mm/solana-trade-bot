import json
import logging
import os
from typing import Dict, Any

logger = logging.getLogger(__name__)

class TradeArchive:
    """
    Handles cold storage archiving of trade history snapshots.
    Ensures history survives even if DB is wiped.
    """
    def __init__(self, archive_dir: str = "project/archives/trades"):
        self.archive_dir = archive_dir
        os.makedirs(self.archive_dir, exist_ok=True)

    def archive_trade(self, signal_id: str, payload: Dict[str, Any]):
        """
        Saves immutable JSON snapshot to disk.
        """
        try:
            filepath = os.path.join(self.archive_dir, f"{signal_id}.json")
            if not os.path.exists(filepath):
                with open(filepath, 'w') as f:
                    json.dump(payload, f, indent=2, default=str)
        except Exception as e:
            logger.error(f"Failed to write trade archive to disk for {signal_id}: {e}")
