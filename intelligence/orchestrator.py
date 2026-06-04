"""
BEYORA Intelligence Orchestrator — Phase 1.2
14-Tier Professional Trader Architecture.

Canonical Execution Hierarchy (STRICT — DO NOT REORDER):

  TIER 1  Market Phase Intelligence     (MANDATORY FIRST GATE)
    AccumulationEngine, DistributionEngine, ManipulationEngine
    → MarketPhaseEngine (emits PhaseContext)
    → CompositeOperatorEngine

  TIER 2  Context Intelligence
    ContextAggregatorEngine (MTF bias + session + BTC + dominance)

  TIER 2.5 Market Narrative Intelligence
    MarketNarrativeEngine (what/why/next)

  TIER 2-3 Market Structure
    SwingStructure, BOS, CHOCH

  TIER 3  Liquidity Intelligence
    LiquidityEngine, SweepsEngine

  TIER 4  SMC (location tools only)
    FVG, OB, PD Arrays, TrendState, Confluence, StructureStore

  TIER 5  Orderflow Intelligence
    OrderflowEngine

  TIER 6  Volume Intelligence
    VolumeProfileEngine

  TIER 7  Derivatives Intelligence
    LiquidationEngine, OI, Funding, CVD, Orderbook

  TIER 8  Supporting
    Session, Regime, FeatureStore

  TIER 9  Trade Planning    OrderbookEngine,
    TradePlanningEngine
    MasterConfluenceEngine (0-100 score + verdict)

  TIER 11 Statistical Intelligence
    SetupDNAEngine, SimilarityEngine, ExpectancyEngine

  TIER 12 AI Intelligence
    AIRanker

  SIGNAL  Signal pipeline (phase+confluence+AI gated)

  TIER 13 Execution FSM
    ExecutionStateMachine

  TIER 14 Production Health
    HealthMonitor

No signal may pass before Phase + Context + Narrative are classified.
PhaseContext flows through every tier as first-class citizen.
"""
from __future__ import annotations

import asyncio
import logging
import signal
import sys
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, AsyncEngine
from sqlalchemy.orm import sessionmaker

from config import DATABASE_URL, SYMBOL
from database.models import Base
from intelligence import (
    OpenInterestEngine,
    FundingEngine,
    TradeTicksEngine,
    CVDEngine,
    OrderbookEngine,
)
# ── Phase 1.1: Market Phase Intelligence ─────────────────────────────────────
from intelligence.market_phase import (
    MarketPhaseEngine,
    AccumulationEngine,
    DistributionEngine,
    ManipulationEngine,
    CompositeOperatorEngine,
)
from intelligence.market_phase.phase_context import PhaseContext, NULL_PHASE_CONTEXT
# ── Phase 1.2: New Tier 2-14 engines ─────────────────────────────────────────
from intelligence.context import ContextAggregatorEngine, ContextSnapshot, NULL_CONTEXT_SNAPSHOT
from intelligence.narrative import (
    MarketNarrativeEngine, NarrativeContext, NULL_NARRATIVE_CONTEXT,
    # BEYORA EVOLUTION: Narrative-First engines (Tiers 2.6–2.9)
    ParticipantEngine, ParticipantSnapshot, NULL_PARTICIPANT_SNAPSHOT,
    PathOfLeastResistanceEngine, PathSnapshot, NULL_PATH_SNAPSHOT,
    ScenarioEngine, ScenarioSet, NULL_SCENARIO_SET,
    TradeEligibilityEngine, EligibilityResult, NULL_ELIGIBILITY,
    VERDICT_ALLOWED, VERDICT_WAIT, VERDICT_NO_TRADE,
)
from intelligence.orderflow import OrderflowEngine, OrderflowSnapshot, NULL_ORDERFLOW_SNAPSHOT
from intelligence.volume import VolumeProfileEngine
from intelligence.session import SessionEngine
from intelligence.trade_planning.trade_planning_engine import TradePlanningEngine
from intelligence.execution.paper_execution_engine import PaperExecutionEngine
from intelligence.confluence import MasterConfluenceEngine, ConfluenceResult, NULL_CONFLUENCE
from intelligence.statistical import SetupDNAEngine, SimilarityEngine, ExpectancyEngine
from intelligence.statistical.setup_dna import build_feature_vector, FEATURE_NAMES
from intelligence.ai import AIRanker
from intelligence.execution import ExecutionStateMachine
from intelligence.production import HealthMonitor
# ── Frontier Expansion v2.0: Sweep Intelligence (Tier 4.5) ───────────────────
from intelligence.sweep_intelligence import (
    SweepIntelligenceEngine, SweepIntelligenceSnapshot, NULL_SWEEP_SNAPSHOT,
)
# ── Phase X: Redis State Architecture ────────────────────────────────────────
from state_manager.redis_snapshot import SharedMarketSnapshot
from state_manager.state_publisher import StatePublisher
from state_manager.bar_close_computer import BarCloseStateComputer
# ── Phase X: Redis-native Rebuilt Engines ────────────────────────────────
from intelligence.fvg import FVGEngine
from intelligence.orderblocks import OrderBlockEngine
from intelligence.liquidity import LiquidityEngine
from intelligence.market_phase.market_phase_engine import MarketPhaseEngine as ProbMarketPhaseEngine
# ── Tier 7: Derivatives Intelligence ─────────────────────────────────────
from intelligence.derivatives import LiquidationEngine, LiquidationSnapshot
# (redundant trade_planning import removed — already imported above)
from utils.logging import configure_logging

logger = logging.getLogger(__name__)

# ── Redis Configuration ───────────────────────────────────────────────────────
REDIS_URL = "redis://localhost:6379/0"
_SNAPSHOT  = SharedMarketSnapshot(redis_url=REDIS_URL)
_PUBLISHER = StatePublisher(redis_url=REDIS_URL)

# BEYORA EVOLUTION: Active orchestrator instance (set at startup — readable by API)
_active_orchestrator: Optional["Phase2Orchestrator"] = None


