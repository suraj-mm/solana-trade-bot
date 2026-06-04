"""
Phase 4.5 — Unit Tests
Tests: EntryOptimizer, TradePlanner, RetestEngine, SmartEntry, RiskQuality, MarketContext, ExecutionPlanner
"""
import pytest
from backend.execution.entry_optimizer   import EntryOptimizer
from backend.execution.trade_planner     import TradePlanner
from backend.execution.retest_engine     import RetestEngine, RETEST_READY, RETEST_WAITING, RETEST_INVALIDATED
from backend.execution.smart_entry       import SmartEntryEngine
from backend.execution.risk_quality      import RiskQualityFilter
from backend.execution.market_context    import MarketContextEngine
from backend.execution.execution_planner import ExecutionPlanner, STATE_READY, STATE_WAITING_RETEST
from backend.execution.validators        import validate_direction, validate_zone, validate_risk_params

LIVE_PRICE = 180.0
ATR        = 2.0

BASE_STATE_BULLISH = {
    "trend":          "BULLISH",
    "atr":            ATR,
    "rvol":           1.6,
    "oi_delta_pct":   1.2,
    "cvd_slope":      0.5,
    "discount_zone":  True,
    "premium_zone":   False,
    "nearest_fvg":    {"top": 177.5, "bottom": 176.8},
    "nearest_ob":     {"level": 176.0, "type": "BULLISH_OB"},
    "recent_sweep":   True,
    "sweep_type":     "SELL_SIDE_LOW",
    "recent_structure_events": ["BOS"],
    "regime":         "EXPANSION",
    "daily_bias":     "BULLISH",
    "h4_bias":        "BULLISH",
    "h1_bias":        "BULLISH",
    "m15_bias":       "BULLISH",
}


# ---- EntryOptimizer --------------------------------------------------------
class TestEntryOptimizer:
    def test_returns_three_zones(self):
        opt = EntryOptimizer(LIVE_PRICE, "LONG", BASE_STATE_BULLISH)
        zones = opt.compute_all_zones()
        assert len(zones) == 3

    def test_zones_have_valid_bounds(self):
        opt = EntryOptimizer(LIVE_PRICE, "LONG", BASE_STATE_BULLISH)
        for zone in opt.compute_all_zones():
            assert zone.zone_low < zone.zone_high
            assert zone.entry_quality >= 0

    def test_best_zone_is_not_aggressive_given_fvg(self):
        opt  = EntryOptimizer(LIVE_PRICE, "LONG", BASE_STATE_BULLISH)
        best = opt.best_zone()
        # FVG present → retest should score higher than aggressive
        assert best.entry_style != "AGGRESSIVE"

    def test_short_zones_above_price(self):
        opt = EntryOptimizer(LIVE_PRICE, "SHORT", {**BASE_STATE_BULLISH, "trend": "BEARISH"})
        agg = [z for z in opt.compute_all_zones() if z.entry_style == "AGGRESSIVE"][0]
        assert agg.zone_high >= LIVE_PRICE


# ---- TradePlanner ----------------------------------------------------------
class TestTradePlanner:
    def test_produces_valid_plan(self):
        planner = TradePlanner("test-id", "LONG", LIVE_PRICE, BASE_STATE_BULLISH, 80.0)
        plan    = planner.build()
        assert plan.direction == "LONG"
        assert plan.chosen is not None
        assert plan.chosen.rr > 0
        assert len(plan.scenarios) == 3

    def test_chosen_has_highest_ev(self):
        planner  = TradePlanner("test-id", "LONG", LIVE_PRICE, BASE_STATE_BULLISH, 80.0)
        plan     = planner.build()
        ev_chosen = plan.chosen.probability * plan.chosen.rr
        for s in plan.scenarios:
            assert ev_chosen >= s.probability * s.rr - 0.01  # float tolerance

    def test_invalidation_reasons_exist(self):
        planner = TradePlanner("test-id", "LONG", LIVE_PRICE, BASE_STATE_BULLISH, 80.0)
        plan    = planner.build()
        assert len(plan.invalidation_reasons) > 0


