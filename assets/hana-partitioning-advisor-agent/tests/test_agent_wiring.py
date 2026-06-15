"""Tests for agent wiring — decorators, system prompt, tool registration."""
from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def use_sys_path(add_agent_to_path):
    pass


class TestAgentDecorators:
    def test_get_model_name_returns_string(self):
        """get_model_name returns a non-empty string."""
        from agent import get_model_name
        name = get_model_name()
        assert isinstance(name, str)
        assert len(name) > 0

    def test_get_temperature_returns_float(self):
        """get_temperature returns a float in [0, 1]."""
        from agent import get_temperature
        temp = get_temperature()
        assert isinstance(temp, float)
        assert 0.0 <= temp <= 1.0

    def test_get_system_prompt_contains_key_instructions(self):
        """System prompt includes core rules: JSON, no DDL, page size."""
        from agent import get_system_prompt
        prompt = get_system_prompt()
        assert "JSON" in prompt
        assert "DDL" in prompt
        assert "100" in prompt   # page size limit
        assert "human_review_required" in prompt

    def test_get_system_prompt_mentions_not_for_execution(self):
        """System prompt must reference NOT FOR AUTONOMOUS EXECUTION."""
        from agent import get_system_prompt
        prompt = get_system_prompt()
        assert "NOT FOR AUTONOMOUS EXECUTION" in prompt

    def test_agent_response_dataclass_fields(self):
        """AgentResponse has status and message fields."""
        from agent import AgentResponse
        resp = AgentResponse(status="completed", message="done")
        assert resp.status == "completed"
        assert resp.message == "done"


class TestHanaToolsRegistered:
    def test_all_six_tools_importable(self):
        """All six HANA tools can be imported without errors."""
        from tools.hana_connection      import connect_to_hana
        from tools.candidate_scan       import scan_partition_candidates
        from tools.strategy_recommendation import recommend_partition_strategy
        from tools.skew_detection       import detect_skew
        from tools.breach_alerts        import check_breach_alerts
        from tools.snapshot_persistence import persist_snapshot

        tools = [
            connect_to_hana, scan_partition_candidates, recommend_partition_strategy,
            detect_skew, check_breach_alerts, persist_snapshot,
        ]
        assert len(tools) == 6

    def test_all_tools_have_name_attribute(self):
        """All tools are LangChain tool objects with a .name attribute."""
        from tools.hana_connection      import connect_to_hana
        from tools.candidate_scan       import scan_partition_candidates
        from tools.strategy_recommendation import recommend_partition_strategy
        from tools.skew_detection       import detect_skew
        from tools.breach_alerts        import check_breach_alerts
        from tools.snapshot_persistence import persist_snapshot

        for t in [connect_to_hana, scan_partition_candidates, recommend_partition_strategy,
                  detect_skew, check_breach_alerts, persist_snapshot]:
            assert hasattr(t, "name"), f"{t} has no .name attribute"
            assert isinstance(t.name, str)
