"""Unit tests for config.py."""
import pytest
from config import ExchangeConfig, load_exchange_config, load_config


class TestExchangeConfig:
    def test_futures_fallback_to_spot(self):
        cfg = ExchangeConfig(exchange="binance", api_key="k", api_secret="s")
        assert cfg.futures_api_key == "k"
        assert cfg.futures_api_secret == "s"

    def test_explicit_futures_not_overridden(self):
        cfg = ExchangeConfig(
            exchange="kucoin", api_key="k", api_secret="s",
            futures_api_key="fk", futures_api_secret="fs",
        )
        assert cfg.futures_api_key == "fk"


class TestLoadExchangeConfig:
    def test_kucoin_requires_passphrase(self, monkeypatch):
        monkeypatch.setenv("KUCOIN_API_KEY", "k")
        monkeypatch.setenv("KUCOIN_API_SECRET", "s")
        monkeypatch.delenv("KUCOIN_PASSPHRASE", raising=False)
        with pytest.raises(EnvironmentError, match="PASSPHRASE"):
            load_exchange_config("kucoin")

    def test_binance_no_passphrase_needed(self, monkeypatch):
        monkeypatch.setenv("BINANCE_API_KEY", "k")
        monkeypatch.setenv("BINANCE_API_SECRET", "s")
        cfg = load_exchange_config("binance")
        assert cfg.exchange == "binance"
        assert cfg.passphrase == ""

    def test_okx_requires_passphrase(self, monkeypatch):
        monkeypatch.setenv("OKX_API_KEY", "k")
        monkeypatch.setenv("OKX_API_SECRET", "s")
        monkeypatch.delenv("OKX_PASSPHRASE", raising=False)
        with pytest.raises(EnvironmentError, match="PASSPHRASE"):
            load_exchange_config("okx")

    def test_missing_api_key_raises(self, monkeypatch):
        monkeypatch.delenv("BINANCE_API_KEY", raising=False)
        with pytest.raises(EnvironmentError, match="API_KEY"):
            load_exchange_config("binance")

    def test_missing_api_secret_raises(self, monkeypatch):
        monkeypatch.setenv("BINANCE_API_KEY", "k")
        monkeypatch.delenv("BINANCE_API_SECRET", raising=False)
        with pytest.raises(EnvironmentError, match="API_SECRET"):
            load_exchange_config("binance")

    def test_kucoin_separate_futures_keys(self, monkeypatch):
        monkeypatch.setenv("KUCOIN_API_KEY", "spot_k")
        monkeypatch.setenv("KUCOIN_API_SECRET", "spot_s")
        monkeypatch.setenv("KUCOIN_PASSPHRASE", "spot_p")
        monkeypatch.setenv("KUCOIN_FUTURES_API_KEY", "fut_k")
        monkeypatch.setenv("KUCOIN_FUTURES_API_SECRET", "fut_s")
        monkeypatch.setenv("KUCOIN_FUTURES_PASSPHRASE", "fut_p")
        cfg = load_exchange_config("kucoin")
        assert cfg.api_key == "spot_k"
        assert cfg.futures_api_key == "fut_k"

    def test_load_config_backward_compat(self, monkeypatch):
        monkeypatch.setenv("KUCOIN_API_KEY", "k")
        monkeypatch.setenv("KUCOIN_API_SECRET", "s")
        monkeypatch.setenv("KUCOIN_PASSPHRASE", "p")
        cfg = load_config()
        assert cfg.exchange == "kucoin"
