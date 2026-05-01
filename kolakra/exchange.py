"""Exchange boundary for dry-run and live Kraken adapters."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from typing import Protocol

from kolakra.domain import (
    BookLevel,
    BookSnapshot,
    OrderEvent,
    OrderSpec,
    OrderStatus,
)


@dataclass(frozen=True)
class SubmittedOrder:
    client_order_id: str
    exchange_order_id: str | None


class Exchange(Protocol):
    """Minimal behavior the runtime needs from an exchange adapter."""

    async def submit_order(self, order: OrderSpec) -> SubmittedOrder:
        raise NotImplementedError

    async def cancel_order(self, client_order_id: str) -> None:
        raise NotImplementedError

    async def book_snapshots(self, symbol: str):
        """Yield book snapshots or reduced book updates."""
        raise NotImplementedError

    async def order_events(self):
        """Yield private order/execution events."""
        raise NotImplementedError


@dataclass(frozen=True)
class DerivativesRiskSnapshot:
    """Vue agregee des indicateurs de risque pour un compte derive."""

    available_margin: Decimal
    position_size: Decimal
    effective_leverage: Decimal
    maintenance_margin_buffer: Decimal
    funding_rate: Decimal
    liquidation_distance: Decimal


class DerivativesExchange(Exchange, Protocol):
    """Extension optionnelle pour les plateformes de derives."""

    async def risk_snapshot(self, symbol: str) -> DerivativesRiskSnapshot:
        raise NotImplementedError

    async def place_reduce_only_exit(
        self,
        *,
        symbol: str,
        side: str,
        size: Decimal,
        price: Decimal | None = None,
    ) -> SubmittedOrder:
        raise NotImplementedError


class DryRunExchange:
    """Adaptateur d'echange en memoire pour developper parser et runtime.

    Ici, "adaptateur" signifie une couche qui expose une interface stable
    (`Exchange`) alors que l'implementation reelle peut etre Kraken spot,
    futures, ou un simulateur local. On peut ainsi tester la logique metier
    sans dependre d'un exchange externe.
    """
    
    def __init__(self) -> None:
        self.submitted: list[SubmittedOrder] = []
        self.events: list[OrderEvent] = []

    async def submit_order(self, order: OrderSpec) -> SubmittedOrder:
        submitted = SubmittedOrder(
            client_order_id=f"dry-{order.name}",
            exchange_order_id=None,
        )
        self.submitted.append(submitted)
        self.events.append(
            OrderEvent(
                strategy_name=order.name,
                client_order_id=submitted.client_order_id,
                status=OrderStatus.FILLED,
                received_at=datetime.now(timezone.utc),
                raw={"dry_run": True, "order_type": order.order_type},
            )
        )
        # `sleep(0)` cede explicitement la main a la boucle event-loop.
        # Cela reproduit le comportement cooperatif d'un I/O async reel,
        # sans introduire de latence artificielle dans les tests.
        await asyncio.sleep(0)
        return submitted

    async def cancel_order(self, client_order_id: str) -> None:
        strategy_name = (
            client_order_id[4:]
            if client_order_id.startswith("dry-")
            else client_order_id
        )
        # Meme en dry-run, on garde le branchement pour tolerer un id deja
        # "brut" et eviter un couplage fragile au prefixe `dry-`.
        
        self.events.append(
            OrderEvent(
                strategy_name=strategy_name,
                client_order_id=client_order_id,
                status=OrderStatus.CANCELED,
                received_at=datetime.now(timezone.utc),
                raw={"dry_run": True},
            )
        )
        return None

    async def book_snapshots(self, symbol: str):
        yield BookSnapshot(
            symbol=symbol,
            received_at=datetime.now(timezone.utc),
            bids=(BookLevel(price=Decimal("100.0"), quantity=Decimal("1.0")),),
            asks=(BookLevel(price=Decimal("100.5"), quantity=Decimal("1.0")),),
        )

    async def order_events(self):
        for event in tuple(self.events):
            yield event
