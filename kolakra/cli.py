"""Command line entrypoint for the kolakra scaffold."""

from __future__ import annotations

import argparse
import asyncio
from pathlib import Path

from kolakra.config import AppConfig
from kolakra.exchange import DryRunExchange
from kolakra.runtime import RuntimePlan, run_strategy_dry_loop
from kolakra.storage import (
    connect,
    initialize,
    insert_book_snapshot,
    insert_order_event,
    prune_old_rows,
)
from kolakra.strategy import parse_tsv_file


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="kolakra",
        description="Kraken-focused revival scaffold for kola trading strategies.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    parse_parser = subparsers.add_parser("parse", help="Parse a legacy TSV file")
    parse_parser.add_argument("strategy_file", type=Path)

    dry_parser = subparsers.add_parser("dry-run", help="Submit rows to dry adapter")
    dry_parser.add_argument("strategy_file", type=Path)
    dry_parser.add_argument("--ticks", type=int, default=3)
    dry_parser.add_argument("--db", type=Path, default=None)
    dry_parser.add_argument("--symbol", default="XBT/USD")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "parse":
        rows = parse_tsv_file(args.strategy_file)
        print(f"parsed_rows={len(rows)}")
        for row in rows:
            print(row.order.name)
        return 0

    if args.command == "dry-run":
        rows = parse_tsv_file(args.strategy_file)
        config = AppConfig.from_env()
        if args.db is not None:
            config = AppConfig(
                api_key=config.api_key,
                api_secret=config.api_secret,
                database_path=args.db,
                update_interval_seconds=config.update_interval_seconds,
                retention_minutes=config.retention_minutes,
                max_database_mb=config.max_database_mb,
                live=config.live,
            )
        exchange = DryRunExchange()
        plan = RuntimePlan(strategies=rows, config=config)
        result = asyncio.run(
            run_strategy_dry_loop(
                plan,
                exchange,
                max_ticks=args.ticks,
            )
        )
        if args.db is not None:
            connection = connect(config.database_path)
            initialize(connection)
            snapshot = asyncio.run(_first_snapshot(exchange, args.symbol))
            if snapshot is not None:
                insert_book_snapshot(connection, snapshot)
            for event in result.events:
                insert_order_event(connection, event)
            prune_old_rows(connection, retention_minutes=config.retention_minutes)
            connection.close()
        print(f"submitted_rows={len(result.submitted_client_order_ids)}")
        print(f"pending_rows={len(result.pending_strategy_names)}")
        for client_order_id in result.submitted_client_order_ids:
            print(client_order_id)
        return 0

    parser.error(f"unknown command: {args.command}")
    return 2


async def _first_snapshot(exchange: DryRunExchange, symbol: str):
    async for snapshot in exchange.book_snapshots(symbol):
        return snapshot
    return None


if __name__ == "__main__":
    raise SystemExit(main())
