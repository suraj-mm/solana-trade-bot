import asyncio
import logging
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
import redis.asyncio as redis
from redis.exceptions import ConnectionError as RedisConnectionError
import os

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379")

logger = logging.getLogger(__name__)

ws_router = APIRouter(tags=["WebSocket Stream"])

class ConnectionManager:
    def __init__(self):
        self.active_connections: list[WebSocket] = []
        self.redis_client = redis.from_url(REDIS_URL, decode_responses=True)

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)
        logger.info("WebSocket connected. Total clients: %d", len(self.active_connections))

    def disconnect(self, websocket: WebSocket):
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)
            logger.info("WebSocket disconnected. Total clients: %d", len(self.active_connections))

    async def broadcast(self, message: str):
        for connection in self.active_connections:
            try:
                await connection.send_text(message)
            except Exception as e:
                logger.error("Error sending message to client: %s", e)

manager = ConnectionManager()

# Background task to listen to Redis and broadcast
async def redis_listener():
    """Listens to Redis streams or PubSub and broadcasts to connected websockets."""
    try:
        pubsub = manager.redis_client.pubsub()
        await pubsub.subscribe("ui_live_updates")
        
        logger.info("Started Redis listener for UI WebSocket broadcasting")
        async for message in pubsub.listen():
            if message["type"] == "message":
                data = message["data"]
                await manager.broadcast(data)
    except RedisConnectionError:
        logger.warning("Redis is offline. WebSocket broadcasting is disabled.")
    except asyncio.CancelledError:
        logger.info("Redis listener task cancelled.")
    except Exception as e:
        logger.error("Redis listener encountered an error: %s", e)
    finally:
        try:
            await pubsub.unsubscribe("ui_live_updates")
        except:
            pass

@ws_router.websocket("/ws/live")
async def websocket_endpoint(websocket: WebSocket):
    await manager.connect(websocket)
    try:
        while True:
            # We don't expect client messages, but we keep the connection open
            data = await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(websocket)
