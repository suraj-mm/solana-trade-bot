"""
Pytest configuration and setup module.

Pre-populates environment variables for testing so module-level configuration
validation does not fail during test collection.
"""
from __future__ import annotations

import os

# Set dummy environment variables before any tests import project configuration
os.environ.setdefault("BINANCE_API_KEY", "mock_api_key_for_testing_purposes")
os.environ.setdefault("BINANCE_API_SECRET", "mock_api_secret_for_testing_purposes")
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
