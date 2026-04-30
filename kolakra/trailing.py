"""Pure trailing-stop helpers inspired by the legacy PriceObj behavior."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from kolakra.domain import Side


@dataclass(frozen=True)
class TrailingStopState:
    side: Side
    entry_price: Decimal
    stop_price: Decimal
    tail_percent: Decimal


def initial_trailing_stop(
    *,
    side: Side,
    entry_price: Decimal,
    tail_percent: Decimal,
) -> TrailingStopState:
    return TrailingStopState(
        side=side,
        entry_price=entry_price,
        stop_price=_tail_price(side=side, reference=entry_price, percent=tail_percent),
        tail_percent=tail_percent,
    )


def tighten_trailing_stop(
    state: TrailingStopState,
    *,
    reference_price: Decimal,
) -> TrailingStopState:
    candidate = _tail_price(
        side=state.side,
        reference=reference_price,
        percent=state.tail_percent,
    )
    if state.side == Side.BUY and candidate > state.stop_price:
        return TrailingStopState(
            side=state.side,
            entry_price=state.entry_price,
            stop_price=candidate,
            tail_percent=state.tail_percent,
        )
    if state.side == Side.SELL and candidate < state.stop_price:
        return TrailingStopState(
            side=state.side,
            entry_price=state.entry_price,
            stop_price=candidate,
            tail_percent=state.tail_percent,
        )
    return state


def _tail_price(*, side: Side, reference: Decimal, percent: Decimal) -> Decimal:
    offset = reference * percent / Decimal("100")
    if side == Side.BUY:
        return reference - offset
    return reference + offset
