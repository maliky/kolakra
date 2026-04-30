from decimal import Decimal

import pytest

from kolakra.config import AppConfig
from kolakra.domain import OrderSpec, Side
from kolakra.kraken import (
    KrakenError,
    KrakenOrderTranslator,
    KrakenRestClient,
    kraken_signature,
    parse_book_message,
    parse_execution_message,
)


def test_kraken_signature_matches_official_example():
    payload = {
        "nonce": "1616492376594",
        "ordertype": "limit",
        "pair": "XBTUSD",
        "price": 37500,
        "type": "buy",
        "volume": 1.25,
    }

    signature = kraken_signature(
        "/0/private/AddOrder",
        payload,
        "kQH5HW/8p1uGOVjbgWA7FunAmGO8lsSUXNsu3eow76sz84Q18fWxnyRzBHCd3pd5nE9qa99HAZtuZuj6F1huXg==",
    )

    assert signature == (
        "4/dpxb3iT4tp/ZCVEwSnEsLxx0bqyhLpdfOpc6fn7OR8+"
        "UClSV5n9E6aSS8MPtnRfp32bAb0nmbRn6H8ndwLUQ=="
    )


def test_translate_limit_order_to_add_order_payload():
    order = OrderSpec(
        name="Buy1",
        side=Side.BUY,
        order_type="L!",
        tail_type="S-",
        quantity=Decimal("0.01"),
        tail_parameter=Decimal("1.5"),
        prices=("100.5",),
        atype="qAtDpA",
    )

    translated = KrakenOrderTranslator().to_add_order(
        order,
        pair="XBTUSD",
        client_order_id="kkrbuy1",
    )

    assert translated.payload["ordertype"] == "limit"
    assert translated.payload["oflags"] == "post"
    assert translated.payload["price"] == "100.5"


def test_parse_book_message():
    snapshot = parse_book_message(
        {
            "channel": "book",
            "type": "snapshot",
            "data": [
                {
                    "symbol": "BTC/USD",
                    "timestamp": "2026-04-30T10:00:00.000000Z",
                    "bids": [{"price": 100, "qty": 1}],
                    "asks": [{"price": 101, "qty": 2}],
                }
            ],
        }
    )

    assert snapshot is not None
    assert snapshot.symbol == "BTC/USD"
    assert snapshot.bids[0].price == Decimal("100")


def test_parse_execution_message():
    events = parse_execution_message(
        {
            "channel": "executions",
            "type": "update",
            "data": [
                {
                    "cl_ord_id": "kkrbuy123",
                    "order_status": "filled",
                    "timestamp": "2026-04-30T10:00:00.000000Z",
                }
            ],
        }
    )

    assert len(events) == 1
    assert events[0].client_order_id == "kkrbuy123"
    assert events[0].status.value == "filled"


def test_private_request_requires_env_keys():
    config = AppConfig(api_key=None, api_secret=None, database_path=":memory:")
    client = KrakenRestClient(config)

    with pytest.raises(KrakenError):
        client.private_request("/0/private/Balance", {})
