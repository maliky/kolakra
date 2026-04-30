from datetime import datetime, timedelta, timezone
from decimal import Decimal

from kolakra.domain import BookLevel, BookSnapshot, OrderEvent, OrderStatus
from kolakra.storage import (
    connect,
    count_rows,
    initialize,
    insert_book_snapshot,
    insert_order_event,
    prune_old_rows,
)


def test_insert_and_prune_rows(tmp_path):
    db_path = tmp_path / "kolakra.sqlite3"
    connection = connect(db_path)
    initialize(connection)

    old = datetime.now(timezone.utc) - timedelta(minutes=30)
    insert_book_snapshot(
        connection,
        BookSnapshot(
            symbol="XBT/USD",
            received_at=old,
            bids=(BookLevel(Decimal("100"), Decimal("1")),),
            asks=(BookLevel(Decimal("101"), Decimal("1")),),
        ),
    )
    insert_order_event(
        connection,
        OrderEvent(
            strategy_name="old",
            client_order_id="dry-old",
            status=OrderStatus.FILLED,
            received_at=old,
            raw={"dry": True},
        ),
    )

    assert count_rows(connection, "book_snapshots") == 2
    assert count_rows(connection, "order_events") == 1

    prune_old_rows(connection, retention_minutes=10)

    assert count_rows(connection, "book_snapshots") == 0
    assert count_rows(connection, "order_events") == 0
