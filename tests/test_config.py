from __future__ import annotations

import os
import runpy
from pathlib import Path

import pytest

import dotenv

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "config.py"


def test_missing_binance_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(dotenv, "load_dotenv", lambda *args, **kwargs: None)
    monkeypatch.delenv("BINANCE_API_KEY", raising=False)
    monkeypatch.setenv("BINANCE_API_SECRET", "secret")
    monkeypatch.setenv("DATABASE_URL", "sqlite:///:memory:")

    with pytest.raises(EnvironmentError, match="BINANCE_API_KEY"):
        runpy.run_path(str(CONFIG_PATH), run_name="__main__")


def test_missing_binance_api_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(dotenv, "load_dotenv", lambda *args, **kwargs: None)
    monkeypatch.setenv("BINANCE_API_KEY", "key")
    monkeypatch.delenv("BINANCE_API_SECRET", raising=False)
    monkeypatch.setenv("DATABASE_URL", "sqlite:///:memory:")

    with pytest.raises(EnvironmentError, match="BINANCE_API_SECRET"):
        runpy.run_path(str(CONFIG_PATH), run_name="__main__")


def test_missing_database_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(dotenv, "load_dotenv", lambda *args, **kwargs: None)
    monkeypatch.setenv("BINANCE_API_KEY", "key")
    monkeypatch.setenv("BINANCE_API_SECRET", "secret")
    monkeypatch.delenv("DATABASE_URL", raising=False)

    with pytest.raises(EnvironmentError, match="DATABASE_URL"):
        runpy.run_path(str(CONFIG_PATH), run_name="__main__")
