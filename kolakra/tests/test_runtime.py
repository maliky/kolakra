from kolakra.config import AppConfig
from kolakra.exchange import DryRunExchange
from kolakra.runtime import RuntimePlan, run_strategy_dry_loop
from kolakra.strategy import parse_tsv_file


def test_dry_loop_submits_hooked_orders_after_source_event():
    rows = parse_tsv_file("Orders/xbt_bk.tsv")
    plan = RuntimePlan(
        strategies=rows,
        config=AppConfig(
            api_key=None,
            api_secret=None,
            database_path=":memory:",
        ),
    )

    result = run_sync(run_strategy_dry_loop(plan, DryRunExchange(), max_ticks=2))

    assert "dry-XBlx1" in result.submitted_client_order_ids
    assert "dry-XBlH1" in result.submitted_client_order_ids
    assert result.pending_strategy_names == ()


def run_sync(coro):
    import asyncio

    return asyncio.run(coro)
