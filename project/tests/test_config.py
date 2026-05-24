"""
Unit tests for configuration verification and startup checking.
"""
from __future__ import annotations

import os
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = ROOT / "project" / "config" / "config.py"


def test_missing_binance_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify EnvironmentError is raised if BINANCE_API_KEY is missing."""
    monkeypatch.delenv("BINANCE_API_KEY", raising=False)
    monkeypatch.setenv("BINANCE_API_SECRET", "secret")
    monkeypatch.setenv("DATABASE_URL", "sqlite:///:memory:")

    with pytest.raises(EnvironmentError, match="BINANCE_API_KEY"):
        runpy.run_path(str(CONFIG_PATH), run_name="__main__")


def test_missing_binance_api_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify EnvironmentError is raised if BINANCE_API_SECRET is missing."""
    monkeypatch.setenv("BINANCE_API_KEY", "key")
    monkeypatch.delenv("BINANCE_API_SECRET", raising=False)
    monkeypatch.setenv("DATABASE_URL", "sqlite:///:memory:")

    with pytest.raises(EnvironmentError, match="BINANCE_API_SECRET"):
        runpy.run_path(str(CONFIG_PATH), run_name="__main__")


def test_missing_database_url(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify EnvironmentError is raised if DATABASE_URL is missing."""
    monkeypatch.setenv("BINANCE_API_KEY", "key")
    monkeypatch.setenv("BINANCE_API_SECRET", "secret")
    monkeypatch.delenv("DATABASE_URL", raising=False)

    with pytest.raises(EnvironmentError, match="DATABASE_URL"):
        runpy.run_path(str(CONFIG_PATH), run_name="__main__")
