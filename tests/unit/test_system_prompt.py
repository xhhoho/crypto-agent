"""Unit tests for system_prompt.py."""
from system_prompt import get_system_prompt, SYSTEM_PROMPT


def test_kucoin_prompt_contains_name():
    p = get_system_prompt("kucoin")
    assert "KuCoin" in p


def test_binance_prompt_contains_name():
    assert "Binance" in get_system_prompt("binance")


def test_unknown_exchange_uses_uppercase():
    p = get_system_prompt("mexc")
    assert "MEXC" in p


def test_system_prompt_constant_is_kucoin():
    assert SYSTEM_PROMPT == get_system_prompt("kucoin")


def test_mcp_system_prompt_contains_exchange_name():
    from system_prompt import get_mcp_system_prompt
    prompt = get_mcp_system_prompt("binance")
    assert "Binance" in prompt

def test_mcp_system_prompt_no_confirmation_rule():
    from system_prompt import get_mcp_system_prompt
    prompt = get_mcp_system_prompt("kucoin")
    assert "确认" not in prompt
    assert "同意" not in prompt

def test_mcp_system_prompt_has_mcp_context():
    from system_prompt import get_mcp_system_prompt
    prompt = get_mcp_system_prompt("kucoin")
    assert "MCP" in prompt
