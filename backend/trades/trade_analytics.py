class TradeAnalytics:
    """
    Calculates RR achieved, PnL, and performance metrics post-trade.
    """
    @staticmethod
    def calculate_achieved_rr(entry: float, close: float, stop_loss: float, direction: str) -> float:
        if direction.upper() == "LONG":
            risk = entry - stop_loss
            reward = close - entry
        else:
            risk = stop_loss - entry
            reward = entry - close
            
        if risk <= 0:
            return 0.0
            
        return round(reward / risk, 2)

    @staticmethod
    def calculate_profit_loss_percent(entry: float, close: float, direction: str) -> float:
        if direction.upper() == "LONG":
            return round(((close - entry) / entry) * 100, 2)
        else:
            return round(((entry - close) / entry) * 100, 2)
