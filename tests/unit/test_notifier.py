"""Unit tests for notifier.py."""
import pytest
from unittest.mock import patch, MagicMock
from notifier import Notifier


@pytest.fixture
def tg_notifier(monkeypatch):
    """Notifier with Telegram configured, Feishu not."""
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "fake_token")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "12345")
    monkeypatch.delenv("FEISHU_WEBHOOK_URL", raising=False)
    return Notifier()


@pytest.fixture
def empty_notifier(monkeypatch):
    """Notifier with no backends configured."""
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.delenv("TELEGRAM_CHAT_ID", raising=False)
    monkeypatch.delenv("FEISHU_WEBHOOK_URL", raising=False)
    return Notifier()


@pytest.fixture
def feishu_notifier(monkeypatch):
    """Notifier with Feishu configured, Telegram not."""
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.delenv("TELEGRAM_CHAT_ID", raising=False)
    monkeypatch.setenv("FEISHU_WEBHOOK_URL", "https://open.feishu.cn/open-apis/bot/v2/hook/xxx")
    return Notifier()


class TestConfiguration:
    """Test notifier configuration detection."""

    def test_no_backends(self, empty_notifier):
        """is_configured() returns False when no backends are set."""
        assert empty_notifier.is_configured() is False

    def test_telegram_configured(self, tg_notifier):
        """is_configured() returns True when Telegram is configured."""
        assert tg_notifier.is_configured() is True

    def test_feishu_configured(self, feishu_notifier):
        """is_configured() returns True when Feishu is configured."""
        assert feishu_notifier.is_configured() is True

    def test_status_string_empty(self, empty_notifier):
        """status() returns Chinese message when no backends configured."""
        s = empty_notifier.status()
        assert "未配置" in s

    def test_status_string_telegram(self, tg_notifier):
        """status() mentions 'telegram' when Telegram is configured."""
        s = tg_notifier.status()
        assert "telegram" in s

    def test_status_string_feishu(self, feishu_notifier):
        """status() mentions 'feishu' when Feishu is configured."""
        s = feishu_notifier.status()
        assert "feishu" in s


