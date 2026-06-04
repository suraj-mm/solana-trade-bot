from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from api.dos_api import dos_router
from api.auth_api import router as auth_router
from api.terminal_api import terminal_router
from api.ws_stream import ws_router, redis_listener
from api.intelligence_api import router as intelligence_router
import asyncio

app = FastAPI(
    title="SOL Futures Intelligence Platform API",
    description="Institutional Decision Operating System API Layer — Phase 1.2",
    version="1.2.0"
)

# CORS config
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.on_event("startup")
async def startup_event():
    asyncio.create_task(redis_listener())

app.include_router(auth_router, prefix="/api/v1/auth", tags=["Authentication"])
app.include_router(dos_router)
app.include_router(terminal_router)
app.include_router(ws_router)
app.include_router(intelligence_router)   # Phase 1.2: 14-Tier Intelligence API
