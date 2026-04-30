"""Small SQLite store for recent market and order memory."""

from __future__ import annotations

import sqlite3
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from kolakra.domain import BookSnapshot, OrderEvent

# > Here I want to use sqlalchemy. So install requirered modules and update this.

SCHEMA = """
CREATE TABLE IF NOT EXISTS book_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    symbol TEXT NOT NULL,
    received_at TEXT NOT NULL,
    side TEXT NOT NULL,
    level_index INTEGER NOT NULL,
    price TEXT NOT NULL,
    quantity TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS order_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    strategy_name TEXT NOT NULL,
    client_order_id TEXT NOT NULL,
    status TEXT NOT NULL,
    received_at TEXT NOT NULL,
    raw_json TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_book_snapshots_received_at
ON book_snapshots(received_at);

CREATE INDEX IF NOT EXISTS idx_order_events_received_at
ON order_events(received_at);
"""


def connect(path: str | Path) -> sqlite3.Connection:
    db_path = Path(path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(db_path)
    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute("PRAGMA synchronous=NORMAL")
    return connection


def initialize(connection: sqlite3.Connection) -> None:
    connection.executescript(SCHEMA)
    connection.commit()


def insert_book_snapshot(
    connection: sqlite3.Connection,
    snapshot: BookSnapshot,
    *,
    max_levels: int = 5,
) -> None:
    rows = []
    for side, levels in (("bid", snapshot.bids), ("ask", snapshot.asks)):
        for index, level in enumerate(levels[:max_levels]):
            rows.append(
                (
                    snapshot.symbol,
                    snapshot.received_at.isoformat(),
                    side,
                    index,
                    str(level.price),
                    str(level.quantity),
                )
            )
    connection.executemany(
        """
        INSERT INTO book_snapshots
        (symbol, received_at, side, level_index, price, quantity)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        rows,
    )
    connection.commit()


def insert_order_event(
    connection: sqlite3.Connection,
    event: OrderEvent,
) -> None:
    connection.execute(
        """
        INSERT INTO order_events
        (strategy_name, client_order_id, status, received_at, raw_json)
        VALUES (?, ?, ?, ?, ?)
        """,
        (
            event.strategy_name,
            event.client_order_id,
            event.status.value,
            event.received_at.isoformat(),
            json.dumps(event.raw, sort_keys=True),
        ),
    )
    connection.commit()


def prune_old_rows(
    connection: sqlite3.Connection,
    *,
    retention_minutes: int,
    now: datetime | None = None,
) -> None:
    current = now or datetime.now(timezone.utc)
    cutoff = current - timedelta(minutes=retention_minutes)
    cutoff_text = cutoff.isoformat()  #> you need to explain this specific functions as for a beginer engineer.
    # > can even explain the sql syntax such as < ?  if you explain too much I ll tell you adnwyou will adjust.
    
    connection.execute(
        "DELETE FROM book_snapshots WHERE received_at < ?",
        (cutoff_text,),
    )
    connection.execute(
        "DELETE FROM order_events WHERE received_at < ?",
        (cutoff_text,),
    )
    connection.commit()


def count_rows(connection: sqlite3.Connection, table: str) -> int:
    if table not in {"book_snapshots", "order_events"}:
        raise ValueError(f"unsupported table: {table}")
    cursor = connection.execute(f"SELECT COUNT(*) FROM {table}")
    return int(cursor.fetchone()[0])
