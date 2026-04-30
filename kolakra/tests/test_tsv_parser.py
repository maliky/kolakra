from pathlib import Path

from kolakra.strategy import parse_tsv_file


ROOT = Path(__file__).resolve().parents[2]


def test_parse_demo_ada_active_rows():
    rows = parse_tsv_file(ROOT / "Orders" / "demo_ada.tsv")

    assert rows
    assert rows[0].order.name == "SLS0"


def test_parse_xbt_hooks():
    rows = parse_tsv_file(ROOT / "Orders" / "xbt_bk.tsv")
    hooked = {row.order.name: row.order.hook.raw for row in rows if row.order.hook}

    assert hooked["XBlH1"] == "XBlx1-S_F"
    assert hooked["XBrH"] == "XBrx-S_T"
