"""Runtime configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class AppConfig:
    """Configuration that is safe to pass through the functional core."""

    api_key: str | None
    api_secret: str | None
    database_path: Path
    update_interval_seconds: float = 6.0
    retention_minutes: int = 10
    max_database_mb: int = 20
    live: bool = False

    @classmethod
    def from_env(cls) -> "AppConfig":
        """Build configuration from environment variables.

        Live trading is intentionally opt-in and remains disabled unless
        KOLAKRA_LIVE is set to a truthy value.
        """

        return cls(
            api_key=os.getenv("KRAKEN_API_KEY"),
            api_secret=os.getenv("KRAKEN_API_SECRET")
            or os.getenv("KRAKEN_PRIVATE_KEY"),
            database_path=Path(os.getenv("KOLAKRA_DB", "var/kolakra.sqlite3")),
            update_interval_seconds=float(os.getenv("KOLAKRA_INTERVAL", "6")),
            retention_minutes=int(os.getenv("KOLAKRA_RETENTION_MINUTES", "10")),
            max_database_mb=int(os.getenv("KOLAKRA_MAX_DB_MB", "20")),
            live=os.getenv("KOLAKRA_LIVE", "").lower()
            in {"1", "true", "yes", "on"},
        )
