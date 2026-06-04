"""
PHASE 11.1 MODULE 7: WEEKLY TRUTH AUDIT
=======================================
Combines all integrity reports into a single weekly_truth_audit.md.
"""
import asyncio
import logging
from datetime import datetime
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker

from intelligence.integrity.expectancy_truth_engine import ExpectancyTruthEngine
from intelligence.integrity.phase_accuracy_engine import PhaseAccuracyEngine
from intelligence.integrity.memory_leak_sentinel import MemoryLeakSentinel
from intelligence.integrity.redis_truth_guardian import RedisTruthGuardian
from intelligence.integrity.data_corruption_firewall import DataCorruptionFirewall
from intelligence.integrity.confidence_honesty_enforcer import ConfidenceHonestyEnforcer
from intelligence.integrity.system_trust_score import SystemTrustScore

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

DB_URL = "sqlite+aiosqlite:///beyora.db"

async def generate_truth_audit():
    engine = create_async_engine(DB_URL)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    
    # Init Integrity Engines
    expectancy = ExpectancyTruthEngine(session_factory)
    phase = PhaseAccuracyEngine(session_factory)
    memory = MemoryLeakSentinel()
    redis = RedisTruthGuardian()
    data_fw = DataCorruptionFirewall()
    confidence = ConfidenceHonestyEnforcer(session_factory)
    trust_engine = SystemTrustScore()
    
    logger.info("Executing Phase 11.1 Integrity Engines...")
    
    # Run
    exp_rep = await expectancy.verify_expectancy()
    phase_rep = await phase.verify_phase_accuracy()
    mem_rep = memory.check_resources()
    redis_rep = redis.check_redis_integrity()
    data_rep = data_fw.generate_report()
    conf_rep = await confidence.enforce_honesty()
    
    # Convert local statuses to unified strings (PASS/WARNING/FAIL etc)
    exp_status = exp_rep.get("status", "ERROR")
    if exp_status == "VERIFIED": exp_status = "PASS"
    
    ph_status = phase_rep.get("status", "ERROR")
    if ph_status == "VERIFIED": ph_status = "PASS"

    trust_res = trust_engine.calculate_score(
        expectancy_status=exp_status,
        phase_status=ph_status,
        redis_status=redis_rep.get("status", "ERROR"),
        memory_status=mem_rep.get("status", "ERROR"),
        data_status=data_rep.get("status", "ERROR"),
        confidence_status=conf_rep.get("status", "ERROR")
    )
    
    logger.info("Compiling Markdown Audit...")
    
    md = f"""# BEYORA Weekly Truth & Integrity Audit
**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

## System Trust Score
- **Score:** {trust_res.get('trust_score')}/100
- **Category:** `{trust_res.get('category')}`
"""
    if trust_res.get('penalties'):
        md += "### Active Integrity Penalties:\n"
        for p in trust_res.get('penalties', []):
            md += f"- [WARNING] {p}\n"

    md += f"""
## Expectancy Truth Engine
- **Status:** `{exp_status}`
"""
    for alert in exp_rep.get('alerts', []):
        md += f"- [WARNING] {alert}\n"

    md += f"""
## Phase Accuracy Engine
- **Status:** `{ph_status}`
- **Average Accuracy:** {phase_rep.get('average_phase_accuracy', 0.0)}%
"""
    for alert in phase_rep.get('alerts', []):
        md += f"- [WARNING] {alert}\n"

    md += f"""
## Memory Leak Sentinel
- **Status:** `{mem_rep.get('status', 'ERROR')}`
- **Memory Used:** {mem_rep.get('metrics', {}).get('memory_mb', 0)}MB
"""
    for alert in mem_rep.get('alerts', []):
        md += f"- [WARNING] {alert}\n"

    md += f"""
## Redis Truth Guardian
- **Status:** `{redis_rep.get('status', 'ERROR')}`
- **Safe Mode Active:** {redis_rep.get('safe_mode_active', False)}
"""
    for alert in redis_rep.get('alerts', []):
        md += f"- [WARNING] {alert}\n"

    md += f"""
## Data Corruption Firewall
- **Status:** `{data_rep.get('status', 'ERROR')}`
- **Records Monitored:** {data_rep.get('records_monitored', 0)}

## Confidence Honesty Enforcer
- **Status:** `{conf_rep.get('status', 'ERROR')}`
- **Expected Calibration Error (ECE):** {conf_rep.get('expected_calibration_error', 0.0)}%
"""
    for action in conf_rep.get('enforcement_actions', []):
        md += f"- [ENFORCEMENT] {action}\n"

    with open("weekly_truth_audit.md", "w") as f:
        f.write(md)
        
    logger.info("weekly_truth_audit.md generated successfully.")

if __name__ == "__main__":
    asyncio.run(generate_truth_audit())
