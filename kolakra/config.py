"""Runtime configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

# > We need to add a test config with kraken test plateform. maybe coudl be set in the test folder direcelty.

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
    kraken_rest_url: str = "https://api.kraken.com"
    kraken_ws_public_url: str = "wss://ws.kraken.com/v2"
    kraken_ws_private_url: str = "wss://ws-auth.kraken.com/v2"
    private_call_interval_seconds: float = 1.0

    @classmethod
    def from_env(cls) -> "AppConfig":
        """Build configuration from environment variables.

        Live trading is intentionally opt-in and remains disabled unless
        KOLAKRA_LIVE is set to a truthy value.
        """

        return cls(
            api_key=os.getenv("KRAKEN_SPOT_API_KEY") or os.getenv("KRAKEN_API_KEY"),
            api_secret=os.getenv("KRAKEN_SPOT_API_SECRET")
            or os.getenv("KRAKEN_API_SECRET"),
            database_path=Path(os.getenv("KOLAKRA_DB", "var/kolakra.sqlite3")),
            update_interval_seconds=float(os.getenv("KOLAKRA_INTERVAL", "6")),
            retention_minutes=int(os.getenv("KOLAKRA_RETENTION_MINUTES", "10")),
            max_database_mb=int(os.getenv("KOLAKRA_MAX_DB_MB", "20")),
            live=os.getenv("KOLAKRA_LIVE", "").lower()
            in {"1", "true", "yes", "on"},
            kraken_rest_url=os.getenv(
                "KOLAKRA_SPOT_REST_URL",
                "https://api.kraken.com",
            ),
            kraken_ws_public_url=os.getenv(
                "KOLAKRA_SPOT_WS_PUBLIC_URL",
                "wss://ws.kraken.com/v2",
            ),
            kraken_ws_private_url=os.getenv(
                "KOLAKRA_SPOT_WS_PRIVATE_URL",
                "wss://ws-auth.kraken.com/v2",
            ),
            private_call_interval_seconds=float(
                os.getenv("KOLAKRA_PRIVATE_CALL_INTERVAL", "1.0")
            ),
        )

    def with_database_path(self, database_path: Path) -> "AppConfig":
        return AppConfig(
            api_key=self.api_key,
            api_secret=self.api_secret,
            database_path=database_path,
            update_interval_seconds=self.update_interval_seconds,
            retention_minutes=self.retention_minutes,
            max_database_mb=self.max_database_mb,
            live=self.live,
            kraken_rest_url=self.kraken_rest_url,
            kraken_ws_public_url=self.kraken_ws_public_url,
            kraken_ws_private_url=self.kraken_ws_private_url,
            private_call_interval_seconds=self.private_call_interval_seconds,
        )

    def with_live(self, live: bool) -> "AppConfig":
        return AppConfig(
            api_key=self.api_key,
            api_secret=self.api_secret,
            database_path=self.database_path,
            update_interval_seconds=self.update_interval_seconds,
            retention_minutes=self.retention_minutes,
            max_database_mb=self.max_database_mb,
            live=live,
            kraken_rest_url=self.kraken_rest_url,
            kraken_ws_public_url=self.kraken_ws_public_url,
            kraken_ws_private_url=self.kraken_ws_private_url,
            private_call_interval_seconds=self.private_call_interval_seconds,
        )
