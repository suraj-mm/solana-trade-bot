"""
BEYORA Cognitive Orchestrator
Intelligent Sentiment Phase 1.1 (10-Level Cognitive Chain)
=================================================
Replaces the 14-Tier pipeline with a strictly sequential 10-Level Cognitive Chain:

DATA ↓ AWARENESS ↓ UNDERSTANDING ↓ NARRATIVE ↓ INTENT ↓ PLANNING ↓ CONVICTION ↓ DECISION

Levels:
1. DATA AWARENESS
2. MARKET AWARENESS
3. STRUCTURE AWARENESS
4. LIQUIDITY AWARENESS
5. SMART MONEY LOCATION
6. MARKET PHASE AWARENESS
7. ORDERFLOW AWARENESS
8. CONTEXT AWARENESS
9. TRADE PLANNING
10. CONFLUENCE INTELLIGENCE
11. MARKET MEMORY
12. STATISTICAL MEMORY
13. AI INTELLIGENCE
14. MARKET PSYCHOLOGY
15. SELF CRITIC
16. TRADE COACH
17. META LEARNING
18. DEBATE SYSTEM
19. RESEARCH ENGINE
20. PROBABILISTIC FUTURES
21. META COGNITION
"""

import logging
import asyncio
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from sqlalchemy.orm import sessionmaker

from intelligence.cognitive.level_1_data import Level1DataAwareness
from intelligence.cognitive.level_2_market import Level2MarketAwareness
from intelligence.cognitive.level_3_structure import Level3StructureAwareness
from intelligence.cognitive.level_4_liquidity import Level4LiquidityAwareness
from intelligence.cognitive.level_5_location import Level5SmartMoneyLocation
from intelligence.cognitive.level_6_phase import Level6MarketPhaseAwareness
from intelligence.cognitive.level_7_orderflow import Level7OrderflowAwareness
from intelligence.cognitive.level_8_context import Level8ContextAwareness
from intelligence.cognitive.level_9_planning import Level9TradePlanning
from intelligence.cognitive.level_10_confluence import Level10ConfluenceIntelligence
from intelligence.cognitive.level_11_market_memory import Level11MarketMemory
from intelligence.cognitive.level_12_statistical_memory import Level12StatisticalMemory
from intelligence.cognitive.level_13_ai_intelligence import Level13AIIntelligence
from intelligence.cognitive.level_14_market_psychology import Level14MarketPsychology
from intelligence.cognitive.level_15_self_critic import Level15SelfCritic
from intelligence.cognitive.level_16_trade_coach import Level16TradeCoach
from intelligence.cognitive.level_17_meta_learning import Level17MetaLearning
from intelligence.cognitive.level_18_debate_system import Level18DebateSystem
from intelligence.cognitive.level_19_research_engine import Level19ResearchEngine
from intelligence.cognitive.level_20_probabilistic_futures import Level20ProbabilisticFutures
from intelligence.cognitive.level_21_meta_cognition import Level21MetaCognition

logger = logging.getLogger(__name__)