class TestSend:
    """Test send() method behavior."""

    @patch("notifier.urllib.request.urlopen")
    def test_send_success_telegram(self, mock_urlopen, tg_notifier):
        """send() to Telegram returns {"sent": 1} on success."""
        mock_resp = MagicMock()
        mock_resp.read.return_value = b'{"ok": true}'
        mock_resp.__enter__ = lambda s: mock_resp
        mock_resp.__exit__ = MagicMock(return_value=False)
        mock_urlopen.return_value = mock_resp

        result = tg_notifier.send("test message")
        assert result["sent"] == 1
        assert result["skipped"] == 0
        assert result["errors"] == []

    @patch("notifier.urllib.request.urlopen")
    def test_send_success_feishu(self, mock_urlopen, feishu_notifier):
        """send() to Feishu returns {"sent": 1} on success (code=0)."""
        mock_resp = MagicMock()
        mock_resp.read.return_value = b'{"code": 0, "msg": "ok"}'
        mock_resp.__enter__ = lambda s: mock_resp
        mock_resp.__exit__ = MagicMock(return_value=False)
        mock_urlopen.return_value = mock_resp

        result = feishu_notifier.send("test message")
        assert result["sent"] == 1
        assert result["skipped"] == 0
        assert result["errors"] == []

    def test_send_no_backends(self, empty_notifier):
        """send() returns skipped=1 with reason when no backends configured."""
        result = empty_notifier.send("test")
        assert result["sent"] == 0
        assert result["skipped"] == 1
        assert result["reason"] == "no backends configured"
        assert result["errors"] == []

    @patch("notifier.urllib.request.urlopen")
    def test_rate_limiting(self, mock_urlopen, tg_notifier):
        """send() returns skipped=1 with 'rate limited' reason after 10 sends."""
        mock_resp = MagicMock()
        mock_resp.read.return_value = b'{"ok": true}'
        mock_resp.__enter__ = lambda s: mock_resp
        mock_resp.__exit__ = MagicMock(return_value=False)
        mock_urlopen.return_value = mock_resp

        # Send 10 messages (should all succeed)
        for _ in range(10):
            result = tg_notifier.send("msg")
            assert result["sent"] == 1

        # 11th message should be rate limited
        result = tg_notifier.send("one too many")
        assert result["sent"] == 0
        assert result["skipped"] == 1
        assert result["reason"] == "rate limited"

    @patch("notifier.urllib.request.urlopen")
    def test_network_error_handled(self, mock_urlopen, tg_notifier):
        """send() catches network errors and returns errors list."""
        import urllib.error
        mock_urlopen.side_effect = urllib.error.URLError("connection refused")

        result = tg_notifier.send("test")
        assert result["sent"] == 0
        assert result["skipped"] == 0
        assert len(result["errors"]) > 0
        assert "connection refused" in result["errors"][0]

    @patch("notifier.urllib.request.urlopen")
    def test_telegram_api_error(self, mock_urlopen, tg_notifier):
        """send() detects Telegram API errors (ok=false) and returns error."""
        mock_resp = MagicMock()
        mock_resp.read.return_value = b'{"ok": false, "description": "Chat not found"}'
        mock_resp.__enter__ = lambda s: mock_resp
        mock_resp.__exit__ = MagicMock(return_value=False)
        mock_urlopen.return_value = mock_resp

        result = tg_notifier.send("test")
        assert result["sent"] == 0
        assert len(result["errors"]) > 0
        assert "telegram" in result["errors"][0].lower()

    @patch("notifier.urllib.request.urlopen")
    def test_feishu_api_error(self, mock_urlopen, feishu_notifier):
        """send() detects Feishu API errors (code!=0) and returns error."""
        mock_resp = MagicMock()
        mock_resp.read.return_value = b'{"code": 30013, "msg": "Invalid webhook URL"}'
        mock_resp.__enter__ = lambda s: mock_resp
        mock_resp.__exit__ = MagicMock(return_value=False)
        mock_urlopen.return_value = mock_resp

        result = feishu_notifier.send("test")
        assert result["sent"] == 0
        assert len(result["errors"]) > 0
        assert "feishu" in result["errors"][0].lower()

    @patch("notifier.urllib.request.urlopen")
    def test_message_prefixes_by_level(self, mock_urlopen, tg_notifier):
        """send() adds emoji prefix based on level parameter."""
        mock_resp = MagicMock()
        mock_resp.read.return_value = b'{"ok": true}'
        mock_resp.__enter__ = lambda s: mock_resp
        mock_resp.__exit__ = MagicMock(return_value=False)
        mock_urlopen.return_value = mock_resp

        # Send with different levels
        tg_notifier.send("info msg", level="INFO")
        tg_notifier.send("warning msg", level="WARNING")
        tg_notifier.send("critical msg", level="CRITICAL")

        # Verify urlopen was called 3 times
        assert mock_urlopen.call_count == 3

        # Check that different level tags are in the requests (JSON-encoded)
        calls = mock_urlopen.call_args_list
        assert b"INFO" in calls[0][0][0].data
        assert b"WARNING" in calls[1][0][0].data
        assert b"CRITICAL" in calls[2][0][0].data


class TestDualBackends:
    """Test behavior with multiple backends configured."""

    @pytest.fixture
    def both_backends_notifier(self, monkeypatch):
        """Notifier with both Telegram and Feishu configured."""
        monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "fake_token")
        monkeypatch.setenv("TELEGRAM_CHAT_ID", "12345")
        monkeypatch.setenv("FEISHU_WEBHOOK_URL", "https://open.feishu.cn/open-apis/bot/v2/hook/xxx")
        return Notifier()

    @patch("notifier.urllib.request.urlopen")
    def test_both_backends_success(self, mock_urlopen, both_backends_notifier):
        """send() succeeds to both backends when both respond ok."""
        mock_resp = MagicMock()
        # First call (Telegram) returns ok=true
        # Second call (Feishu) returns code=0
        mock_resp.read.side_effect = [b'{"ok": true}', b'{"code": 0, "msg": "ok"}']
        mock_resp.__enter__ = lambda s: mock_resp
        mock_resp.__exit__ = MagicMock(return_value=False)
        mock_urlopen.return_value = mock_resp

        result = both_backends_notifier.send("test message")
        assert result["sent"] == 2
        assert result["skipped"] == 0
        assert result["errors"] == []

    @patch("notifier.urllib.request.urlopen")
    def test_one_backend_fails(self, mock_urlopen, both_backends_notifier):
        """send() reports partial success when one backend fails."""
        mock_resp = MagicMock()
        # Telegram succeeds, Feishu fails
        mock_resp.read.side_effect = [b'{"ok": true}', b'{"code": 30013, "msg": "Invalid"}']
        mock_resp.__enter__ = lambda s: mock_resp
        mock_resp.__exit__ = MagicMock(return_value=False)
        mock_urlopen.return_value = mock_resp

        result = both_backends_notifier.send("test message")
        assert result["sent"] == 1
        assert result["skipped"] == 0
        assert len(result["errors"]) == 1
        assert "feishu" in result["errors"][0].lower()
