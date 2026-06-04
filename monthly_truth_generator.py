"""
PHASE 11.5 MODULE 9: MONTHLY INSTITUTIONAL REVIEW
=================================================
Runs all Phase 11.5 Reality Engines and writes their output to monthly_truth_report.md.
Answers: Does BEYORA survive the live market?
"""
import asyncio
import logging
from datetime import datetime
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker

from intelligence.statistical.edge_stability_engine import EdgeStabilityEngine
from intelligence.statistical.regime_survival_engine import RegimeSurvivalEngine
from intelligence.statistical.confidence_honesty_engine import ConfidenceHonestyEngine
from intelligence.ml.shadow_ml_arena import ShadowMLArena
from intelligence.statistical.false_edge_detector import FalseEdgeDetector
from intelligence.statistical.setup_survival_engine import SetupSurvivalEngine
from intelligence.statistical.capital_readiness_engine import CapitalReadinessEngine

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

DB_URL = "sqlite+aiosqlite:///beyora.db"

async def generate_monthly_truth():
    engine = create_async_engine(DB_URL)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    
    # Init Engines
    stability = EdgeStabilityEngine(session_factory)
    survival = RegimeSurvivalEngine(session_factory)
    honesty = ConfidenceHonestyEngine(session_factory)
    arena = ShadowMLArena(session_factory)
    false_edge = FalseEdgeDetector(session_factory)
    setup_surv = SetupSurvivalEngine(session_factory)
    
    cap_gate = CapitalReadinessEngine(
        session_factory, stability, survival, honesty, arena, false_edge, setup_surv
    )
    
    logger.info("Executing Phase 11.5 Reality Engines...")
    
    # Run Analytics
    stab_rep = await stability.calculate_stability()
    surv_rep = await survival.calculate_survival()
    hon_rep = await honesty.verify_honesty()
    arena_rep = await arena.evaluate_arena()
    fe_rep = await false_edge.detect_false_edges()
    setup_rep = await setup_surv.run_survival_test()
    cap_rep = await cap_gate.evaluate_readiness()
    
    logger.info("Compiling Markdown Report...")
    
    md = f"""# BEYORA Monthly Institutional Truth Report
**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
**Total Live Trades Audited:** {hon_rep.get('sample_size', 0)}

## Capital Gate V2 (Phase 12 Eligibility)
- **Readiness:** `{cap_rep.get('readiness')}`
"""
    if cap_rep.get('reasons'):
        md += "### Gatekeeper Output:\n"
        for r in cap_rep.get('reasons', []):
            md += f"- {r}\n"

    md += f"""
## Edge Stability 
- **Status:** {stab_rep.get('stability_status', 'N/A')}
- **7-Day Expectancy:** {stab_rep.get('windows', {}).get('7d', {}).get('exp', 0.0)}R
- **90-Day Expectancy:** {stab_rep.get('windows', {}).get('90d', {}).get('exp', 0.0)}R

## Regime Survival
- **Survival Score:** {surv_rep.get('survival_score', 0.0)}% of regimes are profitable.

## Setup Survival Test
- **Best Setup:** {setup_rep.get('best_setup', {}).get('setup', 'N/A')} ({setup_rep.get('best_setup', {}).get('expectancy', 0.0)}R)
- **Worst Setup:** {setup_rep.get('worst_setup', {}).get('setup', 'N/A')} ({setup_rep.get('worst_setup', {}).get('expectancy', 0.0)}R)
- **Most Durable:** {setup_rep.get('most_durable', {}).get('setup', 'N/A')}
- **Most Fragile:** {setup_rep.get('most_fragile', {}).get('setup', 'N/A')}

## False Edge Detector
- **Is Clean:** {fe_rep.get('is_clean', False)}
"""
    for alert in fe_rep.get('false_edge_alerts', []):
        md += f"- [WARNING] {alert}\n"

    md += f"""
## Confidence Honesty
- **Brier Score:** {hon_rep.get('brier_score', 0.0)}
- **Expected Calibration Error (ECE):** {hon_rep.get('expected_calibration_error', 0.0)}%

## Shadow ML Arena
- **Agreement Rate with Rules:** {arena_rep.get('agreement_rate', 0.0)}%
- **Accuracy:** {arena_rep.get('accuracy', 0.0)}%
- **ML Shadow Expectancy:** {arena_rep.get('shadow_expectancy_r', 0.0)}R
"""

    with open("monthly_truth_report.md", "w") as f:
        f.write(md)
        
    logger.info("monthly_truth_report.md generated successfully.")

if __name__ == "__main__":
    asyncio.run(generate_monthly_truth())
