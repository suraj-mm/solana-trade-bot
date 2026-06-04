from typing import Dict, Any
from database.models import TradeJournal

class JournalAnalytics:
    """
    Retrieves and formats forensic data for AI post-trade explainability and analysis.
    """
    @staticmethod
    def extract_failure_features(journal: TradeJournal) -> Dict[str, Any]:
        """
        Extracts key features from snapshots to determine why a trade might have failed.
        """
        features = {}
        if journal.market_snapshot:
            features["volatility"] = journal.market_snapshot.get("volatility")
            features["regime"] = journal.market_snapshot.get("regime")
            
        if journal.ai_snapshot:
            features["confidence"] = journal.ai_snapshot.get("confidence")
            
        return features

    @staticmethod
    def compare_snapshots(old_journal: TradeJournal, new_journal: TradeJournal) -> Dict[str, Any]:
        """
        Compares two market environments for similarity.
        """
        return {
            "regime_match": old_journal.market_snapshot.get("regime") == new_journal.market_snapshot.get("regime"),
            # Expand with more complex tensor or distance metrics for AI compatibility
        }
