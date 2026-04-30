"""Kraken REST and WebSocket adapters.

Les commentaires en francais sont volontaires: ils marquent le code de pass 3
qui doit etre relu avant toute utilisation avec de vrais ordres.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import json
import time
import urllib.parse
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

import requests

try:
    import websockets
except ImportError:  # pragma: no cover - depends on host environment
    websockets = None

from kolakra.config import AppConfig
from kolakra.domain import (
    BookLevel,
    BookSnapshot,
    OrderEvent,
    OrderSpec,
    OrderStatus,
    Side,
)
from kolakra.exchange import Exchange, SubmittedOrder


class KrakenError(RuntimeError):
    """Raised when Kraken returns an API or protocol error."""


@dataclass(frozen=True)
class KrakenOrderPayload:
    payload: dict[str, str]
    client_order_id: str


class KrakenRestClient:
    """Small Kraken Spot REST client using environment-provided credentials."""

    def __init__(
        self,
        config: AppConfig,
        *,
        session: requests.Session | None = None,
    ) -> None:
        self.config = config
        self.session = session or requests.Session()
        self._last_private_call = 0.0

    def private_request(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        if not self.config.api_key or not self.config.api_secret:
            raise KrakenError("missing KRAKEN_SPOT_API_KEY or KRAKEN_SPOT_API_SECRET")

        self._throttle_private_call()
        nonce = str(int(time.time() * 1000))
        data = {"nonce": nonce, **payload}
        headers = {
            "API-Key": self.config.api_key,
            "API-Sign": kraken_signature(path, data, self.config.api_secret),
        }
        url = f"{self.config.kraken_rest_url}{path}"
        response = self.session.post(url, data=data, headers=headers, timeout=15)
        response.raise_for_status()
        body = response.json()
        errors = body.get("error") or []
        if errors:
            raise KrakenError("; ".join(errors))
        return body.get("result") or {}

    def _throttle_private_call(self) -> None:
        # Garde-fou simple: ce bot vise ~10 decisions/minute, pas un flux HFT.
        now = time.monotonic()
        wait_for = self.config.private_call_interval_seconds - (
            now - self._last_private_call
        )
        if wait_for > 0:
            time.sleep(wait_for)
        self._last_private_call = time.monotonic()

    def add_order(self, payload: dict[str, str], *, validate: bool) -> dict[str, Any]:
        data = dict(payload)
        if validate:
            # En mode validation, Kraken verifie l'ordre sans l'envoyer au carnet.
            data["validate"] = "true"
        return self.private_request("/0/private/AddOrder", data)

    def cancel_order(self, txid_or_cl_ord_id: str) -> dict[str, Any]:
        payload_key = "cl_ord_id" if txid_or_cl_ord_id.startswith("kkr") else "txid"
        return self.private_request(
            "/0/private/CancelOrder",
            {payload_key: txid_or_cl_ord_id},
        )

    def query_orders(self, txid: str) -> dict[str, Any]:
        return self.private_request("/0/private/QueryOrders", {"txid": txid})

    def websocket_token(self) -> str:
        result = self.private_request("/0/private/GetWebSocketsToken", {})
        token = result.get("token")
        if not token:
            raise KrakenError("Kraken did not return a WebSocket token")
        return str(token)


def kraken_signature(path: str, data: dict[str, Any], secret: str) -> str:
    """Create the Kraken API-Sign header for a private REST request."""

    encoded_payload = urllib.parse.urlencode(data)
    encoded = (str(data["nonce"]) + encoded_payload).encode()
    message = path.encode() + hashlib.sha256(encoded).digest()
    mac = hmac.new(base64.b64decode(secret), message, hashlib.sha512)
    return base64.b64encode(mac.digest()).decode()


class KrakenOrderTranslator:
    """Translate legacy strategy intent into Kraken Spot AddOrder payloads."""

    ORDER_TYPES = {
        "M": "market",
        "L": "limit",
        "S": "stop-loss",
        "MT": "take-profit",
        "SL": "stop-loss-limit",
        "LT": "take-profit-limit",
    }

    def to_add_order(
        self,
        order: OrderSpec,
        *,
        pair: str,
        client_order_id: str,
    ) -> KrakenOrderPayload:
        base_type = _legacy_base_type(order.order_type)
        ordertype = self.ORDER_TYPES.get(base_type)
        if ordertype is None:
            raise KrakenError(f"unsupported legacy order type: {order.order_type}")

        payload: dict[str, str] = {
            "pair": pair,
            "type": order.side.value,
            "ordertype": ordertype,
            "volume": _decimal_text(order.quantity),
            "cl_ord_id": client_order_id,
        }
        prices = _decimal_prices(order.prices)
        if ordertype != "market" and prices:
            payload["price"] = _decimal_text(prices[0])
        if ordertype.endswith("-limit") and len(prices) > 1:
            payload["price2"] = _decimal_text(prices[1])

        oflags = _order_flags(order.order_type)
        if oflags:
            payload["oflags"] = ",".join(oflags)
        return KrakenOrderPayload(payload=payload, client_order_id=client_order_id)


class KrakenExchange:
    """Exchange adapter that uses Kraken REST for order commands."""

    def __init__(
        self,
        config: AppConfig,
        *,
        pair: str,
        rest: KrakenRestClient | None = None,
        translator: KrakenOrderTranslator | None = None,
    ) -> None:
        self.config = config
        self.pair = pair
        self.rest = rest or KrakenRestClient(config)
        self.translator = translator or KrakenOrderTranslator()

    async def submit_order(self, order: OrderSpec) -> SubmittedOrder:
        client_order_id = _client_order_id(order.name)
        translated = self.translator.to_add_order(
            order,
            pair=self.pair,
            client_order_id=client_order_id,
        )
        result = await asyncio.to_thread(
            self.rest.add_order,
            translated.payload,
            validate=not self.config.live,
        )
        txids = result.get("txid") or []
        exchange_order_id = str(txids[0]) if txids else None
        return SubmittedOrder(
            client_order_id=translated.client_order_id,
            exchange_order_id=exchange_order_id,
        )

    async def cancel_order(self, client_order_id: str) -> None:
        await asyncio.to_thread(self.rest.cancel_order, client_order_id)

    async def book_snapshots(self, symbol: str):
        async for snapshot in kraken_book_snapshots(
            self.config,
            symbol=symbol,
            depth=10,
        ):
            yield snapshot

    async def order_events(self):
        token = await asyncio.to_thread(self.rest.websocket_token)
        async for event in kraken_execution_events(self.config, token=token):
            yield event


async def kraken_book_snapshots(
    config: AppConfig,
    *,
    symbol: str,
    depth: int = 10,
):
    """Yield public L2 book snapshots/updates from Kraken WebSocket v2."""

    if websockets is None:
        raise KrakenError("install websockets to use Kraken WebSocket adapters")

    subscribe = {
        "method": "subscribe",
        "params": {
            "channel": "book",
            "symbol": [symbol],
            "depth": depth,
            "snapshot": True,
        },
    }
    async with websockets.connect(config.kraken_ws_public_url) as websocket:
        await websocket.send(json.dumps(subscribe))
        async for raw_message in websocket:
            message = json.loads(raw_message)
            snapshot = parse_book_message(message)
            if snapshot is not None:
                yield snapshot


async def kraken_execution_events(config: AppConfig, *, token: str):
    """Yield private execution events from Kraken WebSocket v2."""

    if websockets is None:
        raise KrakenError("install websockets to use Kraken WebSocket adapters")

    subscribe = {
        "method": "subscribe",
        "params": {
            "channel": "executions",
            "snap_orders": True,
            "snap_trades": False,
            "order_status": True,
            "token": token,
        },
    }
    async with websockets.connect(config.kraken_ws_private_url) as websocket:
        await websocket.send(json.dumps(subscribe))
        async for raw_message in websocket:
            message = json.loads(raw_message)
            for event in parse_execution_message(message):
                yield event


def parse_book_message(message: dict[str, Any]) -> BookSnapshot | None:
    if message.get("channel") != "book":
        return None
    data = message.get("data") or []
    if not data:
        return None
    item = data[0]
    symbol = str(item.get("symbol") or "")
    timestamp = _parse_time(item.get("timestamp"))
    bids = _levels(item.get("bids") or [])
    asks = _levels(item.get("asks") or [])
    if not symbol or not bids or not asks:
        return None
    return BookSnapshot(
        symbol=symbol,
        received_at=timestamp,
        bids=bids,
        asks=asks,
    )


def parse_execution_message(message: dict[str, Any]) -> tuple[OrderEvent, ...]:
    if message.get("channel") != "executions":
        return ()
    events = []
    for item in message.get("data") or []:
        client_id = str(item.get("cl_ord_id") or item.get("order_id") or "")
        status = _execution_status(str(item.get("order_status") or item.get("exec_type") or ""))
        events.append(
            OrderEvent(
                strategy_name=_strategy_name_from_client_id(client_id),
                client_order_id=client_id,
                status=status,
                received_at=_parse_time(item.get("time") or item.get("timestamp")),
                raw=item,
            )
        )
    return tuple(events)


def _legacy_base_type(value: str) -> str:
    cleaned = value.strip()
    for suffix in ("!", "-"):
        cleaned = cleaned.replace(suffix, "")
    if len(cleaned) > 1 and cleaned[-1].lower() in {"f", "l", "m", "i"}:
        cleaned = cleaned[:-1]
    return cleaned


def _order_flags(value: str) -> tuple[str, ...]:
    flags = []
    if "!" in value:
        flags.append("post")
    if "-" in value:
        flags.append("reduce_only")
    return tuple(flags)


def _decimal_prices(values: tuple[str, ...]) -> tuple[Decimal, ...]:
    prices = []
    for value in values:
        try:
            prices.append(Decimal(value))
        except Exception:
            # Les prix relatifs comme '-' ou '+' restent du travail de strategie.
            continue
    return tuple(prices)


def _decimal_text(value: Decimal | None) -> str:
    if value is None:
        raise KrakenError("order quantity/price is required for Kraken payload")
    return format(value, "f")


def _levels(rows: list[Any]) -> tuple[BookLevel, ...]:
    levels = []
    for row in rows:
        price = row.get("price") if isinstance(row, dict) else row[0]
        quantity = row.get("qty") if isinstance(row, dict) else row[1]
        levels.append(BookLevel(price=Decimal(str(price)), quantity=Decimal(str(quantity))))
    return tuple(levels)


def _execution_status(value: str) -> OrderStatus:
    normalized = value.lower()
    if normalized in {"filled", "trade"}:
        return OrderStatus.FILLED
    if normalized in {"canceled", "cancelled"}:
        return OrderStatus.CANCELED
    if normalized in {"rejected"}:
        return OrderStatus.REJECTED
    if normalized in {"new", "open", "pending_new"}:
        return OrderStatus.OPEN
    return OrderStatus.SUBMITTED


def _parse_time(value: Any) -> datetime:
    if not value:
        return datetime.now(timezone.utc)
    text = str(value).replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return datetime.now(timezone.utc)


def _client_order_id(strategy_name: str) -> str:
    safe = "".join(char for char in strategy_name.lower() if char.isalnum())
    # Kraken impose des limites pratiques sur cl_ord_id; on garde un id court.
    return f"kkr{safe[:8]}{int(time.time() * 1000) % 1000000:06d}"


def _strategy_name_from_client_id(client_id: str) -> str:
    return client_id.removeprefix("kkr")