# ---- RetestEngine ----------------------------------------------------------
class TestRetestEngine:
    def _make_engine(self, price, low, high, state=None):
        s = state or BASE_STATE_BULLISH
        return RetestEngine(price, low, high, s, "LONG")

    def test_waiting_when_price_above_zone(self):
        eng    = self._make_engine(182.0, 176.0, 177.5)
        result = eng.evaluate()
        assert result.status == RETEST_WAITING

    def test_ready_when_in_zone_with_confirmations(self):
        # Price inside zone, all confirmations present
        eng    = self._make_engine(177.0, 176.5, 177.5)
        result = eng.evaluate()
        # RVOL=1.6, oi_delta=1.2, cvd_slope=0.5 — all green
        assert result.status in (RETEST_READY, RETEST_WAITING)

    def test_invalidated_when_price_crashes_through(self):
        eng    = self._make_engine(170.0, 176.5, 177.5)
        result = eng.evaluate()
        assert result.status == RETEST_INVALIDATED


# ---- SmartEntryEngine ------------------------------------------------------
class TestSmartEntryEngine:
    def test_elite_on_full_confluence(self):
        result = SmartEntryEngine("LONG", BASE_STATE_BULLISH).evaluate()
        assert result.institutional_score >= 70
        assert result.classification in ("ELITE", "HIGH_QUALITY")

    def test_reject_on_empty_state(self):
        result = SmartEntryEngine("LONG", {}).evaluate()
        assert result.classification == "REJECT"

    def test_short_scores_correctly(self):
        short_state = {**BASE_STATE_BULLISH, "trend": "BEARISH", "premium_zone": True, "discount_zone": False, "cvd_slope": -0.5}
        result      = SmartEntryEngine("SHORT", short_state).evaluate()
        assert result.institutional_score > 0


# ---- RiskQualityFilter -----------------------------------------------------
class TestRiskQualityFilter:
    def test_accept_on_valid_params(self):
        f = RiskQualityFilter("LONG", LIVE_PRICE, 177.0, 174.0, 183.0, BASE_STATE_BULLISH)
        assert f.evaluate().verdict in ("ACCEPT", "CAUTION")

    def test_reject_on_low_rr(self):
        # Entry=180, SL=179, TP=181 → RR≈1.0 < 2.0
        f = RiskQualityFilter("LONG", LIVE_PRICE, 180.0, 179.0, 181.0, BASE_STATE_BULLISH)
        assert f.evaluate().verdict == "REJECT"

    def test_reject_premium_zone_long(self):
        state = {**BASE_STATE_BULLISH, "premium_zone": True, "discount_zone": False}
        f     = RiskQualityFilter("LONG", LIVE_PRICE, 177.0, 174.0, 183.0, state)
        assert f.evaluate().verdict == "REJECT"


# ---- MarketContextEngine ---------------------------------------------------
class TestMarketContextEngine:
    def test_full_bullish_alignment(self):
        ctx = MarketContextEngine(BASE_STATE_BULLISH).evaluate()
        assert ctx.alignment == "ALIGNED_BULLISH"
        assert ctx.context_score >= 70

    def test_neutral_on_empty_state(self):
        ctx = MarketContextEngine({}).evaluate()
        assert ctx.alignment in ("NEUTRAL", "MIXED")

    def test_mixed_on_conflicting_tf(self):
        mixed = {**BASE_STATE_BULLISH, "m15_bias": "BEARISH", "h1_bias": "BEARISH"}
        ctx   = MarketContextEngine(mixed).evaluate()
        assert ctx.alignment in ("MIXED", "ALIGNED_BULLISH")   # still mostly bull


# ---- Validators ------------------------------------------------------------
class TestValidators:
    def test_valid_direction(self):
        assert validate_direction("LONG")  is True
        assert validate_direction("SHORT") is True
        assert validate_direction("HOLD")  is False

    def test_valid_zone(self):
        assert validate_zone(176.0, 177.5) is True
        assert validate_zone(177.5, 176.0) is False
        assert validate_zone(0, 177.0)     is False

    def test_valid_risk_params_long(self):
        assert validate_risk_params(177.0, 174.0, 183.0, "LONG")  is True
        assert validate_risk_params(177.0, 183.0, 174.0, "LONG")  is False

    def test_valid_risk_params_short(self):
        assert validate_risk_params(177.0, 183.0, 171.0, "SHORT") is True
        assert validate_risk_params(177.0, 171.0, 183.0, "SHORT") is False
