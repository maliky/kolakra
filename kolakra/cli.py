"""Command line entrypoint for the kolakra scaffold."""

from __future__ import annotations

import argparse
import asyncio
from pathlib import Path

from kolakra.config import AppConfig
from kolakra.exchange import DryRunExchange
from kolakra.kraken import KrakenError, KrakenExchange, kraken_book_snapshots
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

    submit_parser = subparsers.add_parser(
        "kraken-submit",
        help="Submit one parsed row to Kraken REST; validation mode by default",
    )
    submit_parser.add_argument("strategy_file", type=Path)
    submit_parser.add_argument("--pair", required=True)
    submit_parser.add_argument("--row", default=None)
    submit_parser.add_argument("--live", action="store_true")

    book_parser = subparsers.add_parser(
        "book-once",
        help="Read one public Kraken WebSocket v2 book snapshot/update",
    )
    book_parser.add_argument("--symbol", default="BTC/USD")
    book_parser.add_argument("--depth", type=int, default=10)
    book_parser.add_argument("--timeout", type=float, default=15.0)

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

    if args.command == "kraken-submit":
        try:
            rows = parse_tsv_file(args.strategy_file)
            row = _select_row(rows, args.row)
            env_config = AppConfig.from_env()
            # Par defaut on force validate=true; --live est volontaire et explicite.
            config = AppConfig(
                api_key=env_config.api_key,
                api_secret=env_config.api_secret,
                database_path=env_config.database_path,
                update_interval_seconds=env_config.update_interval_seconds,
                retention_minutes=env_config.retention_minutes,
                max_database_mb=env_config.max_database_mb,
                live=args.live and env_config.live,
                kraken_rest_url=env_config.kraken_rest_url,
                kraken_ws_public_url=env_config.kraken_ws_public_url,
                kraken_ws_private_url=env_config.kraken_ws_private_url,
                private_call_interval_seconds=(
                    env_config.private_call_interval_seconds
                ),
            )
            exchange = KrakenExchange(config, pair=args.pair)
            result = asyncio.run(exchange.submit_order(row.order))
            mode = "live" if config.live else "validate"
            print(f"mode={mode}")
            print(f"client_order_id={result.client_order_id}")
            print(f"exchange_order_id={result.exchange_order_id or ''}")
            return 0
        except (KrakenError, OSError, TimeoutError) as exc:
            print(f"kraken_error={exc}")
            return 1

    if args.command == "book-once":
        try:
            config = AppConfig.from_env()
            snapshot = asyncio.run(
                _book_once(
                    config,
                    symbol=args.symbol,
                    depth=args.depth,
                    timeout=args.timeout,
                )
            )
            print(f"symbol={snapshot.symbol}")
            print(f"received_at={snapshot.received_at.isoformat()}")
            print(f"best_bid={snapshot.bids[0].price}")
            print(f"best_ask={snapshot.asks[0].price}")
            return 0
        except (KrakenError, OSError, TimeoutError, asyncio.TimeoutError) as exc:
            print(f"kraken_error={exc}")
            return 1

    parser.error(f"unknown command: {args.command}")
    return 2


async def _first_snapshot(exchange: DryRunExchange, symbol: str):
    async for snapshot in exchange.book_snapshots(symbol):
        return snapshot
    return None


async def _book_once(
    config: AppConfig,
    *,
    symbol: str,
    depth: int,
    timeout: float,
):
    async def read_one():
        async for snapshot in kraken_book_snapshots(
            config,
            symbol=symbol,
            depth=depth,
        ):
            return snapshot
        raise RuntimeError("Kraken book stream ended before a snapshot")

    return await asyncio.wait_for(read_one(), timeout=timeout)


def _select_row(rows, name: str | None):
    if not rows:
        raise SystemExit("strategy file contains no active rows")
    if name is None:
        return rows[0]
    for row in rows:
        if row.order.name == name:
            return row
    raise SystemExit(f"unknown strategy row: {name}")


if __name__ == "__main__":
    raise SystemExit(main())
