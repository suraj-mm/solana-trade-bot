"""
PHASE Ω.2 — AUTHORITY CERTIFICATION

Measure and assign authority levels to every engine:
- Predictive Power
- Expectancy Contribution
- Win Rate Contribution
- Calibration Contribution
- Decision Impact

Authority Levels:
- VETO: Can block any trade
- GOVERNOR: Can reject/downgrade
- ADVISOR: Provides input, no veto power
- EXECUTION: Core to trade generation
- DECORATIVE: Generated but unused
"""

from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any
from enum import Enum
import json
import logging
from pathlib import Path
from datetime import datetime

logger = logging.getLogger(__name__)


class EngineType(Enum):
    """Types of trading engines in BEYORA."""
    HTF_CONTEXT = "htf_context"
    MARKET_PHASE = "market_phase"
    NARRATIVE = "narrative"
    ORDERFLOW = "orderflow"
    LIQUIDITY = "liquidity"
    SIMILARITY = "similarity"
    EXPECTANCY = "expectancy"
    SELF_CRITIC = "self_critic"
    FUNDING = "funding"
    OPEN_INTEREST = "open_interest"
    FAILURE_PATTERNS = "failure_patterns"
    SHADOW_ML = "shadow_ml"


@dataclass
class AuthorityMetrics:
    """Measured authority metrics for an engine."""
    engine_type: EngineType
    engine_name: str
    
    # Predictive power (0-100)
    predictive_power: float
    
    # Contribution to expectancy (basis points, -10000 to +10000)
    expectancy_contribution: float
    
    # Contribution to win rate (percentage, -100 to +100)
    win_rate_contribution: float
    
    # Calibration accuracy (0-100)
    calibration_accuracy: float
    
    # Decision impact (0-100, how often does this engine change the outcome?)
    decision_impact: float
    
    # Veto probability (0-1, how often does this engine block trades?)
    veto_probability: float
    
    # Authority level assigned based on metrics
    authority_level: str  # VETO / GOVERNOR / ADVISOR / EXECUTION / DECORATIVE
    
    # Rationale
    rationale: str = ""
    
    # False positive rate (trades approved that lost)
    false_positive_rate: float = 0.0
    
    # False negative rate (trades rejected that would have won)
    false_negative_rate: float = 0.0
    
    # Rejection count
    trades_rejected: int = 0
    
    # Approval count
    trades_approved: int = 0


