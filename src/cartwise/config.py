"""Application configuration loaded from environment and local .env file."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")


@dataclass(frozen=True)
class Settings:
    host: str = os.getenv("CARTWISE_HOST", "0.0.0.0")
    port: int = int(os.getenv("CARTWISE_PORT", "8000"))
    db_path: Path = PROJECT_ROOT / os.getenv("CARTWISE_DB_PATH", "data/cartwise.db")
    default_zip: str = os.getenv("CARTWISE_DEFAULT_ZIP", "98101")
    kroger_client_id: str = os.getenv("KROGER_CLIENT_ID", "")
    kroger_client_secret: str = os.getenv("KROGER_CLIENT_SECRET", "")
    kroger_chain: str = os.getenv("KROGER_CHAIN", "QFC")
    serpapi_api_key: str = os.getenv("SERPAPI_API_KEY", "")


def get_settings() -> Settings:
    return Settings()
