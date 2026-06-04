from typing import Dict, Any, List

class AlertRules:
    """
    Defines heuristics for generating alerts based on state changes.
    """
    @staticmethod
    def evaluate_confidence_drop(old_state: Dict[str, Any], new_state: Dict[str, Any]) -> List[Dict[str, Any]]:
        alerts = []
        old_conf = old_state.get("confidence", 100)
        new_conf = new_state.get("confidence", 100)
        
        if old_conf - new_conf >= 15:
            alerts.append({
                "alert_type": "TRADE_RISK",
                "severity": "WARNING",
                "title": "Confidence Drop Detected",
                "message": f"AI Confidence dropped significantly from {old_conf}% to {new_conf}%",
                "alert_score": 60.0
            })
        return alerts

    @staticmethod
    def evaluate_structure_invalidation(new_state: Dict[str, Any]) -> List[Dict[str, Any]]:
        alerts = []
        if new_state.get("structure_invalidated", False):
            alerts.append({
                "alert_type": "STRUCTURE_FAILURE",
                "severity": "CRITICAL",
                "title": "Structure Invalidated",
                "message": "Market structure has shifted against the active trade.",
                "alert_score": 95.0
            })
        return alerts

    @staticmethod
    def evaluate_all(old_state: Dict[str, Any], new_state: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Runs all heuristics and aggregates alerts.
        """
        alerts = []
        alerts.extend(AlertRules.evaluate_confidence_drop(old_state, new_state))
        alerts.extend(AlertRules.evaluate_structure_invalidation(new_state))
        return alerts
