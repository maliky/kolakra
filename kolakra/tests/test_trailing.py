from decimal import Decimal

from kolakra.domain import Side
from kolakra.trailing import initial_trailing_stop, tighten_trailing_stop


def test_buy_trailing_stop_tightens_but_does_not_loosen():
    state = initial_trailing_stop(
        side=Side.BUY,
        entry_price=Decimal("100"),
        tail_percent=Decimal("2"),
    )

    tightened = tighten_trailing_stop(state, reference_price=Decimal("110"))
    loosened = tighten_trailing_stop(tightened, reference_price=Decimal("105"))

    assert tightened.stop_price == Decimal("107.8")
    assert loosened.stop_price == tightened.stop_price


def test_sell_trailing_stop_tightens_downward_but_does_not_loosen():
    state = initial_trailing_stop(
        side=Side.SELL,
        entry_price=Decimal("100"),
        tail_percent=Decimal("2"),
    )

    tightened = tighten_trailing_stop(state, reference_price=Decimal("90"))
    loosened = tighten_trailing_stop(tightened, reference_price=Decimal("95"))

    assert tightened.stop_price == Decimal("91.8")
    assert loosened.stop_price == tightened.stop_price
