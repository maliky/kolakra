"""Async runtime composition for the revived bot."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from kolakra.config import AppConfig
from kolakra.conditions import is_hook_satisfied, is_start_due
from kolakra.domain import OrderEvent, StrategyRow
from kolakra.exchange import Exchange


@dataclass(frozen=True)
class RuntimePlan:
    strategies: tuple[StrategyRow, ...]
    config: AppConfig


async def run_dry_once(plan: RuntimePlan, exchange: Exchange) -> list[str]:
    """Submit each parsed strategy once against an exchange adapter."""

    submitted: list[str] = []
    for row in plan.strategies:
        result = await exchange.submit_order(row.order)
        submitted.append(result.client_order_id)
        await asyncio.sleep(0)
    return submitted


@dataclass(frozen=True)
class DryRunResult:
    submitted_client_order_ids: tuple[str, ...]
    events: tuple[OrderEvent, ...]
    pending_strategy_names: tuple[str, ...]


async def run_strategy_dry_loop(
    plan: RuntimePlan,
    exchange: Exchange,
    *,
    started_at: datetime | None = None,
    now: datetime | None = None,
    max_ticks: int = 1,
) -> DryRunResult:
    """Run a deterministic dry strategy loop.

    This supports delayed starts and hook activation without sleeping for real
    clock time.  The live runtime can later reuse the same pure conditions but
    supply real ticks from asyncio.
    """

    # Ce bloc initialise un "temps logique" decouple de l'horloge reelle:
    # - `start` fige l'origine de simulation.
    # - `current` avance a chaque tick sans `sleep` reel.
    # Avantage: tests deterministes, reproductibles, et rapides.
    start = started_at or datetime.now(timezone.utc)
    current = now or start
    pending = list(plan.strategies)
    submitted: list[str] = []
    events: list[OrderEvent] = []
    seen_event_keys: set[tuple[str, str]] = set()

    for _ in range(max_ticks):
        ready: list[StrategyRow] = []
        still_pending: list[StrategyRow] = []
        event_tuple = tuple(events)

        for strategy in pending:
            if not is_start_due(strategy, started_at=start, now=current):
                still_pending.append(strategy)
                continue
            if not is_hook_satisfied(strategy, event_tuple):
                still_pending.append(strategy)
                continue
            ready.append(strategy)

        for strategy in ready:
            result = await exchange.submit_order(strategy.order)
            submitted.append(result.client_order_id)
            async for event in exchange.order_events():
                event_key = (event.client_order_id, event.status.value)
                if (
                    event.client_order_id == result.client_order_id
                    and event_key not in seen_event_keys
                ):
                    events.append(event)
                    seen_event_keys.add(event_key)

        pending = still_pending
        current = current + timedelta(seconds=plan.config.update_interval_seconds)
        await asyncio.sleep(0)

    return DryRunResult(
        submitted_client_order_ids=tuple(submitted),
        events=tuple(events),
        pending_strategy_names=tuple(strategy.order.name for strategy in pending),
    )
