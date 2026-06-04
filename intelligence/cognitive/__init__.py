"""
BEYORA Cognitive Architecture Foundation
Intelligent Sentiment Phase 1.1
=================================================
This package represents the core cognitive sequence of the BEYORA brain.
It is built strictly on the 10-level cognitive chain:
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

from .level_1_data import Level1DataAwareness
from .level_2_market import Level2MarketAwareness
from .level_3_structure import Level3StructureAwareness
from .level_4_liquidity import Level4LiquidityAwareness
from .level_5_location import Level5SmartMoneyLocation
from .level_6_phase import Level6MarketPhaseAwareness
from .level_7_orderflow import Level7OrderflowAwareness
from .level_8_context import Level8ContextAwareness
from .level_9_planning import Level9TradePlanning
from .level_10_confluence import Level10ConfluenceIntelligence
from .level_11_market_memory import Level11MarketMemory
from .level_12_statistical_memory import Level12StatisticalMemory
from .level_13_ai_intelligence import Level13AIIntelligence
from .level_14_market_psychology import Level14MarketPsychology
from .level_15_self_critic import Level15SelfCritic
from .level_16_trade_coach import Level16TradeCoach
from .level_17_meta_learning import Level17MetaLearning
from .level_18_debate_system import Level18DebateSystem
from .level_19_research_engine import Level19ResearchEngine
from .level_20_probabilistic_futures import Level20ProbabilisticFutures
from .level_21_meta_cognition import Level21MetaCognition
from .cognitive_orchestrator import CognitiveOrchestrator

__all__ = [
    "Level1DataAwareness",
    "Level2MarketAwareness",
    "Level3StructureAwareness",
    "Level4LiquidityAwareness",
    "Level5SmartMoneyLocation",
    "Level6MarketPhaseAwareness",
    "Level7OrderflowAwareness",
    "Level8ContextAwareness",
    "Level9TradePlanning",
    "Level10ConfluenceIntelligence",
    "Level11MarketMemory",
    "Level12StatisticalMemory",
    "Level13AIIntelligence",
    "Level14MarketPsychology",
    "Level15SelfCritic",
    "Level16TradeCoach",
    "Level17MetaLearning",
    "Level18DebateSystem",
    "Level19ResearchEngine",
    "Level20ProbabilisticFutures",
    "Level21MetaCognition",
    "CognitiveOrchestrator"
]
