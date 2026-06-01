"""
config.py - Central configuration loader.

Reads all settings from the .env file (or real environment variables).
Every other module imports from here — no module calls load_dotenv() itself.
"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

# Locate .env relative to this file's parent (project root)
_ENV_PATH = Path(__file__).parent.parent / ".env"
load_dotenv(dotenv_path=_ENV_PATH, override=False)   # env vars already set take priority


class ConfigError(RuntimeError):
    """Raised when a required configuration value is missing."""


def _require(key: str) -> str:
    """Return the value of an env var or raise ConfigError."""
    value = os.getenv(key, "").strip()
    if not value or value.startswith("your_"):
        raise ConfigError(
            f"Missing or placeholder value for '{key}'.\n"
            f"  → Edit .env and set a real value, then re-run."
        )
    return value


def _optional(key: str, default: str = "") -> str:
    return os.getenv(key, default).strip() or default


# ── Exported settings ──────────────────────────────────────────────────────────

class Settings:
    """Immutable bag of validated configuration values."""

    def __init__(self) -> None:
        self.api_key: str    = _require("BINANCE_API_KEY")
        self.api_secret: str = _require("BINANCE_API_SECRET")
        self.base_url: str   = _optional(
            "BINANCE_BASE_URL", "https://testnet.binancefuture.com"
        )
        self.log_level: str  = _optional("LOG_LEVEL", "INFO").upper()

    def __repr__(self) -> str:
        # Never print the secret
        return (
            f"Settings(api_key=***{self.api_key[-4:]}, "
            f"base_url={self.base_url}, log_level={self.log_level})"
        )


def load_settings() -> Settings:
    """Load and validate settings from .env / environment. Raises ConfigError on failure."""
    return Settings()