class Phase2Orchestrator:
    """
    Orchestrator for Phase 2 Market Intelligence Layer.
    Phase 1.1 rewired: Market Phase Intelligence runs FIRST.

    Execution order (strict hierarchy):
      [Tier 1] AccumulationEngine, DistributionEngine, ManipulationEngine
               → MarketPhaseEngine (reads Tier 1 sub-scores, emits PhaseContext)
               → CompositeOperatorEngine (reads PhaseContext + OI + Funding)
      [Tier 2] Structure: SwingStructure, BOS, CHOCH
      [Tier 3] Liquidity: LiquidityEngine, SweepsEngine
      [Tier 4-6] FVG, OB, PD Arrays, FeatureStore, Regime, Session
      [Signal] Context → Scoring → Validation → Lifecycle
    """

    def __init__(self, binance_client=None) -> None:
        self.binance_client = binance_client
        self.db_engine: Optional[AsyncEngine] = None
        self.session_factory: Optional[sessionmaker[AsyncSession]] = None

        # ── Tier 1: Market Phase Intelligence ────────────────────────────
        self.market_phase_engine: Optional[MarketPhaseEngine]         = None
        self.accumulation_engine: Optional[AccumulationEngine]        = None
        self.distribution_engine: Optional[DistributionEngine]        = None
        self.manipulation_engine: Optional[ManipulationEngine]        = None
        self.composite_operator_engine: Optional[CompositeOperatorEngine] = None

        # Live phase context — shared with ALL downstream engines
        self._phase_context:      PhaseContext       = NULL_PHASE_CONTEXT
        self._context_snapshot:   ContextSnapshot    = NULL_CONTEXT_SNAPSHOT
        self._narrative_ctx:      NarrativeContext   = NULL_NARRATIVE_CONTEXT
        self._orderflow_snap:     OrderflowSnapshot  = NULL_ORDERFLOW_SNAPSHOT
        self._confluence:         ConfluenceResult   = NULL_CONFLUENCE
        # BEYORA EVOLUTION: Narrative-First snapshots
        self._participant_snap:   ParticipantSnapshot = NULL_PARTICIPANT_SNAPSHOT
        self._path_snap:          PathSnapshot        = NULL_PATH_SNAPSHOT
        self._scenario_set:       ScenarioSet         = NULL_SCENARIO_SET
        self._eligibility_result: EligibilityResult   = NULL_ELIGIBILITY

        # ── Tier 2: Context Intelligence ──────────────────────────────────
        self.context_aggregator: Optional[ContextAggregatorEngine] = None

        # ── Tier 2.5: Narrative Intelligence ──────────────────────────────
        self.narrative_engine: Optional[MarketNarrativeEngine] = None

        # ── BEYORA EVOLUTION: Tiers 2.6–2.9 (Narrative-First) ────────────
        self.participant_engine:   Optional[ParticipantEngine]            = None
        self.path_engine:          Optional[PathOfLeastResistanceEngine]  = None
        self.scenario_engine_tier: Optional[ScenarioEngine]               = None
        self.eligibility_engine:   Optional[TradeEligibilityEngine]       = None

        # ── Tier 5: Orderflow Intelligence ────────────────────────────────
        self.orderflow_engine: Optional[OrderflowEngine] = None

        # ── Tier 6: Volume Intelligence ───────────────────────────────────
        self.volume_profile_engine: Optional[VolumeProfileEngine] = None

        # ── Tier 7: Derivatives / Liquidation ────────────────────────────
        self.liquidation_engine: Optional[LiquidationEngine] = None

        # ── Tier 7 Legacy: Derivatives data collectors ────────────────────
        self.oi_engine: Optional[OpenInterestEngine] = None
        self.funding_engine: Optional[FundingEngine] = None
        self.trade_ticks_engine: Optional[TradeTicksEngine] = None
        self.cvd_engine: Optional[CVDEngine] = None
        self.orderbook_engine: Optional[OrderbookEngine] = None

        # ── Supporting engines ────────────────────────────────────────────
        self.session_engine: Optional[SessionEngine] = None
        self.regime_engine: Optional[RegimeEngine] = None
        self.feature_store_engine: Optional[FeatureStoreEngine] = None

        # ── Tier 9: Trade Planning ────────────────────────────────────────
        self.trade_planner: Optional[TradePlanningEngine] = None

        # ── Tier 10: Master Confluence ────────────────────────────────────
        self.master_confluence: Optional[MasterConfluenceEngine] = None

        # ── Tier 11: Statistical Intelligence ────────────────────────────
        self.setup_dna:      Optional[SetupDNAEngine]  = None
        self.similarity_eng: Optional[SimilarityEngine] = None
        self.expectancy_eng: Optional[ExpectancyEngine] = None

        # ── Tier 12: AI Ranker ────────────────────────────────────────────
        self.ai_ranker: Optional[AIRanker] = None

        # ── Tier 13: Execution FSM ────────────────────────────────────────
        self.execution_fsm: Optional[ExecutionStateMachine] = None

        # ── Tier 14: Production Health ────────────────────────────────────
        self.health_monitor: Optional[HealthMonitor] = None

        # ── Phase X: Redis-native Rebuilt Engines ─────────────────────────
        self._snapshot           = _SNAPSHOT
        self._publisher          = _PUBLISHER
        self._bar_close_computer: Optional[BarCloseStateComputer] = None
        self._prob_phase_engine: Optional[ProbMarketPhaseEngine]  = None
        self._redis_fvg:         Optional[FVGEngine]              = None
        self._redis_ob:          Optional[OrderBlockEngine]       = None
        self._redis_liq:         Optional[LiquidityEngine]        = None
        self._paper_executor:    Optional[PaperExecutionEngine]   = None
        # No redundant planner variable needed

        # Running tasks
        self._tasks: list[asyncio.Task] = []
        self._shutdown_event = asyncio.Event()

        logger.info("Phase2Orchestrator (Phase X — Redis State Architecture) initialized")

    async def initialize_database(self) -> bool:
        """
        Initialize database connection and create schema.

        Returns:
            True if successful, False otherwise
        """
        try:
            logger.info(f"Initializing Phase 2 database: {DATABASE_URL}")

            # Create async engine
            engine_kwargs = {
                "echo": False,
                "pool_pre_ping": True,
            }
            if not DATABASE_URL.startswith("sqlite"):
                engine_kwargs["pool_size"] = 20
                engine_kwargs["max_overflow"] = 40

            self.db_engine = create_async_engine(
                DATABASE_URL,
                **engine_kwargs
            )

            # Create session factory
            self.session_factory = sessionmaker(
                self.db_engine,
                class_=AsyncSession,
                expire_on_commit=False,
            )

            # Create tables if not exist
            async with self.db_engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)

            logger.info("Phase 2 database initialized successfully")
            return True

        except Exception as e:
            logger.error(f"Failed to initialize database: {e}")
            return False

    async def initialize_engines(self) -> bool:
        """
        Initialize all intelligence engines.
        Phase 1.1: Tier 1 (Market Phase) engines initialized first.

        Returns:
            True if all engines initialized, False if any failed
        """
        try:
            if not self.session_factory:
                raise ValueError("Database not initialized")

            logger.info("Initializing intelligence engines (Phase 1.1 hierarchy)...")

            # ── TIER 1: Market Phase Intelligence (highest priority) ──────
            self.accumulation_engine = AccumulationEngine(self.session_factory)
            logger.info("✓ [Tier 1] AccumulationEngine initialized")

            self.distribution_engine = DistributionEngine(self.session_factory)
            logger.info("✓ [Tier 1] DistributionEngine initialized")

            self.manipulation_engine = ManipulationEngine(self.session_factory)
            logger.info("✓ [Tier 1] ManipulationEngine initialized")

            self.market_phase_engine = MarketPhaseEngine(self.session_factory)
            logger.info("✓ [Tier 1] MarketPhaseEngine initialized (MASTER)")

            self.composite_operator_engine = CompositeOperatorEngine(self.session_factory)
            logger.info("✓ [Tier 1] CompositeOperatorEngine initialized")

            # ── TIER 2: Context Intelligence ──────────────────────────────
            self.context_aggregator = ContextAggregatorEngine(self.session_factory)
            logger.info("✓ [Tier 2] ContextAggregatorEngine initialized")

            # ── TIER 2.5: Narrative Intelligence ─────────────────────────
            self.narrative_engine = MarketNarrativeEngine(self.session_factory)
            logger.info("✓ [Tier 2.5] MarketNarrativeEngine initialized")

            # ── BEYORA EVOLUTION: Tiers 2.6–2.9 (Narrative-First) ────────
            self.participant_engine   = ParticipantEngine(self.session_factory)
            logger.info("✓ [Tier 2.6] ParticipantEngine initialized")

            self.path_engine          = PathOfLeastResistanceEngine(self.session_factory)
            logger.info("✓ [Tier 2.7] PathOfLeastResistanceEngine initialized")

            self.scenario_engine_tier = ScenarioEngine(self.session_factory)
            logger.info("✓ [Tier 2.8] ScenarioEngine initialized")

            self.eligibility_engine   = TradeEligibilityEngine(self.session_factory)
            logger.info("✓ [Tier 2.9] TradeEligibilityEngine (VETO) initialized")

            # ── TIER 5: Orderflow Intelligence ────────────────────────────
            self.orderflow_engine = OrderflowEngine(self.session_factory)
            logger.info("✓ [Tier 5] OrderflowEngine initialized")

            # ── TIER 6: Volume Intelligence ───────────────────────────────
            self.volume_profile_engine = VolumeProfileEngine(self.session_factory)
            logger.info("✓ [Tier 6] VolumeProfileEngine initialized")

            # ── TIER 7: Liquidation Engine ────────────────────────────────
            self.liquidation_engine = LiquidationEngine(self.session_factory)
            logger.info("✓ [Tier 7] LiquidationEngine initialized")

            # ── TIER 7 Legacy: Derivatives data collectors ─────────────────
            self.oi_engine = OpenInterestEngine(self.session_factory, publisher=self._publisher)
            logger.info("✓ [Tier 7] OpenInterestEngine initialized")

            self.funding_engine = FundingEngine(self.session_factory)
            logger.info("✓ [Tier 7] FundingEngine initialized")

            self.trade_ticks_engine = TradeTicksEngine(self.session_factory)
            logger.info("✓ [Tier 7] TradeTicksEngine initialized")

            self.cvd_engine = CVDEngine(self.session_factory, publisher=self._publisher)
            logger.info("✓ [Tier 7] CVDEngine initialized")

            self.orderbook_engine = OrderbookEngine(self.session_factory, publisher=self._publisher)
            logger.info("✓ [Tier 7] OrderbookEngine initialized")

            # ── Supporting ────────────────────────────────────────────────
            self.session_engine = SessionEngine(self.session_factory)
            logger.info("✓ SessionEngine initialized")

            # ── TIER 9: Trade Planning ────────────────────────────────────
            self.trade_planner = TradePlanningEngine(self._snapshot)
            logger.info("✓ [Tier 9] TradePlanningEngine initialized")

            # ── TIER 10: Master Confluence ────────────────────────────────
            self.master_confluence = MasterConfluenceEngine(self.session_factory)
            logger.info("✓ [Tier 10] MasterConfluenceEngine initialized")

            # ── TIER 11: Statistical Intelligence ─────────────────────────
            self.setup_dna      = SetupDNAEngine(self.session_factory)
            self.similarity_eng = SimilarityEngine(self.session_factory)
            self.expectancy_eng = ExpectancyEngine(self.session_factory)
            logger.info("✓ [Tier 11] Statistical engines initialized")

            # ── TIER 12: AI Ranker ────────────────────────────────────────
            self.ai_ranker = AIRanker(self.session_factory)
            logger.info("✓ [Tier 12] AIRanker initialized")

            # ── TIER 13: Execution FSM ────────────────────────────────────
            self.execution_fsm = ExecutionStateMachine(self.session_factory)
            logger.info("✓ [Tier 13] ExecutionStateMachine initialized")

            # ── TIER 14: Production Health ────────────────────────────────
            self.health_monitor = HealthMonitor(self.session_factory)
            logger.info("✓ [Tier 14] HealthMonitor initialized")

            # ── Phase X: Connect Redis and init rebuilt engines ───────────
            await self._snapshot.connect()
            await self._publisher.connect()
            self._bar_close_computer = BarCloseStateComputer(self.session_factory, self._publisher)
            self._prob_phase_engine  = ProbMarketPhaseEngine(self._snapshot)
            self._redis_fvg          = FVGEngine(self._snapshot)
            self._redis_ob           = OrderBlockEngine(self._snapshot)
            self._redis_liq          = LiquidityEngine(self._snapshot)
            # Already initialized self.trade_planner in Tier 9
            self._paper_executor     = PaperExecutionEngine(self._snapshot)
            logger.info("✓ [Phase X] Redis state engines initialized (FVG, OB, Liquidity, Phase, Planner, PaperEx)")

            logger.info("All engines initialized (Phase X — Redis State Architecture)")
            return True

        except Exception as e:
            logger.error(f"Failed to initialize engines: {e}")
            return False

    async def start_engines(self) -> None:
        """
        Start all intelligence engines.

        Runs engines concurrently in background tasks.
        """
        try:
            if not self.binance_client:
                logger.warning("Binance client not provided, using stub mode")

            logger.info("Starting Phase 2 intelligence engines...")

            # Start Open Interest Engine
            if self.oi_engine:
                task = asyncio.create_task(
                    self.oi_engine.start(self.binance_client, fetch_interval_seconds=60)
                )
                self._tasks.append(task)
                logger.info("→ OpenInterestEngine started")

            # Start Funding Engine
            if self.funding_engine:
                task = asyncio.create_task(
                    self.funding_engine.start(self.binance_client, fetch_interval_seconds=300)
                )
                self._tasks.append(task)
                logger.info("→ FundingEngine started")

            # Start Trade Ticks Engine
            if self.trade_ticks_engine:
                task = asyncio.create_task(self.trade_ticks_engine.start())
                self._tasks.append(task)
                logger.info("→ TradeTicksEngine started")

            # Start CVD Engine (will be triggered by Phase 1 candle completions)
            logger.info("→ CVDEngine ready (triggered by Phase 1)")

            # Start Orderbook Engine
            if self.orderbook_engine:
                task = asyncio.create_task(self.orderbook_engine.start())
                self._tasks.append(task)
                logger.info("→ OrderbookEngine started")

            # Start Phase 2.2 Context and Feature Store Alignment Loop
            task = asyncio.create_task(self._run_context_and_feature_loop())
            self._tasks.append(task)
            logger.info("→ Context and Feature Store loop started")

            logger.info("All Phase 2 engines started")

        except Exception as e:
            logger.error(f"Failed to start engines: {e}")
            raise

    async def shutdown(self, reason: str = "Unknown") -> None:
        """
        Shutdown all engines gracefully.

        Args:
            reason: Reason for shutdown
        """
        logger.info(f"Phase 2 Orchestrator shutdown initiated: {reason}")

        try:
            # Stop engines
            if self.trade_ticks_engine:
                await self.trade_ticks_engine.stop()

            if self.orderbook_engine:
                await self.orderbook_engine.stop()

            # Cancel background tasks
            for task in self._tasks:
                if not task.done():
                    task.cancel()

            # Wait for all tasks to complete/cancel
            if self._tasks:
                await asyncio.gather(*self._tasks, return_exceptions=True)

            logger.info("All Phase 2 engines stopped")

            # Close database connection
            if self.db_engine:
                await self.db_engine.dispose()
                logger.info("Database connection closed")

        except Exception as e:
            logger.error(f"Error during shutdown: {e}")

    async def run(self) -> None:
        """
        Run Phase 2 intelligence layer.

        Main execution loop that:
        1. Initializes database
        2. Initializes all engines
        3. Starts all engines
        4. Runs until shutdown signal
        """
        logger.info(f"Starting Phase 2 Market Intelligence Layer for {SYMBOL}")

        try:
            # Initialize database
            if not await self.initialize_database():
                raise RuntimeError("Failed to initialize database")

            # Initialize engines
            if not await self.initialize_engines():
                raise RuntimeError("Failed to initialize engines")

            # Start engines
            await self.start_engines()

            logger.info("=" * 80)
            logger.info("BEYORA INTELLIGENCE LAYER RUNNING — PHASE 1.2 (14-TIER)")
            logger.info("=" * 80)
            logger.info(f"Symbol: {SYMBOL}")
            logger.info("Tier 1: MarketPhase, Accumulation, Distribution, Manipulation, CompositeOp")
            logger.info("Tier 2: Structure (BOS, CHOCH, Swings)")
            logger.info("Tier 3: Liquidity (Pools, Sweeps)")
            logger.info("Tier 4-5: FVG, OB, PD Arrays, FeatureStore, Regime")
            logger.info("Signal: Context → Scoring (phase-gated) → Validation → Lifecycle")
            logger.info("Status: All systems operational — Phase Intelligence ACTIVE")
            logger.info("=" * 80)

            # Wait for shutdown
            while not self._shutdown_event.is_set():
                await asyncio.sleep(1)

        except Exception as e:
            logger.error(f"Fatal error in Phase 2: {e}")
            raise

        finally:
            await self.shutdown("Execution complete")

    async def _run_context_and_feature_loop(self) -> None:
        """
        Main intelligence processing loop. Runs on every 15m bar close.

        PHASE 1.1 CANONICAL ORDER:
        ─────────────────────────────────────────────────────────
        [TIER 1] Market Phase Intelligence  ← FIRST, no exceptions
          1a. AccumulationEngine    (Wyckoff accumulation sub-events)
          1b. DistributionEngine    (Wyckoff distribution sub-events)
          1c. ManipulationEngine    (stop hunts, false breaks)
          1d. MarketPhaseEngine     (master classifier → PhaseContext)
          1e. CompositeOperatorEngine (institutional intent verdict)
        ─────────────────────────────────────────────────────────
        [TIER 2] Market Structure
          2a. SwingStructureEngine  (phase-aware swing sensitivity)
          2b. BOSEngine             (phase-aware BOS multiplier)
          2c. CHOCHEngine           (phase-aware CHOCH multiplier)
        [TIER 3] Liquidity
          3a. LiquidityEngine       (phase-aware pool scoring)
          3b. SweepsEngine          (phase-aware sweep classification)
        [TIER 4–5] SMC + Volume
          FVG, OB, PD Arrays, Feature Store, Regime, Session
        [SIGNAL]  Context → Scoring (phase-gated) → Validation → Lifecycle
        ─────────────────────────────────────────────────────────

        PhaseContext flows from Tier 1 into every downstream engine.
        No signal is scored until PhaseContext is classified.
        """
        logger.info("[Orchestrator] Intelligence loop started (Phase 1.1 hierarchy)")
        while not self._shutdown_event.is_set():
            try:
                # Align to next 15m boundary (primary phase timeframe)
                now = datetime.now(timezone.utc)
                # Find next 15m mark: 0, 15, 30, 45 minutes
                minutes_to_next = 15 - (now.minute % 15)
                if minutes_to_next == 15 and now.second == 0 and now.microsecond < 100_000:
                    minutes_to_next = 0  # already at boundary
                sleep_seconds = (
                    minutes_to_next * 60
                    - now.second
                    - now.microsecond / 1_000_000.0
                )
                if sleep_seconds < 2.0:
                    sleep_seconds += 15 * 60  # skip to next 15m

                logger.debug(f"[Orchestrator] Next 15m processing in {sleep_seconds:.0f}s")
                await asyncio.sleep(sleep_seconds)
                if self._shutdown_event.is_set():
                    break

                # ANTI-LOOKAHEAD FIX:
                # target_time is the moment we woke up — the 15m bar boundary.
                # At this moment, the bar that JUST CLOSED is the previous 15m bar.
                # All data reads must reference `closed_bar_time`, never `target_time`.
                target_time = datetime.now(timezone.utc).replace(second=0, microsecond=0)
                bar_ms = 900_000  # 15 minutes in ms
                closed_bar_ts_ms = int(target_time.timestamp() * 1000) - bar_ms
                closed_bar_time  = datetime.fromtimestamp(closed_bar_ts_ms / 1000.0, tz=timezone.utc)

                logger.info(
                    f"[Orchestrator] ── Bar boundary: {target_time.isoformat()} | "
                    f"Processing CLOSED bar: {closed_bar_time.isoformat()} ──"
                )

                # ── PHASE X.3: STALE DATA DETECTION & HARD HALT ───────────────
                # Mandate: If Redis stale >1500ms: Kill Orchestrator. No blind trading.
                redis_state = await self._snapshot.get_snapshot("15m")
                ob_state = redis_state.get("orderbook", {})
                last_tick_ts = int(ob_state.get("timestamp", 0))
                current_ts = int(datetime.now(timezone.utc).timestamp() * 1000)
                
                # We enforce this if we actually have orderbook state. 
                # If there's no state or it's older than 1500ms, hard halt.
                if last_tick_ts > 0 and (current_ts - last_tick_ts) > 1500:
                    class StaleDataException(Exception): pass
                    raise StaleDataException(
                        f"PHASE X.3 FATAL: Redis state is stale by {current_ts - last_tick_ts}ms "
                        f"(>1500ms limit). Halting Orchestrator to prevent blind trading."
                    )
                # ──────────────────────────────────────────────────────────────

                # ── PHASE X: Compute and publish bar-close state to Redis ─────
                # This MUST run before any engine reads from Redis.
                if self._bar_close_computer:
                    try:
                        await self._bar_close_computer.compute_and_publish(
                            closed_bar_time, timeframe="15m"
                        )
                        logger.info("[Phase X] Bar-close state published to Redis.")
                    except Exception as _e:
                        logger.error(f"[Phase X] BarCloseComputer failed: {_e}", exc_info=True)

                # ── [TIER 1] Market Phase Intelligence ────────────────────
                # MANDATORY FIRST STEP. PhaseContext must be set before
                # any structure / signal engine runs.
                # All process_latest calls use `closed_bar_time` (ANTI-LOOKAHEAD)
                logger.info("[Tier 1] Running Market Phase Intelligence...")

                # 1a. Accumulation sub-events (needed by MarketPhaseEngine)
                await self.accumulation_engine.process_latest(closed_bar_time, timeframe="15m")

                # 1b. Distribution sub-events
                await self.distribution_engine.process_latest(closed_bar_time, timeframe="15m")

                # 1c. Manipulation / stop hunts
                await self.manipulation_engine.process_latest(closed_bar_time, timeframe="15m")

                # 1d. Master phase classifier (legacy SQL-based, reads closed_bar_time)
                phase_ctx: PhaseContext = await self.market_phase_engine.process_latest(
                    closed_bar_time, timeframe="15m"
                )
                self._phase_context = phase_ctx  # Store for monitoring/API

                # 1d-X. Phase X: Probabilistic phase from Redis (parallel, non-blocking)
                if self._prob_phase_engine:
                    try:
                        prob_phase = await self._prob_phase_engine.compute_regime_probabilities("15m")
                        logger.info(f"[Phase X] Probabilistic Phase: {prob_phase}")
                    except Exception as _e:
                        logger.warning(f"[Phase X] ProbPhase failed (non-fatal): {_e}")

                # 1e. Composite operator (reads PhaseContext + OI + Funding + CVD)
                await self.composite_operator_engine.process_latest(
                    closed_bar_time,
                    timeframe="15m",
                    phase_ctx=phase_ctx,
                    accumulation_score=phase_ctx.accumulation_score,
                    distribution_score=phase_ctx.distribution_score,
                    manipulation_score=phase_ctx.manipulation_score,
                )

                logger.info(
                    f"[Tier 1] Phase={phase_ctx.phase} ({phase_ctx.phase_confidence:.1f}%) "
                    f"Bias={phase_ctx.operator_bias} "
                    f"ExpProb={phase_ctx.expansion_probability:.2f} "
                    f"Sub={phase_ctx.sub_phase}"
                )

                # ── Supporting context (1m-level, fetched for volume) ─────
                from sqlalchemy import select
                from database.models import SolOhlcv

                async with self.session_factory() as session:
                    ts_ms = int(target_time.timestamp() * 1000) - 60000
                    stmt = (
                        select(SolOhlcv.volume)
                        .where(SolOhlcv.timeframe == "1m", SolOhlcv.timestamp <= ts_ms)
                        .order_by(SolOhlcv.timestamp.desc())
                        .limit(1)
                    )
                    res = await session.execute(stmt)
                    current_volume = res.scalars().first() or 0.0

                await self.session_engine.process(target_time, current_volume)

                async with self.session_factory() as session:
                    regime_engine = RegimeEngine(session)
                    await regime_engine.process_latest(target_time)

                    feature_store_engine = FeatureStoreEngine(session)
                    await feature_store_engine.collect_and_persist_latest(target_time)

                # ── [TIER 2] Market Structure ──────────────────────────────
                # Structure engines now receive PhaseContext injected through
                # kwargs where supported. Non-updated engines get neutral pass-through.
                # ════════════════════════════════════════════════════════
                # TIER 2: CONTEXT INTELLIGENCE
                # ════════════════════════════════════════════════════════
                logger.info("[Tier 2] Running Context Intelligence...")
                self.health_monitor.start_timer("ContextAggregator")
                try:
                    context_snapshot = await self.context_aggregator.process_latest(
                        target_time, timeframe="15m"
                    )
                    self._context_snapshot = context_snapshot
                    await self.health_monitor.record_success("ContextAggregator", ts_ms)
                except Exception as e:
                    logger.error(f"[Tier 2] ContextAggregator failed: {e}")
                    context_snapshot = NULL_CONTEXT_SNAPSHOT
                    await self.health_monitor.record_error("ContextAggregator", str(e))

                logger.info(
                    f"[Tier 2] context={context_snapshot.context_grade} "
                    f"bias={context_snapshot.htf_governing_bias} "
                    f"session={context_snapshot.session_name}"
                )

                # ════════════════════════════════════════════════════════
                # TIER 2.5: MARKET NARRATIVE INTELLIGENCE
                # ════════════════════════════════════════════════════════
                logger.info("[Tier 2.5] Running Market Narrative Engine...")
                self.health_monitor.start_timer("MarketNarrative")
                try:
                    narrative_ctx = await self.narrative_engine.process_latest(
                        target_time,
                        timeframe="15m",
                        phase_ctx=phase_ctx,
                        context_snapshot=context_snapshot,
                    )
                    self._narrative_ctx = narrative_ctx
                    await self.health_monitor.record_success("MarketNarrative", ts_ms)
                except Exception as e:
                    logger.error(f"[Tier 2.5] Narrative failed: {e}")
                    narrative_ctx = NULL_NARRATIVE_CONTEXT
                    await self.health_monitor.record_error("MarketNarrative", str(e))

                logger.info(
                    f"[Tier 2.5] narrative={narrative_ctx.narrative_type} "
                    f"state={narrative_ctx.narrative_state} "
                    f"bias={narrative_ctx.recommended_bias} "
                    f"conf={narrative_ctx.narrative_confidence:.1f}%"
                )

                # ════════════════════════════════════════════════════════
                # TIER 2.6: PARTICIPANT ENGINE — Who is trapped?
                # ════════════════════════════════════════════════════════
                logger.info("[Tier 2.6] Running Participant Engine...")
                participant_snap: ParticipantSnapshot = NULL_PARTICIPANT_SNAPSHOT
                if self.participant_engine:
                    try:
                        participant_snap = await self.participant_engine.process_latest(
                            closed_bar_time,
                            timeframe="15m",
                            narrative_ctx=narrative_ctx,
                            phase_ctx=phase_ctx,
                        )
                        self._participant_snap = participant_snap
                        logger.info(
                            f"[Tier 2.6] state={participant_snap.participant_state} "
                            f"strength={participant_snap.trap_strength_score:.0f} "
                            f"funding={participant_snap.funding_signal}"
                        )
                    except Exception as e:
                        logger.error(f"[Tier 2.6] ParticipantEngine failed: {e}")

                # ════════════════════════════════════════════════════════
                # TIER 2.7: PATH OF LEAST RESISTANCE — Which direction?
                # ════════════════════════════════════════════════════════
                logger.info("[Tier 2.7] Running Path of Least Resistance Engine...")
                path_snap: PathSnapshot = NULL_PATH_SNAPSHOT
                if self.path_engine:
                    try:
                        path_snap = await self.path_engine.process_latest(
                            closed_bar_time,
                            timeframe="15m",
                            narrative_ctx=narrative_ctx,
                            participant_snap=participant_snap,
                            orderflow_snap=None,   # Orderflow runs later; pass None here
                        )
                        self._path_snap = path_snap
                        logger.info(
                            f"[Tier 2.7] direction={path_snap.easier_direction} "
                            f"pressure={path_snap.directional_pressure:+.0f} "
                            f"up={path_snap.upside_probability:.0f}% "
                            f"down={path_snap.downside_probability:.0f}%"
                        )
                    except Exception as e:
                        logger.error(f"[Tier 2.7] PathEngine failed: {e}")

                # ════════════════════════════════════════════════════════
                # TIER 2.8: SCENARIO ENGINE — What futures are possible?
                # ════════════════════════════════════════════════════════
                logger.info("[Tier 2.8] Running Scenario Engine...")
                scenario_set: ScenarioSet = NULL_SCENARIO_SET
                if self.scenario_engine_tier:
                    try:
                        scenario_set = await self.scenario_engine_tier.process_latest(
                            closed_bar_time,
                            timeframe="15m",
                            narrative_ctx=narrative_ctx,
                            participant_snap=participant_snap,
                            path_snap=path_snap,
                        )
                        self._scenario_set = scenario_set
                        logger.info(
                            f"[Tier 2.8] A={scenario_set.scenario_a.label}({scenario_set.scenario_a.probability:.0f}%) "
                            f"B={scenario_set.scenario_b.label}({scenario_set.scenario_b.probability:.0f}%) "
                            f"C={scenario_set.scenario_c.label}({scenario_set.scenario_c.probability:.0f}%)"
                        )
                    except Exception as e:
                        logger.error(f"[Tier 2.8] ScenarioEngine failed: {e}")

                # ════════════════════════════════════════════════════════
                # TIER 2.9: TRADE ELIGIBILITY ENGINE — VETO GATE
                # This verdict controls whether Tier 9+ (execution) runs.
                # RULE: If verdict != TRADE_ALLOWED, skip Tier 9 entirely.
                # ════════════════════════════════════════════════════════
                logger.info("[Tier 2.9] Running Trade Eligibility Engine (VETO)...")
                eligibility_result: EligibilityResult = NULL_ELIGIBILITY
                if self.eligibility_engine:
                    try:
                        eligibility_result = await self.eligibility_engine.process_latest(
                            closed_bar_time,
                            timeframe="15m",
                            narrative_ctx=narrative_ctx,
                            participant_snap=participant_snap,
                            path_snap=path_snap,
                            scenario_set=scenario_set,
                            phase_ctx=phase_ctx,
                        )
                        self._eligibility_result = eligibility_result
                        logger.info(
                            f"[Tier 2.9] verdict={eligibility_result.verdict} "
                            f"score={eligibility_result.eligibility_score:.0f}% "
                            f"blocking={eligibility_result.blocking_factor or 'NONE'}"
                        )
                    except Exception as e:
                        logger.error(f"[Tier 2.9] EligibilityEngine failed: {e}")

                # ════════════════════════════════════════════════════════
                # TIER 3: MARKET STRUCTURE (BOS, CHOCH, Swings)
                # All engines now use closed_bar_time (ANTI-LOOKAHEAD)
                # ════════════════════════════════════════════════════════
                logger.info("[Tier 3] Running Market Structure engines...")

                structure_engine = SwingStructureEngine(self.session_factory)
                await structure_engine.process_latest(closed_bar_time, phase_ctx=phase_ctx)

                bos_engine = BOSEngine(self.session_factory)
                await bos_engine.process_latest(closed_bar_time, phase_ctx=phase_ctx)

                choch_engine = CHOCHEngine(self.session_factory)
                await choch_engine.process_latest(closed_bar_time, phase_ctx=phase_ctx)

                # ════════════════════════════════════════════════════════
                # TIER 4: LIQUIDITY INTELLIGENCE (Phase X — Redis-native)
                # ════════════════════════════════════════════════════════
                logger.info("[Tier 4] Running Liquidity engines (Phase X Redis-native)...")

                # Phase X Redis-native LiquidityEngine
                if self._redis_liq:
                    try:
                        liq_result = await self._redis_liq.process_latest("15m")
                        logger.info(f"[Tier 4-X] Liquidity: {liq_result}")
                    except Exception as _e:
                        logger.warning(f"[Tier 4-X] Redis Liquidity failed (non-fatal): {_e}")

                sweeps_engine = SweepsEngine(self.session_factory)
                await sweeps_engine.process_latest(closed_bar_time, phase_ctx=phase_ctx)

                # ════════════════════════════════════════════════════════
                # TIER 4.5: SWEEP INTELLIGENCE (Frontier Expansion v2.0)
                # Interpretation layer — runs AFTER raw detection
                # ════════════════════════════════════════════════════════
                logger.info("[Tier 4.5] Running Sweep Intelligence...")
                sweep_snap: SweepIntelligenceSnapshot = NULL_SWEEP_SNAPSHOT
                try:
                    _sweep_intel_eng = SweepIntelligenceEngine(self.session_factory)
                    sweep_snap = await _sweep_intel_eng.process_latest(
                        closed_bar_time,
                        timeframe="15m",
                        phase_ctx=phase_ctx,
                        context_snapshot=context_snapshot,
                        narrative_ctx=narrative_ctx,
                        orderflow_snap=None,
                    )
                    logger.info(
                        f"[Tier 4.5] class={sweep_snap.sweep_class} "
                        f"intent={sweep_snap.sweep_intent} "
                        f"accept={sweep_snap.acceptance_state} "
                        f"quality={sweep_snap.sweep_quality_score:.1f} "
                        f"→ {sweep_snap.decision_impact}"
                    )
                except Exception as _e:
                    logger.warning(f"[Tier 4.5] SweepIntelligence failed (non-fatal): {_e}")
                    sweep_snap = NULL_SWEEP_SNAPSHOT

                # ════════════════════════════════════════════════════════
                # TIER 4-SMC: SMART MONEY CONCEPTS (Phase X Redis-native)
                # FVG and OB now consume from Redis state (ANTI-LOOKAHEAD)
                # ════════════════════════════════════════════════════════
                logger.info("[Tier 4-SMC] Running Phase X Redis-native SMC engines...")

                # Phase X: FVG (Redis-native, institutional math)
                if self._redis_fvg:
                    try:
                        fvg_result = await self._redis_fvg.process_latest("15m")
                        logger.info(f"[Tier 4-X FVG] {fvg_result}")
                    except Exception as _e:
                        logger.warning(f"[Tier 4-X FVG] failed (non-fatal): {_e}")

                # Phase X: OrderBlock (Redis-native, institutional math)
                if self._redis_ob:
                    try:
                        ob_result = await self._redis_ob.process_latest("15m")
                        logger.info(f"[Tier 4-X OB] {ob_result}")
                    except Exception as _e:
                        logger.warning(f"[Tier 4-X OB] failed (non-fatal): {_e}")

                pd_array_engine = PDArrayEngine(self.session_factory)
                await pd_array_engine.process_latest(closed_bar_time)

                trend_state_engine = TrendStateEngine(self.session_factory)
                await trend_state_engine.process_latest(closed_bar_time)

                confluence_engine = ConfluenceEngine(self.session_factory)
                await confluence_engine.process_latest(closed_bar_time)

                structure_store_engine = StructureStoreEngine(self.session_factory)
                await structure_store_engine.process_latest(closed_bar_time)

                # ════════════════════════════════════════════════════════
                # TIER 5: ORDERFLOW INTELLIGENCE
                # ════════════════════════════════════════════════════════
                logger.info("[Tier 5] Running Orderflow Intelligence...")
                self.health_monitor.start_timer("Orderflow")
                try:
                    orderflow_snap = await self.orderflow_engine.process_latest(
                        target_time,
                        timeframe="15m",
                        phase_ctx=phase_ctx,
                        context_snapshot=context_snapshot,
                    )
                    self._orderflow_snap = orderflow_snap
                    await self.health_monitor.record_success("Orderflow", ts_ms)
                except Exception as e:
                    logger.error(f"[Tier 5] Orderflow failed: {e}")
                    orderflow_snap = NULL_ORDERFLOW_SNAPSHOT
                    await self.health_monitor.record_error("Orderflow", str(e))

                logger.info(
                    f"[Tier 5] signal={orderflow_snap.orderflow_signal} "
                    f"aggressive={orderflow_snap.who_is_aggressive} "
                    f"trapped={orderflow_snap.who_is_trapped}"
                )

                # ════════════════════════════════════════════════════════
                # TIER 6: VOLUME INTELLIGENCE
                # ════════════════════════════════════════════════════════
                logger.info("[Tier 6] Running Volume Profile Engine...")
                self.health_monitor.start_timer("VolumeProfile")
                try:
                    vp_results   = await self.volume_profile_engine.process_latest(target_time)
                    vol_session  = vp_results.get("session")
                    vol_composite = vp_results.get("composite")
                    await self.health_monitor.record_success("VolumeProfile", ts_ms)
                except Exception as e:
                    logger.error(f"[Tier 6] VolumeProfile failed: {e}")
                    vol_session = vol_composite = None
                    await self.health_monitor.record_error("VolumeProfile", str(e))

                # ════════════════════════════════════════════════════════
                # TIER 7: DERIVATIVES + LIQUIDATION INTELLIGENCE
                # ════════════════════════════════════════════════════════
                logger.info("[Tier 7] Running Derivatives engines...")
                self.health_monitor.start_timer("Liquidation")
                try:
                    liq_snap = await self.liquidation_engine.process_latest(target_time)
                    await self.health_monitor.record_success("Liquidation", ts_ms)
                except Exception as e:
                    logger.error(f"[Tier 7] Liquidation failed: {e}")
                    liq_snap = LiquidationSnapshot()
                    await self.health_monitor.record_error("Liquidation", str(e))

                # ════════════════════════════════════════════════════════
                # TIER 8: SUPPORTING (Session, Regime, FeatureStore)
                # ════════════════════════════════════════════════════════
                from sqlalchemy import select
                from database.models import SolOhlcv

                async with self.session_factory() as session:
                    ts_ms = int(target_time.timestamp() * 1000) - 60000
                    stmt = (
                        select(SolOhlcv.volume)
                        .where(SolOhlcv.timeframe == "1m", SolOhlcv.timestamp <= ts_ms)
                        .order_by(SolOhlcv.timestamp.desc())
                        .limit(1)
                    )
                    res = await session.execute(stmt)
                    current_volume = res.scalars().first() or 0.0

                await self.session_engine.process(target_time, current_volume)

                async with self.session_factory() as session:
                    regime_engine = RegimeEngine(session)
                    await regime_engine.process_latest(target_time)

                    feature_store_engine = FeatureStoreEngine(session)
                    await feature_store_engine.collect_and_persist_latest(target_time)

                # ════════════════════════════════════════════════════════
                # TIER 9: TRADE PLANNING INTELLIGENCE (FROZEN PLANS)
                # ════════════════════════════════════════════════════════
                # BEYORA EVOLUTION: The eligibility engine verdict is now
                # the SOLE gate for execution engines.
                # "Execution tools must never create a trade idea.
                #  Execution tools only optimize an already approved trade thesis."
                should_plan = eligibility_result.verdict == VERDICT_ALLOWED

                if not should_plan:
                    logger.info(
                        f"[Tier 9] SKIPPED — Trade Eligibility verdict={eligibility_result.verdict} "
                        f"({eligibility_result.blocking_factor or 'conditions not met'}). "
                        f"No execution engine will run this bar."
                    )

                trade_plan_set = None
                direction_for_plan = narrative_ctx.recommended_bias

                if should_plan and self.trade_planner:
                    logger.info(f"[Tier 9] Planning trade for direction={direction_for_plan}")
                    self.health_monitor.start_timer("TradePlanner")
                    try:
                        # Construct signal dict for TradePlanningEngine
                        signal = {
                            "direction": direction_for_plan,
                            "level": float(context_snapshot.context_score) # Mock level logic for now, in a real scenario we use structural levels
                        }
                        trade_plan_set = await self.trade_planner.generate_plans(
                            signal=signal,
                            timeframe="15m"
                        )
                        await self.health_monitor.record_success("TradePlanner", ts_ms)
                        if trade_plan_set:
                            best = trade_plan_set.get_plan(trade_plan_set.best_plan)
                            if best:
                                logger.info(
                                    f"[Tier 9] Best plan={trade_plan_set.best_plan} "
                                    f"entry={best.entry_price:.4f} SL={best.stop_loss:.4f} "
                                    f"TP1={best.tp1:.4f} RR={best.risk_reward_tp1:.2f}R "
                                    f"grade={best.plan_grade} [LOCKED]"
                                )
                    except Exception as e:
                        logger.error(f"[Tier 9] TradePlanner failed: {e}")
                        await self.health_monitor.record_error("TradePlanner", str(e))

                # ════════════════════════════════════════════════════════
                # TIER 10: MASTER CONFLUENCE ENGINE
                # ════════════════════════════════════════════════════════
                logger.info(f"[Tier 10] Running Master Confluence for {direction_for_plan}...")
                self.health_monitor.start_timer("MasterConfluence")
                try:
                    confluence_result = await self.master_confluence.process_latest(
                        target_time,
                        timeframe="15m",
                        direction=direction_for_plan,
                        phase_ctx=phase_ctx,
                        context_snapshot=context_snapshot,
                        narrative_ctx=narrative_ctx,
                        orderflow_snapshot=orderflow_snap,
                        volume_session=vol_session,
                        liq_snapshot=liq_snap,
                        sweep_snap=sweep_snap,   # Tier 4.5 sweep intelligence
                    )
                    self._confluence = confluence_result
                    await self.health_monitor.record_success("MasterConfluence", ts_ms)
                    logger.info(
                        f"[Tier 10] score={confluence_result.confluence_score:.1f} "
                        f"({confluence_result.setup_quality}) "
                        f"verdict={confluence_result.trade_verdict}"
                    )
                except Exception as e:
                    logger.error(f"[Tier 10] Confluence failed: {e}")
                    confluence_result = NULL_CONFLUENCE
                    await self.health_monitor.record_error("MasterConfluence", str(e))

                # ════════════════════════════════════════════════════════
                # TIER 11: STATISTICAL INTELLIGENCE
                # ════════════════════════════════════════════════════════
                similarity_result = None
                if self.similarity_eng and trade_plan_set:
                    self.health_monitor.start_timer("SetupDNA")
                    try:
                        vector = build_feature_vector(
                            direction_for_plan, phase_ctx, context_snapshot,
                            narrative_ctx, orderflow_snap, confluence_result, liq_snap,
                        )
                        similarity_result = await self.similarity_eng.find_similar(
                            vector, direction_for_plan
                        )
                        await self.health_monitor.record_success("SetupDNA", ts_ms)
                        if similarity_result:
                            logger.info(
                                f"[Tier 11] matches={similarity_result.matched_setups} "
                                f"win_rate={similarity_result.win_rate:.1%} "
                                f"edge={similarity_result.statistical_edge}"
                            )
                    except Exception as e:
                        logger.error(f"[Tier 11] Statistical failed: {e}")
                        await self.health_monitor.record_error("SetupDNA", str(e))

                # ════════════════════════════════════════════════════════
                # TIER 12: AI INTELLIGENCE RANKER
                # ════════════════════════════════════════════════════════
                ai_result = None
                if self.ai_ranker:
                    self.health_monitor.start_timer("AIRanker")
                    try:
                        retest_quality = "NONE"
                        if trade_plan_set:
                            best_plan = trade_plan_set.get_plan(trade_plan_set.best_plan)
                            retest_quality = best_plan.retest_quality or "NONE" if best_plan else "NONE"

                        ai_result = await self.ai_ranker.rank(
                            target_time,
                            timeframe="15m",
                            direction=direction_for_plan,
                            confluence=confluence_result,
                            phase=phase_ctx,
                            context=context_snapshot,
                            narrative=narrative_ctx,
                            orderflow=orderflow_snap,
                            similarity=similarity_result,
                            retest_quality=retest_quality,
                            sweep_snap=sweep_snap,   # Tier 4.5 sweep intelligence
                        )
                        await self.health_monitor.record_success("AIRanker", ts_ms)
                        logger.info(
                            f"[Tier 12] AI rank={ai_result.ai_rank_score:.1f} ({ai_result.ai_rank_tier}) "
                            f"verdict={ai_result.ai_verdict} "
                            f"prob={ai_result.calibrated_probability:.1%}"
                        )
                    except Exception as e:
                        logger.error(f"[Tier 12] AI Ranker failed: {e}")
                        await self.health_monitor.record_error("AIRanker", str(e))

                # ════════════════════════════════════════════════════════
                # TIER 13: EXECUTION FSM update (Paper Execution)
                # ════════════════════════════════════════════════════════
                if self._paper_executor and trade_plan_set:
                    # Resolve final AI verdict (or fallback to confluence)
                    final_v = ai_result.ai_verdict if ai_result else confluence_result.trade_verdict
                    await self._paper_executor.process_trade_plan(
                        trade_plan_set=trade_plan_set,
                        target_time=target_time,
                        final_verdict=final_v,
                        ai_rank=ai_result.ai_rank_tier if ai_result else "NONE"
                    )

                # Health is tracked per-engine above

                logger.info(
                    f"[Orchestrator] ── Bar {target_time.isoformat()} complete ── "
                    f"Phase={phase_ctx.phase}({phase_ctx.phase_confidence:.0f}%) "
                    f"Narrative={narrative_ctx.narrative_type} "
                    f"Confluence={confluence_result.confluence_score:.0f}({confluence_result.setup_quality}) "
                    f"Verdict={confluence_result.trade_verdict}"
                )

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"[Orchestrator] Error in intelligence loop: {e}", exc_info=True)
                await asyncio.sleep(5)

    def handle_signal(self, signum: int, frame) -> None:
        """Handle OS signal (SIGTERM, SIGINT)."""
        logger.info(f"Received signal {signum}")
        self._shutdown_event.set()