class CognitiveOrchestrator:
    def __init__(self, session_factory: sessionmaker[AsyncSession]):
        self.session_factory = session_factory
        
        # Instantiate the 10 Cognitive Levels
        self.level_1 = Level1DataAwareness(session_factory)
        self.level_2 = Level2MarketAwareness(session_factory)
        self.level_3 = Level3StructureAwareness(session_factory)
        self.level_4 = Level4LiquidityAwareness(session_factory)
        self.level_5 = Level5SmartMoneyLocation(session_factory)
        self.level_6 = Level6MarketPhaseAwareness(session_factory)
        self.level_7 = Level7OrderflowAwareness(session_factory)
        self.level_8 = Level8ContextAwareness(session_factory)
        self.level_9 = Level9TradePlanning(session_factory)
        self.level_10 = Level10ConfluenceIntelligence(session_factory)
        self.level_11 = Level11MarketMemory(session_factory)
        self.level_12 = Level12StatisticalMemory(session_factory)
        self.level_13 = Level13AIIntelligence(session_factory)
        self.level_14 = Level14MarketPsychology(session_factory)
        self.level_15 = Level15SelfCritic(session_factory)
        self.level_16 = Level16TradeCoach(session_factory)
        self.level_17 = Level17MetaLearning(session_factory)
        self.level_18 = Level18DebateSystem(session_factory)
        self.level_19 = Level19ResearchEngine(session_factory)
        self.level_20 = Level20ProbabilisticFutures(session_factory)
        self.level_21 = Level21MetaCognition(session_factory)

    async def execute_cognitive_chain(self, target_time: datetime):
        """
        Executes the 10-level cognitive chain sequentially.
        The output of each layer feeds the next.
        """
        logger.info(f"--- Executing BEYORA Cognitive Chain for {target_time.isoformat()} ---")

        # LEVEL 1: DATA AWARENESS
        logger.info("[Level 1] Data Awareness...")
        l1_facts = await self.level_1.observe(target_time)

        # LEVEL 2: MARKET AWARENESS
        logger.info("[Level 2] Market Awareness...")
        l2_state = await self.level_2.interpret(target_time, l1_facts)

        # LEVEL 3: STRUCTURE AWARENESS
        # Note: phase_ctx is technically unknown until Level 6. 
        # We pass None (NULL_PHASE_CONTEXT) to gather raw un-biased structure facts first.
        logger.info("[Level 3] Structure Awareness...")
        l3_narrative = await self.level_3.understand(target_time, l2_state, phase_ctx=None)

        # LEVEL 4: LIQUIDITY AWARENESS
        logger.info("[Level 4] Liquidity Awareness...")
        l4_liquidity = await self.level_4.understand(target_time, l3_narrative, phase_ctx=None)

        # LEVEL 5: SMART MONEY LOCATION
        logger.info("[Level 5] Smart Money Location...")
        l5_location = await self.level_5.locate(target_time, l4_liquidity)

        # LEVEL 6: MARKET PHASE AWARENESS
        # This level consumes the raw structure and location data to determine the true phase.
        logger.info("[Level 6] Market Phase Awareness...")
        l6_phase = await self.level_6.understand(target_time, l5_location)
        phase_ctx = l6_phase.get("phase_ctx")

        # LEVEL 7: ORDERFLOW AWARENESS
        logger.info("[Level 7] Orderflow Awareness...")
        l7_orderflow = await self.level_7.understand(target_time, l6_phase)

        # LEVEL 8: CONTEXT AWARENESS
        logger.info("[Level 8] Context Awareness...")
        l8_context = await self.level_8.understand(target_time, l7_orderflow, phase_ctx=phase_ctx)

        # LEVEL 9: TRADE PLANNING
        logger.info("[Level 9] Trade Planning...")
        l9_plan = await self.level_9.plan(target_time, l8_context)

        # LEVEL 10: CONFLUENCE INTELLIGENCE
        logger.info("[Level 10] Confluence Intelligence...")
        l10_confluence = await self.level_10.decide(target_time, l9_plan)

        # LEVEL 11: MARKET MEMORY
        logger.info("[Level 11] Market Memory...")
        l11_memory = await self.level_11.recall(target_time, l10_confluence)

        # LEVEL 12: STATISTICAL MEMORY
        logger.info("[Level 12] Statistical Memory...")
        l12_stats = await self.level_12.quantify(target_time, l11_memory)

        # LEVEL 13: AI INTELLIGENCE
        logger.info("[Level 13] AI Intelligence...")
        l13_ai = await self.level_13.rank(target_time, l12_stats)

        # LEVEL 14: MARKET PSYCHOLOGY
        logger.info("[Level 14] Market Psychology...")
        l14_psychology = await self.level_14.analyze(target_time, l13_ai)

        # LEVEL 15: SELF CRITIC
        logger.info("[Level 15] Self Critic...")
        l15_critic = await self.level_15.criticize(target_time, l14_psychology)

        # LEVEL 16: TRADE COACH
        logger.info("[Level 16] Trade Coach...")
        l16_coach = await self.level_16.explain(target_time, l15_critic)

        # LEVEL 17: META LEARNING
        logger.info("[Level 17] Meta Learning...")
        l17_learning = await self.level_17.adapt(target_time, l16_coach)

        # LEVEL 18: DEBATE SYSTEM
        logger.info("[Level 18] Debate System...")
        l18_debate = await self.level_18.debate(target_time, l17_learning)

        # LEVEL 19: RESEARCH ENGINE
        logger.info("[Level 19] Research Engine...")
        l19_research = await self.level_19.research(target_time, l18_debate)

        # LEVEL 20: PROBABILISTIC FUTURES
        logger.info("[Level 20] Probabilistic Futures...")
        l20_futures = await self.level_20.model(target_time, l19_research)

        # LEVEL 21: META COGNITION
        logger.info("[Level 21] Meta Cognition...")
        l21_meta = await self.level_21.reflect(target_time, l20_futures)

        logger.info(f"--- BEYORA Cognitive Chain Complete. Verdict: {l21_meta.get('final_cognitive_verdict')} ---")
        return l21_meta
