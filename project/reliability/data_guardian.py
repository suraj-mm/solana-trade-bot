import logging
import time
from typing import Dict, Any

logger = logging.getLogger(__name__)

class DataIntegrityGuardian:
    """
    Validates data integrity dynamically on the stream before it hits the DB.
    Quarantines bad records and triggers alerts for missing/duplicate data.
    """
    
    def __init__(self):
        self.last_timestamps: Dict[str, int] = {}
        
    def validate_and_quarantine(self, stream_name: str, record: Dict[str, Any]) -> bool:
        """
        Returns True if the record is healthy.
        Returns False if the record is corrupt/invalid (should be quarantined).
        """
        try:
            ts = int(record.get("timestamp", 0))
            if ts == 0:
                logger.error("GUARDIAN: Record missing timestamp. Quarantining.")
                return False
                
            # Check timestamp drift (Is this from the future?)
            now = int(time.time() * 1000)
            if ts > now + 5000: # 5 seconds into the future
                logger.error("GUARDIAN: Timestamp drift detected (Future). %d > %d", ts, now)
                return False
                
            # Check duplicates & missing candles (basic sequential check for timeframes)
            # Assuming 'timeframe' is present (e.g. '1m' = 60000ms)
            timeframe = record.get("timeframe")
            if timeframe and timeframe in self.last_timestamps:
                last_ts = self.last_timestamps[timeframe]
                if ts <= last_ts:
                    logger.warning("GUARDIAN: Duplicate or out-of-order event detected for %s: %d <= %d", timeframe, ts, last_ts)
                    return False
                    
                # Basic check for missing candles (e.g. 1m gap should be exactly 60000)
                # In a real system, you'd map "1m" to 60000, "5m" to 300000, etc.
                if timeframe == "1m":
                    if ts - last_ts > 60000:
                        logger.error("GUARDIAN: Missing candle detected! Gap: %d ms", ts - last_ts)
                        # We still accept this record, but we alerted about the gap.
                        
            # Update last seen timestamp
            if timeframe:
                self.last_timestamps[timeframe] = ts
                
            # Check schema mismatch
            required_keys = {"open", "high", "low", "close", "volume"}
            if not required_keys.issubset(record.keys()):
                logger.error("GUARDIAN: Schema mismatch. Missing keys: %s", required_keys - record.keys())
                return False
                
            return True
            
        except Exception as exc:
            logger.error("GUARDIAN: Corrupt record processing failed: %s", exc)
            return False

guardian = DataIntegrityGuardian()
