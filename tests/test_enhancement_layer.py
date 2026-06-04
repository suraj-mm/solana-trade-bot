import pytest
from backend.alerts.alert_rules import AlertRules
from backend.utils.validators import EnhancementValidators

def test_alert_rules_confidence_drop():
    old_state = {"confidence": 90}
    new_state = {"confidence": 70}
    alerts = AlertRules.evaluate_confidence_drop(old_state, new_state)
    assert len(alerts) == 1
    assert alerts[0]["alert_type"] == "TRADE_RISK"

def test_validators():
    valid_payload = {
        "signal_id": "123",
        "symbol": "SOLUSDT",
        "direction": "LONG",
        "entry_price": 145.0
    }
    assert EnhancementValidators.validate_signal_payload(valid_payload) == True
    
    invalid_payload = {"symbol": "SOLUSDT"}
    assert EnhancementValidators.validate_signal_payload(invalid_payload) == False
