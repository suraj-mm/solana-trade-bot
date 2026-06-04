"""
Decision Operating System (DOS) API Layer.

Exposes the final synthesized institutional intelligence to the frontend, 
execution engines, or remote dashboards via FastAPI.
"""
from fastapi import APIRouter, Depends, HTTPException
from typing import Dict, Any
from api.security import verify_jwt

# In production, these endpoints would inject the active session_factory and query PostgreSQL
# from database.session import get_db

dos_router = APIRouter(prefix="/api/v1/dos", tags=["Decision Operating System"], dependencies=[Depends(verify_jwt)])


@dos_router.get("/decision/{signal_id}")
async def get_executive_decision(signal_id: str) -> Dict[str, Any]:
    """Returns the ONE final institutional verdict for a specific signal."""
    # Mocking the DB fetch for structural integrity
    return {
        "signal_id": signal_id,
        "verdict": "HIGH_CONVICTION_LONG",
        "probability": 0.847,
        "expected_rr": 2.8,
        "risk_level": "MODERATE",
        "reasoning": {
            "ai_rank": "A+",
            "explanation": "Signal ranked A+ under MODERATE risk with BULLISH bias."
        },
        "invalidation_criteria": {
            "price_level": "Sweep low broken",
            "flow_level": "OI collapse or CVD divergence"
        }
    }


@dos_router.get("/narrative")
async def get_market_narrative() -> Dict[str, Any]:
    """Returns the current macro market narrative in analyst-readable format."""
    return {
        "market_state": "TRENDING",
        "bias": "BULLISH",
        "narrative_text": "Market is currently expanding after a successful liquidity sweep below major support. Open interest is increasing, suggesting new participation. Orderflow remains buyer-dominant, supporting continuation."
    }


@dos_router.get("/risk")
async def get_risk_state() -> Dict[str, Any]:
    """Returns the global systemic risk terminal state."""
    return {
        "current_risk_state": "SAFE",
        "expected_volatility": 0.012,
        "signal_concentration": 0.25
    }


@dos_router.get("/explanations/{signal_id}")
async def get_ai_explanations(signal_id: str) -> Dict[str, Any]:
    """Returns the local SHAP-driven explanation for an AI's decision on a signal."""
    return {
        "signal_id": signal_id,
        "confidence_score": 0.88,
        "top_contributors": {
            "OI Expansion": "+17",
            "Strong Sweep": "+15",
            "Bullish FVG": "+14",
            "Positive CVD": "+12",
            "Trend Alignment": "+10"
        }
    }


@dos_router.get("/replay/{signal_id}")
async def get_trade_replay(signal_id: str) -> Dict[str, Any]:
    """Returns the exact historical timeline state for educational or debug replay."""
    return {
        "signal_id": signal_id,
        "reconstruction_data": {
            "market_structure": "BULLISH_TREND",
            "ai_reasoning": "A+ Expectancy",
            "reconstruction_timestamp": "2026-05-29T18:00:00Z"
        }
    }