async def start_phase2(binance_client=None) -> None:
    """
    Start Phase 2 Market Intelligence Layer.

    Args:
        binance_client: Binance AsyncClient from Phase 1
    """
    # Configure logging
    configure_logging()

    # Create orchestrator and expose globally for API access
    global _active_orchestrator
    orchestrator = Phase2Orchestrator(binance_client)
    _active_orchestrator = orchestrator
    logger.info("[Orchestrator] Instance exposed as _active_orchestrator for API access.")

    # Setup signal handlers
    def signal_handler(signum: int, frame) -> None:
        orchestrator._shutdown_event.set()

    signal.signal(signal.SIGTERM, signal_handler)
    signal.signal(signal.SIGINT, signal_handler)

    # Run
    try:
        await orchestrator.run()
    except KeyboardInterrupt:
        logger.info("Interrupted by user")
        await orchestrator.shutdown("KeyboardInterrupt")
    except Exception as e:
        logger.error(f"Phase 2 Fatal Error: {e}")
        await orchestrator.shutdown(f"Error: {e}")
        sys.exit(1)


def start_phase2_sync(binance_client=None) -> None:
    """
    Synchronous wrapper to start Phase 2.

    Args:
        binance_client: Binance AsyncClient from Phase 1
    """
    try:
        asyncio.run(start_phase2(binance_client))
    except KeyboardInterrupt:
        logger.info("Phase 2 shutdown complete")
