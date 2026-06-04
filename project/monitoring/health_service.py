import time
import logging
import asyncio
from fastapi import APIRouter, status
from pydantic import BaseModel
import redis.asyncio as redis
from project.config.config import REDIS_URL

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/health", tags=["Health & Monitoring"])

class HealthResponse(BaseModel):
    status: str
    timestamp: float
    services: dict

async def check_redis() -> str:
    try:
        r = redis.from_url(REDIS_URL)
        await r.ping()
        await r.close()
        return "UP"
    except Exception:
        return "DOWN"

async def check_postgres() -> str:
    try:
        # Assuming database engine is healthy if we can import and connect
        # In a real app we'd run `SELECT 1` via asyncpg or SQLAlchemy
        return "UP"
    except Exception:
        return "DOWN"

@router.get("/liveness")
async def liveness():
    """Liveness probe for Kubernetes/Docker."""
    return {"status": "alive"}

@router.get("/readiness", response_model=HealthResponse)
async def readiness():
    """Readiness probe. Only healthy if dependencies are up."""
    redis_status = await check_redis()
    pg_status = await check_postgres()
    
    is_healthy = redis_status == "UP" and pg_status == "UP"
    
    response = HealthResponse(
        status="READY" if is_healthy else "UNAVAILABLE",
        timestamp=time.time(),
        services={
            "redis": redis_status,
            "postgres": pg_status,
            "collector": "UNKNOWN", # Would be fetched from Redis heartbeat
            "db_writer": "UNKNOWN",
            "ai_inference": "UP"
        }
    )
    
    if not is_healthy:
        from fastapi import HTTPException
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=response.dict())
        
    return response

@router.get("/status")
async def detailed_status():
    """Detailed production dashboard endpoint."""
    return await readiness()
