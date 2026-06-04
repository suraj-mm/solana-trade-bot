"""
Phase 4.5 Validators
"""
from __future__ import annotations
import logging

logger = logging.getLogger(__name__)

VALID_DIRECTIONS = {"LONG", "SHORT"}
VALID_STATES = {
    "WAITING_FOR_RETEST", "WAITING_FOR_CONFIRMATION",
    "READY_TO_EXECUTE", "INVALIDATED"
}


def validate_market_state(state: dict) -> bool:
    if not isinstance(state, dict):
        logger.error("market_state must be a dict")
        return False
    return True


def validate_direction(direction: str) -> bool:
    if direction.upper() not in VALID_DIRECTIONS:
        logger.error(f"Invalid direction: {direction}")
        return False
    return True


def validate_zone(low: float, high: float) -> bool:
    if low >= high:
        logger.error(f"Invalid zone: low={low} >= high={high}")
        return False
    if low <= 0 or high <= 0:
        logger.error("Zone prices must be positive")
        return False
    return True


def validate_risk_params(entry: float, sl: float, tp: float, direction: str) -> bool:
    direction = direction.upper()
    if direction == "LONG":
        if not (sl < entry < tp):
            logger.error(f"Invalid LONG risk params: SL={sl}, Entry={entry}, TP={tp}")
            return False
    else:
        if not (tp < entry < sl):
            logger.error(f"Invalid SHORT risk params: SL={sl}, Entry={entry}, TP={tp}")
            return False
    return True
