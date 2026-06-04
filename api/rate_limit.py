import time
import logging
from fastapi import Request, HTTPException, status, Depends
import redis.asyncio as redis
from project.config.config import REDIS_URL

logger = logging.getLogger(__name__)
redis_client = redis.from_url(REDIS_URL, decode_responses=True)

class RateLimiter:
    """Redis-backed Token Bucket rate limiter."""

    def __init__(self, requests: int = 5, window: int = 60):
        self.requests = requests
        self.window = window

    async def __call__(self, request: Request):
        # Extract IP (handle proxies in production)
        client_ip = request.client.host if request.client else "unknown"
        path = request.url.path
        
        # We uniquely bucket by IP and Path
        key = f"rate_limit:{path}:{client_ip}"
        
        try:
            current_count = await redis_client.get(key)
            if current_count and int(current_count) >= self.requests:
                logger.warning("AUDIT: Rate limit exceeded for IP %s on %s", client_ip, path)
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Too many requests. Please try again later."
                )
            
            pipe = redis_client.pipeline()
            pipe.incr(key)
            pipe.expire(key, self.window, nx=True)
            await pipe.execute()
            
        except redis.RedisError as e:
            logger.error("Redis connection error during rate limiting: %s", e)
            # Fail open or closed? For high security, fail closed or fallback to memory.
            # Here we fail open to prevent total outage if Redis blips, but log heavily.

# Instance for auth (strict 5/min)
auth_rate_limit = RateLimiter(requests=5, window=60)
# Instance for standard endpoints (e.g., 60/min)
standard_rate_limit = RateLimiter(requests=60, window=60)