@dataclass
class AuthorityMatrix:
    """Complete authority certification matrix."""
    generated_at: datetime
    period: str  # e.g., "last_200_trades"
    
    engines: list[AuthorityMetrics] = field(default_factory=list)
    
    # Summary stats
    veto_engines: list[str] = field(default_factory=list)
    governor_engines: list[str] = field(default_factory=list)
    advisor_engines: list[str] = field(default_factory=list)
    execution_engines: list[str] = field(default_factory=list)
    decorative_engines: list[str] = field(default_factory=list)
    
    def to_dict(self) -> dict[str, Any]:
        """Export matrix to dictionary."""
        return {
            "generated_at": self.generated_at.isoformat(),
            "period": self.period,
            "veto_engines": self.veto_engines,
            "governor_engines": self.governor_engines,
            "advisor_engines": self.advisor_engines,
            "execution_engines": self.execution_engines,
            "decorative_engines": self.decorative_engines,
            "engines": [
                {
                    "engine_type": m.engine_type.value,
                    "engine_name": m.engine_name,
                    "predictive_power": m.predictive_power,
                    "expectancy_contribution": m.expectancy_contribution,
                    "win_rate_contribution": m.win_rate_contribution,
                    "calibration_accuracy": m.calibration_accuracy,
                    "decision_impact": m.decision_impact,
                    "veto_probability": m.veto_probability,
                    "authority_level": m.authority_level,
                    "rationale": m.rationale,
                    "false_positive_rate": m.false_positive_rate,
                    "false_negative_rate": m.false_negative_rate,
                    "trades_rejected": m.trades_rejected,
                    "trades_approved": m.trades_approved,
                }
                for m in self.engines
            ],
        }
    
    def export_markdown(self, output_file: Path | str) -> None:
        """Export authority matrix as markdown report."""
        output_path = Path(output_file)
        
        with open(output_path, "w") as f:
            f.write("# BEYORA AUTHORITY MATRIX\n\n")
            f.write(f"**Generated:** {self.generated_at.isoformat()}\n")
            f.write(f"**Period:** {self.period}\n\n")
            
            # VETO Engines
            f.write("## VETO ENGINES\n")
            f.write("These engines can block any trade.\n\n")
            for engine_name in self.veto_engines:
                engine = next((e for e in self.engines if e.engine_name == engine_name), None)
                if engine:
                    f.write(f"### {engine.engine_name}\n")
                    f.write(f"- **Predictive Power:** {engine.predictive_power:.1f}/100\n")
                    f.write(f"- **Decision Impact:** {engine.decision_impact:.1f}%\n")
                    f.write(f"- **Veto Probability:** {engine.veto_probability:.2%}\n")
                    f.write(f"- **False Positive Rate:** {engine.false_positive_rate:.2%}\n")
                    f.write(f"- **Rationale:** {engine.rationale}\n\n")
            
            # GOVERNOR Engines
            f.write("## GOVERNOR ENGINES\n")
            f.write("These engines can reject or downgrade trades.\n\n")
            for engine_name in self.governor_engines:
                engine = next((e for e in self.engines if e.engine_name == engine_name), None)
                if engine:
                    f.write(f"### {engine.engine_name}\n")
                    f.write(f"- **Predictive Power:** {engine.predictive_power:.1f}/100\n")
                    f.write(f"- **Decision Impact:** {engine.decision_impact:.1f}%\n")
                    f.write(f"- **Expectancy Contribution:** {engine.expectancy_contribution:.0f} bps\n")
                    f.write(f"- **Rationale:** {engine.rationale}\n\n")
            
            # EXECUTION Engines
            f.write("## EXECUTION ENGINES\n")
            f.write("These engines are core to trade generation.\n\n")
            for engine_name in self.execution_engines:
                engine = next((e for e in self.engines if e.engine_name == engine_name), None)
                if engine:
                    f.write(f"### {engine.engine_name}\n")
                    f.write(f"- **Predictive Power:** {engine.predictive_power:.1f}/100\n")
                    f.write(f"- **Win Rate Contribution:** {engine.win_rate_contribution:.1f}%\n")
                    f.write(f"- **Calibration Accuracy:** {engine.calibration_accuracy:.1f}%\n")
                    f.write(f"- **Rationale:** {engine.rationale}\n\n")
            
            # ADVISOR Engines
            f.write("## ADVISOR ENGINES\n")
            f.write("These engines provide input but lack veto power.\n\n")
            for engine_name in self.advisor_engines:
                engine = next((e for e in self.engines if e.engine_name == engine_name), None)
                if engine:
                    f.write(f"### {engine.engine_name}\n")
                    f.write(f"- **Predictive Power:** {engine.predictive_power:.1f}/100\n")
                    f.write(f"- **Rationale:** {engine.rationale}\n\n")
            
            # DECORATIVE Engines
            if self.decorative_engines:
                f.write("## DECORATIVE ENGINES\n")
                f.write("⚠️ These engines are generated but do NOT influence decisions.\n\n")
                for engine_name in self.decorative_engines:
                    engine = next((e for e in self.engines if e.engine_name == engine_name), None)
                    if engine:
                        f.write(f"### {engine.engine_name} ❌\n")
                        f.write(f"- **Status:** UNUSED - Candidate for deletion\n")
                        f.write(f"- **Rationale:** {engine.rationale}\n\n")
        
        logger.info(f"Exported authority matrix to {output_path}")


class AuthorityCertifier:
    """Certifies engine authority based on forensics data."""
    
    @staticmethod
    def assign_authority(metrics: AuthorityMetrics) -> str:
        """Assign authority level based on metrics."""
        
        # VETO: High predictive power + high decision impact + low false positive rate
        if (metrics.predictive_power >= 75 and 
            metrics.decision_impact >= 70 and 
            metrics.false_positive_rate <= 0.15 and
            metrics.veto_probability >= 0.3):
            return "VETO"
        
        # GOVERNOR: Good predictive power + moderate decision impact
        if (metrics.predictive_power >= 65 and 
            metrics.decision_impact >= 50 and
            metrics.expectancy_contribution >= 200):
            return "GOVERNOR"
        
        # EXECUTION: Core predictive power but moderate impact
        if (metrics.predictive_power >= 60 and 
            metrics.decision_impact >= 40):
            return "EXECUTION"
        
        # ADVISOR: Some predictive power but low impact
        if metrics.predictive_power >= 50:
            return "ADVISOR"
        
        # DECORATIVE: Low predictive power and minimal impact
        return "DECORATIVE"
