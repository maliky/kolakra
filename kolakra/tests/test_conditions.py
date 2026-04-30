from datetime import datetime, timezone

from kolakra.conditions import is_hook_satisfied, parse_hook
from kolakra.domain import OrderEvent, OrderStatus
from kolakra.strategy import parse_tsv_file


def test_parse_legacy_hook_status():
    source_name, status = parse_hook("XBlx1-S_F")

    assert source_name == "XBlx1"
    assert status == OrderStatus.FILLED


def test_hook_satisfied_from_order_event():
    rows = parse_tsv_file("Orders/xbt_bk.tsv")
    hooked = next(row for row in rows if row.order.name == "XBlH1")

    assert is_hook_satisfied(
        hooked,
        (
            OrderEvent(
                strategy_name="XBlx1",
                client_order_id="dry-XBlx1",
                status=OrderStatus.FILLED,
                received_at=datetime.now(timezone.utc),
                raw={},
            ),
        ),
    )
