"""Pure condition and hook evaluation for dry-run strategy orchestration."""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation

from kolakra.domain import MarketView, OrderEvent, OrderStatus, StrategyRow


def is_start_due(
    strategy: StrategyRow,
    *,
    started_at: datetime,
    now: datetime,
) -> bool:
    delay = _minutes_to_timedelta(strategy.start_after_minutes)
    return now >= started_at + delay


def is_timed_out(
    strategy: StrategyRow,
    *,
    submitted_at: datetime,
    now: datetime,
) -> bool:
    if strategy.timeout_minutes is None:
        return False
    timeout = _minutes_to_timedelta(strategy.timeout_minutes)
    return now >= submitted_at + timeout


def is_hook_satisfied(
    strategy: StrategyRow,
    events: tuple[OrderEvent, ...],
) -> bool:
    """Evaluate the legacy hook subset used in existing TSV fixtures.

    Hooks such as XBlx1-S_F mean: wait for source strategy XBlx1 to reach the
    terminal status represented by the final token.  The middle order type is
    retained in the raw expression but not needed for dry-run activation.
    """

    if strategy.order.hook is None:
        return True

    source_name, expected_status = parse_hook(strategy.order.hook.raw)
    return any(
        event.strategy_name == source_name and event.status == expected_status
        for event in events
    )


def market_price_for_order(strategy: StrategyRow, market: MarketView) -> Decimal:
    if strategy.order.side == "buy":
        return market.ask
    if strategy.order.side == "sell":
        return market.bid
    return market.mid


def parse_hook(raw: str) -> tuple[str, OrderStatus]:
    parts = raw.rsplit("_", maxsplit=1)
    source_part = parts[0]
    status_token = parts[1] if len(parts) == 2 else ""
    source_name = source_part.split("-", maxsplit=1)[0]
    return source_name, _hook_status(status_token)


def _hook_status(token: str) -> OrderStatus:
    normalized = token.strip().upper()
    if normalized in {"F", "FILLED", "EXECUTED"}:
        return OrderStatus.FILLED
    if normalized in {"T", "TRIGGERED", "TOUCHED"}:
        return OrderStatus.FILLED
    if normalized in {"C", "CANCELED", "CANCELLED"}:
        return OrderStatus.CANCELED
    if normalized in {"R", "REJECTED"}:
        return OrderStatus.REJECTED
    return OrderStatus.FILLED


def _minutes_to_timedelta(value: Decimal) -> timedelta:
    return timedelta(seconds=float(value * Decimal("60")))
