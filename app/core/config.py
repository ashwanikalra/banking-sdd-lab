"""Application settings, read from environment variables (standard C5)."""

import os
from dataclasses import dataclass

DEFAULT_DATABASE_URL = "sqlite:///./banking.db"
DEFAULT_LOG_LEVEL = "INFO"


@dataclass(frozen=True)
class Settings:
    database_url: str
    simulated_customer_id: str | None
    log_level: str


def get_settings() -> Settings:
    """Build settings from the current process environment."""
    return Settings(
        database_url=os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL),
        simulated_customer_id=os.environ.get("SIMULATED_CUSTOMER_ID") or None,
        log_level=os.environ.get("LOG_LEVEL", DEFAULT_LOG_LEVEL).upper(),
    )
