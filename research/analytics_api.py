"""
Analytics Dashboard API.

Exposes REST endpoints for the quantitative research metrics (Expectancy, Monte Carlo, 
Walk-Forward, Regime stats) so they can be consumed by a frontend dashboard.
Secured with a simple API key.
"""
from __future__ import annotations

import os
from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.security import APIKeyHeader
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

# In a real deployment, the session_factory would be injected or initialized here
# For now, we define a placeholder to satisfy the dependency injection typing
async_session_factory = None 
from database.models import (
    SolExpectancy, SolMonteCarlo, SolRegimeAnalytic, SolWalkForward, SolStrategyStatus
)

API_KEY = os.getenv("ANALYTICS_API_KEY", "default-dev-key")
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)

app = FastAPI(title="SOLUSDT Quant Analytics API", version="1.0.0")

async def get_api_key(api_key_header: str = Depends(api_key_header)):
    if api_key_header != API_KEY:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Could not validate API KEY"
        )
    return api_key_header

async def get_db():
    async with async_session_factory() as session:
        yield session


@app.get("/api/v1/health", tags=["System"])
async def health_check():
    return {"status": "ok", "service": "analytics_api"}


@app.get("/api/v1/strategy/status/{strategy_name}", tags=["Governance"])
async def get_strategy_status(strategy_name: str, session: AsyncSession = Depends(get_db), api_key: str = Depends(get_api_key)):
    stmt = select(SolStrategyStatus).where(SolStrategyStatus.strategy_name == strategy_name).limit(1)
    result = (await session.execute(stmt)).scalars().first()
    if not result:
        raise HTTPException(status_code=404, detail="Strategy not found")
    
    return {
        "strategy_name": result.strategy_name,
        "status": result.status,
        "reason": result.reason,
        "last_updated_at": result.last_updated_at
    }


@app.get("/api/v1/backtest/{backtest_id}/expectancy", tags=["Research"])
async def get_expectancy(backtest_id: str, session: AsyncSession = Depends(get_db), api_key: str = Depends(get_api_key)):
    stmt = select(SolExpectancy).where(SolExpectancy.backtest_id == backtest_id)
    results = list((await session.execute(stmt)).scalars().all())
    
    return [{"timeframe": r.timeframe, "expectancy": r.expectancy, "profit_factor": r.profit_factor, "win_rate": r.win_rate} for r in results]


@app.get("/api/v1/backtest/{backtest_id}/monte_carlo", tags=["Research"])
async def get_monte_carlo(backtest_id: str, session: AsyncSession = Depends(get_db), api_key: str = Depends(get_api_key)):
    stmt = select(SolMonteCarlo).where(SolMonteCarlo.backtest_id == backtest_id).limit(1)
    result = (await session.execute(stmt)).scalars().first()
    if not result:
        raise HTTPException(status_code=404, detail="Monte Carlo not found")
        
    return {
        "simulations": result.simulation_runs,
        "expected_drawdown": result.expected_drawdown,
        "worst_case_drawdown": result.worst_case_drawdown,
        "risk_of_ruin": result.risk_of_ruin
    }


@app.get("/api/v1/backtest/{backtest_id}/regimes", tags=["Research"])
async def get_regimes(backtest_id: str, session: AsyncSession = Depends(get_db), api_key: str = Depends(get_api_key)):
    stmt = select(SolRegimeAnalytic).where(SolRegimeAnalytic.backtest_id == backtest_id)
    results = list((await session.execute(stmt)).scalars().all())
    
    return [{"regime": r.market_regime, "win_rate": r.win_rate, "expectancy": r.expectancy} for r in results]

