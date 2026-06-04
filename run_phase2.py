import asyncio
from intelligence.orchestrator import start_phase2_sync
from utils.logging import configure_logging
from binance import AsyncClient
from project.config.config import BINANCE_API_KEY, BINANCE_API_SECRET

async def _get_client():
    return await AsyncClient.create(BINANCE_API_KEY, BINANCE_API_SECRET)

if __name__ == "__main__":
    print("Starting BEYORA Live Engine (Real Mode)")
    configure_logging()
    
    # Initialize real client
    client = asyncio.run(_get_client())
    
    try:
        start_phase2_sync(binance_client=client)
    finally:
        asyncio.run(client.close_connection())
