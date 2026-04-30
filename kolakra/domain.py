"""Pure domain objects for strategies, orders, and market state."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import Enum


class StringEnum(str, Enum):
    """Python 3.8-compatible string enum base."""


class Side(StringEnum):
    BUY = "buy"
    SELL = "sell"


class LegacyOrderType(StringEnum):
    MARKET = "M"
    LIMIT = "L"
    STOP = "S"
    MARKET_IF_TOUCHED = "MT"
    STOP_LIMIT = "SL"
    LIMIT_IF_TOUCHED = "LT"


class OrderStatus(StringEnum):
    PLANNED = "planned"
    SUBMITTED = "submitted"
    OPEN = "open"
    FILLED = "filled"
    CANCELED = "canceled"
    REJECTED = "rejected"


@dataclass(frozen=True)
class HookSpec:
    """Legacy hook expression preserved as data until evaluated by runtime."""

    raw: str


@dataclass(frozen=True)
class OrderSpec:
    """Typed representation of one legacy TSV strategy row."""

    name: str
    side: Side
    order_type: str
    tail_type: str
    quantity: Decimal | None
    tail_parameter: Decimal | None
    prices: tuple[str, ...]
    atype: str
    hook: HookSpec | None = None


@dataclass(frozen=True)
class StrategyRow:
    """Runtime-neutral strategy row parsed from text."""

    order: OrderSpec
    start_after_minutes: Decimal
    retries: int
    timeout_minutes: Decimal | None
    pause_minutes: Decimal | None
    raw: dict[str, str]


@dataclass(frozen=True)
class MarketView:
    """Reduced market context used by pure strategy decisions."""

    symbol: str
    received_at: datetime
    bid: Decimal
    ask: Decimal
    last: Decimal | None = None

    @property
    def mid(self) -> Decimal:
        return (self.bid + self.ask) / Decimal("2")


@dataclass(frozen=True)
class BookLevel:
    price: Decimal
    quantity: Decimal


@dataclass(frozen=True)
class BookSnapshot:
    symbol: str
    received_at: datetime
    bids: tuple[BookLevel, ...]
    asks: tuple[BookLevel, ...]


@dataclass(frozen=True)
class OrderEvent:
    strategy_name: str
    client_order_id: str
    status: OrderStatus
    received_at: datetime
    raw: dict[str, object]
