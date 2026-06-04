import logging

logger = logging.getLogger(__name__)

class EnhancementValidators:
    @staticmethod
    def validate_signal_payload(payload: dict) -> bool:
        required_keys = ["signal_id", "symbol", "direction", "entry_price"]
        for key in required_keys:
            if key not in payload:
                logger.error(f"Missing required key in signal payload: {key}")
                return False
        return True

    @staticmethod
    def validate_alert_payload(payload: dict) -> bool:
        required_keys = ["alert_type", "severity", "title", "message"]
        for key in required_keys:
            if key not in payload:
                logger.error(f"Missing required key in alert payload: {key}")
                return False
        return True
