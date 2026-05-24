"""
SOLUSDT Market Data Infrastructure - Main Orchestrator.

Phase 1: Market Data Infrastructure
- Bootstrap historical candles from Binance Futures (1m, 5m, 15m, 1h, 4h, 1d)
- Stream live klines from WebSocket
- Compute features (VWAP, ATR, RVOL)
- Persist all data to PostgreSQL

This is the main entry point. Run with:
    python project/app.py

The system will:
1. Load and validate configuration (API keys, DB connection)
2. Initialize database schema
3. Bootstrap historical data in parallel for all timeframes
4. Start live WebSocket streaming
5. Run continuously, reconnecting on failures
"""
from __future__ import annotations

import asyncio
import logging
import signal
import sys

from collector.historical import HistoricalCollector
from collector.websocket import FuturesKlineStreamer
from config import SYMBOL, TIMEFRAMES
from database.repository import init_db
from utils.logging import configure_logging

logger = logging.getLogger(__name__)

# Global tasks for graceful shutdown
_tasks: list[asyncio.Task] = []


def _signal_handler(signum: int, frame: object) -> None:
    """Handle SIGTERM and SIGINT for graceful shutdown."""
    sig_name = signal.Signals(signum).name
    logger.warning("Received signal %s. Initiating graceful shutdown...", sig_name)
    
    # Cancel all running tasks
    for task in _tasks:
        if not task.done():
            task.cancel()
    
    sys.exit(0)


async def main() -> None:
    """
    Main async orchestrator for market data infrastructure.

    Runs:
    1. Historical bootstrap (one-time or on restart)
    2. Live WebSocket stream (continuous)

    Both run concurrently using asyncio.gather().
    """
    logger.info("=" * 80)
    logger.info("SOLUSDT Market Data Infrastructure - Phase 1")
    logger.info("Symbol: %s | Timeframes: %s", SYMBOL, ", ".join(TIMEFRAMES))
    logger.info("=" * 80)

    # Initialize database
    try:
        init_db()
        logger.info("Database initialized successfully")
    except Exception as exc:
        logger.error("Failed to initialize database: %s", exc, exc_info=True)
        raise

    # Initialize collectors
    historical = HistoricalCollector()
    streamer = FuturesKlineStreamer(timeframes=TIMEFRAMES)

    logger.info("Starting market data collectors...")

    # Create tasks
    historical_task = asyncio.create_task(_run_historical(historical))
    streaming_task = asyncio.create_task(_run_streaming(streamer))

    global _tasks
    _tasks = [historical_task, streaming_task]

    # Run both concurrently
    try:
        await asyncio.gather(
            historical_task,
            streaming_task,
            return_exceptions=False,
        )
    except asyncio.CancelledError:
        logger.info("All tasks cancelled")
        raise
    except Exception as exc:
        logger.error("Fatal error in main loop: %s", exc, exc_info=True)
        raise


async def _run_historical(collector: HistoricalCollector) -> None:
    """
    Run historical data bootstrap.

    Fetches all historical candles for configured timeframes.
    This is typically a one-time operation on startup.
    """
    try:
        logger.info("Starting historical data bootstrap...")
        await collector.bootstrap()
        logger.info("Historical bootstrap complete")
    except asyncio.CancelledError:
        logger.info("Historical bootstrap cancelled")
    except Exception as exc:
        logger.error("Historical bootstrap failed: %s", exc, exc_info=True)
        raise


async def _run_streaming(streamer: FuturesKlineStreamer) -> None:
    """
    Run live WebSocket streaming.

    Streams real-time klines from Binance Futures.
    This runs indefinitely with automatic reconnection.
    """
    try:
        logger.info("Starting live WebSocket streaming...")
        await streamer.start()
    except asyncio.CancelledError:
        logger.info("WebSocket streaming cancelled")
    except Exception as exc:
        logger.error("WebSocket streaming failed: %s", exc, exc_info=True)
        raise


def main_sync() -> None:
    """
    Synchronous entry point wrapper for CLI usage.

    Handles signal handling and async event loop management.
    """
    # Configure logging first
    configure_logging()

    logger.info("Python market data infrastructure starting up...")

    # Register signal handlers for graceful shutdown
    signal.signal(signal.SIGTERM, _signal_handler)
    signal.signal(signal.SIGINT, _signal_handler)

    # Run async main
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.warning("Interrupted by user")
        sys.exit(0)
    except Exception as exc:
        logger.critical("Fatal error: %s", exc, exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    main_sync()

