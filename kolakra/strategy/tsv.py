"""Parser for the legacy kola TSV strategy format."""

from __future__ import annotations

import csv
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Iterable, Mapping, TextIO

from kolakra.domain import HookSpec, OrderSpec, Side, StrategyRow

EXPECTED_COLUMNS = (
    "name",
    "tps_run",
    "essais",
    "tOut",
    "pause",
    "side",
    "oType",
    "oDelta",
    "tType",
    "tDelta",
    "atype",
    "q",
    "tp",
    "prix",
    "hook",
)


def parse_tsv_file(path: str | Path) -> tuple[StrategyRow, ...]:
    """Parse active strategy rows from a legacy TSV file."""

    with Path(path).open(newline="") as handle:
        return parse_tsv_rows(handle)


def parse_tsv_rows(handle: TextIO) -> tuple[StrategyRow, ...]:
    reader = csv.DictReader(handle, delimiter="\t")
    rows = [_parse_row(_clean_row(row)) for row in reader if _is_active(row)]
    return tuple(rows)


def _is_active(row: Mapping[str, str | None]) -> bool:
    name = (row.get("name") or "").strip()
    return bool(name) and not name.startswith("#")


def _clean_row(row: Mapping[str, str | None]) -> dict[str, str]:
    return {column: (row.get(column) or "").strip() for column in EXPECTED_COLUMNS}


def _parse_row(row: dict[str, str]) -> StrategyRow:
    return StrategyRow(
        order=OrderSpec(
            name=row["name"],
            side=Side(row["side"].lower()),
            order_type=row["oType"],
            tail_type=row["tType"],
            quantity=_decimal_or_none(row["q"]),
            tail_parameter=_decimal_or_none(row["tp"]),
            prices=_split_prices(row["prix"]),
            atype=row["atype"],
            hook=HookSpec(row["hook"]) if row["hook"] else None,
        ),
        start_after_minutes=_decimal_or_zero(row["tps_run"]),
        retries=int(_decimal_or_zero(row["essais"])),
        timeout_minutes=_decimal_or_none(row["tOut"]),
        pause_minutes=_decimal_or_none(row["pause"]),
        raw=row,
    )


def _split_prices(value: str) -> tuple[str, ...]:
    return tuple(part for part in value.split() if part)


def _decimal_or_none(value: str) -> Decimal | None:
    if not value:
        return None
    try:
        return Decimal(value)
    except InvalidOperation:
        return None


def _decimal_or_zero(value: str) -> Decimal:
    parsed = _decimal_or_none(value)
    return parsed if parsed is not None else Decimal("0")
