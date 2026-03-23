"""Unit tests for AutonomousAgent in autonomous.py."""
import pytest
from unittest.mock import MagicMock, patch
from pathlib import Path

import autonomous as autonomous_module
from autonomous import AutonomousAgent


@pytest.fixture
def mock_agent():
    agent = MagicMock()
    agent._execute_with_risk.return_value = "ok"
    return agent


@pytest.fixture
def auto(mock_agent, tmp_path):
    clients = {
        "stream": MagicMock(),
        "notifier": MagicMock(),
        "risk": MagicMock(),
        "store": MagicMock(),
        "spot": MagicMock(),
        "futures": MagicMock(),
    }
    clients["risk"].get_status.return_value = {"circuit_broken": False}

    state_file = tmp_path / "agent_state.yaml"
    # Patch the module-level STATE_FILE so _save_state/_load_state use tmp_path
    with patch.object(autonomous_module, "STATE_FILE", state_file):
        a = AutonomousAgent(mock_agent, clients)
        a._state_file = state_file
        yield a


class TestRuleManagement:
    def test_add_rule_returns_int_id(self, auto):
        rule_id = auto.add_rule({"name": "test_rule", "trigger": "price",
                                 "symbol": "BTC/USDT", "direction": "below",
                                 "price": 80000.0, "action": "place_order", "params": {}})
        assert isinstance(rule_id, int)

    def test_add_rule_ids_are_sequential(self, auto):
        id1 = auto.add_rule({"name": "rule1", "trigger": "price",
                              "symbol": "BTC/USDT", "direction": "below",
                              "price": 80000.0, "action": "place_order", "params": {}})
        id2 = auto.add_rule({"name": "rule2", "trigger": "price",
                              "symbol": "ETH/USDT", "direction": "above",
                              "price": 3000.0, "action": "place_order", "params": {}})
        assert id2 == id1 + 1

    def test_list_rules_returns_added_rules(self, auto):
        auto.add_rule({"name": "rule_a", "trigger": "price",
                       "symbol": "BTC/USDT", "direction": "below",
                       "price": 80000.0, "action": "place_order", "params": {}})
        rules = auto.list_rules()
        assert len(rules) == 1
        assert rules[0]["name"] == "rule_a"

    def test_remove_rule_returns_true(self, auto):
        rule_id = auto.add_rule({"name": "to_remove", "trigger": "price",
                                 "symbol": "BTC/USDT", "direction": "below",
                                 "price": 80000.0, "action": "place_order", "params": {}})
        result = auto.remove_rule(rule_id)
        assert result is True

    def test_remove_rule_removes_from_list(self, auto):
        rule_id = auto.add_rule({"name": "to_remove", "trigger": "price",
                                 "symbol": "BTC/USDT", "direction": "below",
                                 "price": 80000.0, "action": "place_order", "params": {}})
        auto.remove_rule(rule_id)
        assert auto.list_rules() == []

    def test_remove_nonexistent_rule_returns_false(self, auto):
        result = auto.remove_rule(9999)
        assert result is False


class TestStateMachine:
    def test_initial_state_is_idle(self, auto):
        assert auto._state == "idle"

    def test_start_sets_monitoring(self, auto):
        auto.start()
        assert auto._state == "monitoring"
        auto.stop()

    def test_pause_sets_paused(self, auto):
        auto.start()
        auto.pause()
        assert auto._state == "paused"
        auto.stop()

    def test_stop_sets_idle(self, auto):
        auto.start()
        auto.stop()
        assert auto._state == "idle"

    def test_resume_sets_monitoring(self, auto):
        auto.start()
        auto.pause()
        auto.resume()
        assert auto._state == "monitoring"
        auto.stop()


class TestFireRule:
    def test_fire_calls_execute_with_risk(self, auto, mock_agent):
        auto.start()
        rule = {"id": 1, "name": "test", "action": "place_order",
                "params": {"symbol": "BTC/USDT"}, "fire_count": 0}
        auto.fire_rule(rule)
        mock_agent._execute_with_risk.assert_called_once_with(
            "place_order", {"symbol": "BTC/USDT"}
        )
        auto.stop()

    def test_fire_skipped_when_paused(self, auto, mock_agent):
        auto.start()
        auto.pause()
        rule = {"id": 1, "name": "test", "action": "place_order",
                "params": {}, "fire_count": 0}
        result = auto.fire_rule(rule)
        mock_agent._execute_with_risk.assert_not_called()
        assert "paused" in result
        auto.stop()

    def test_fire_skipped_when_idle(self, auto, mock_agent):
        # agent is idle (not started)
        rule = {"id": 1, "name": "test", "action": "place_order",
                "params": {}, "fire_count": 0}
        result = auto.fire_rule(rule)
        mock_agent._execute_with_risk.assert_not_called()
        assert "idle" in result

    def test_fire_increments_fire_count(self, auto, mock_agent):
        auto.start()
        rule = {"id": 1, "name": "test", "action": "place_order",
                "params": {}, "fire_count": 0}
        auto.fire_rule(rule)
        assert rule["fire_count"] == 1
        auto.stop()


class TestPersistence:
    def test_state_saved_on_add_rule(self, auto, tmp_path):
        state_file = tmp_path / "agent_state.yaml"
        with patch.object(autonomous_module, "STATE_FILE", state_file):
            auto.add_rule({"name": "saved_rule", "trigger": "price",
                           "symbol": "BTC/USDT", "direction": "below",
                           "price": 80000.0, "action": "place_order", "params": {}})
        assert state_file.exists()

    def test_get_status_returns_correct_rule_count(self, auto):
        auto.add_rule({"name": "r1", "trigger": "price", "symbol": "BTC/USDT",
                       "direction": "below", "price": 80000.0,
                       "action": "place_order", "params": {}})
        auto.add_rule({"name": "r2", "trigger": "price", "symbol": "ETH/USDT",
                       "direction": "above", "price": 3000.0,
                       "action": "place_order", "params": {}})
        status = auto.get_status()
        assert status["rule_count"] == 2
        assert status["state"] == "idle"
        assert len(status["rules"]) == 2
