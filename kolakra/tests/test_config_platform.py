from kolakra.config import AppConfig


def test_defaults_to_spot_test_endpoints(monkeypatch):
    monkeypatch.delenv("KOLAKRA_PLATFORM", raising=False)
    monkeypatch.delenv("KOLAKRA_ENV", raising=False)

    cfg = AppConfig.from_env()

    assert cfg.trading_platform == "spot"
    assert cfg.trading_environment == "test"
    assert cfg.kraken_rest_url == "https://api.kraken.com"


def test_futures_test_flag_switches_to_demo_endpoints(monkeypatch):
    monkeypatch.setenv("KOLAKRA_PLATFORM", "futures")
    monkeypatch.setenv("KOLAKRA_ENV", "test")

    cfg = AppConfig.from_env()

    assert cfg.kraken_rest_url == "https://demo-futures.kraken.com/derivatives/api/v3"
    assert cfg.kraken_ws_public_url == "wss://demo-futures.kraken.com/ws/v1"


def test_futures_live_flag_switches_to_live_endpoints(monkeypatch):
    monkeypatch.setenv("KOLAKRA_PLATFORM", "futures")
    monkeypatch.setenv("KOLAKRA_ENV", "live")

    cfg = AppConfig.from_env()

    assert cfg.kraken_rest_url == "https://futures.kraken.com/derivatives/api/v3"
