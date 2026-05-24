"""
Production logging configuration with rotating file handlers.

Logs to both console (INFO+) and rotating file (DEBUG+).
Ensures complete audit trail while preventing log bloat through rotation.
"""
from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

from project.config.config import LOG_DIR


def configure_logging() -> None:
    """
    Configure root logger with console and file handlers.

    - Console: INFO and above
    - File: DEBUG and above (for detailed troubleshooting)
    - File rotation: 10MB per file, keep 5 backups

    Safe to call multiple times (idempotent).
    """
    # Create ISO8601 timestamp formatter
    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(name)-25s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    # File handler: rotating, captures DEBUG+
    log_file = LOG_DIR / "market_data.log"
    file_handler = RotatingFileHandler(
        str(log_file),
        maxBytes=10 * 1024 * 1024,  # 10 MB
        backupCount=5,  # Keep 5 backups
        encoding="utf-8",
    )
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(formatter)

    # Console handler: streams to stdout, INFO+
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(formatter)

    # Configure root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(logging.DEBUG)  # Capture all levels

    # Clear existing handlers to prevent duplicates
    root_logger.handlers.clear()

    # Add handlers
    root_logger.addHandler(file_handler)
    root_logger.addHandler(console_handler)

    # Log startup
    root_logger.info("Logging configured. File: %s", log_file)
    root_logger.debug("Python logging system initialized for production deployment")
