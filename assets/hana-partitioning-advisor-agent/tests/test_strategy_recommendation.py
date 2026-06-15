"""Unit tests for recommend_partition_strategy tool."""
from __future__ import annotations

from unittest.mock import MagicMock

import pytest


@pytest.fixture(autouse=True)
def use_sys_path(add_agent_to_path):
    pass


def _make_mock_conn(plan_rows=None):
    cursor = MagicMock()
    cursor.fetchone.return_value = ("HDB",)
    cursor.fetchall.return_value = plan_rows or []
    conn = MagicMock()
    conn.cursor.return_value = cursor
    return conn


class TestRecommendPartitionStrategy:
    def test_returns_full_recommendation_structure(self):
        """Returns all required fields in the recommendation dict."""
        import tools.hana_connection as hconn
        import tools.strategy_recommendation as mod

        hconn._connection = _make_mock_conn()

        result = mod.recommend_partition_strategy.invoke({"table_schema": "SAPHANADB", "table": "BKPF"})

        assert "recommended_strategy" in result
        assert "partition_columns" in result
        assert "sap_note_references" in result
        assert "rationale" in result
        assert "ddl_preview" in result
        assert result.get("human_review_required") is True

    def test_ddl_preview_contains_human_review_marker(self):
        """DDL preview must always contain 'FOR HUMAN REVIEW ONLY'."""
        import tools.hana_connection as hconn
        import tools.strategy_recommendation as mod

        hconn._connection = _make_mock_conn()

        result = mod.recommend_partition_strategy.invoke({"table_schema": "S", "table": "T"})
        assert "FOR HUMAN REVIEW ONLY" in result["ddl_preview"]
        assert "NOT FOR AUTONOMOUS EXECUTION" in result["ddl_preview"]

    def test_strategy_is_valid_enum_value(self):
        """recommended_strategy must be one of the four valid strategies."""
        import tools.hana_connection as hconn
        import tools.strategy_recommendation as mod

        hconn._connection = _make_mock_conn()

        result = mod.recommend_partition_strategy.invoke({"table_schema": "S", "table": "T"})
        assert result["recommended_strategy"] in ("Hash", "Range", "Round-Robin", "Multi-level")

    def test_sap_note_references_non_empty(self):
        """sap_note_references must contain at least one SAP Note reference."""
        import tools.hana_connection as hconn
        import tools.strategy_recommendation as mod

        hconn._connection = _make_mock_conn()

        result = mod.recommend_partition_strategy.invoke({"table_schema": "S", "table": "T"})
        assert len(result["sap_note_references"]) > 0
        # Each reference should mention a SAP note number
        assert any("2044468" in ref or "2289491" in ref for ref in result["sap_note_references"])

    def test_no_connection_returns_error(self):
        """Returns error dict when no active connection."""
        import tools.hana_connection as hconn
        import tools.strategy_recommendation as mod

        hconn._connection = None
        result = mod.recommend_partition_strategy.invoke({"table_schema": "S", "table": "T"})
        assert result["status"] == "error"

    def test_m3_achieved_log_emitted(self, caplog):
        """M3.achieved milestone log is emitted on success."""
        import logging
        import tools.hana_connection as hconn
        import tools.strategy_recommendation as mod

        hconn._connection = _make_mock_conn()

        with caplog.at_level(logging.INFO, logger="tools.strategy_recommendation"):
            mod.recommend_partition_strategy.invoke({"table_schema": "S", "table": "T"})

        assert any("M3.achieved" in r.message for r in caplog.records)


class TestPartitioningRulesPolicy:
    def test_hash_strategy_for_equality_filter(self):
        """Dominant equality filter → Hash strategy with SAP Note 2044468."""
        from policy.partitioning_rules import select_strategy

        cols = [{"column": "CLIENT", "frequency_count": 50, "frequency_pct": 0.60,
                 "filter_type": "equality"}]
        strategy, notes = select_strategy(cols)
        assert strategy == "Hash"
        assert any("2044468" in n for n in notes)

    def test_range_strategy_for_date_filter(self):
        """Dominant date_range filter → Range strategy with SAP Note 2289491."""
        from policy.partitioning_rules import select_strategy

        cols = [{"column": "BUDAT", "frequency_count": 30, "frequency_pct": 0.40,
                 "filter_type": "date_range"}]
        strategy, notes = select_strategy(cols)
        assert strategy == "Range"
        assert any("2289491" in n for n in notes)

    def test_multilevel_for_mixed_patterns(self):
        """Both equality and range dominant filters → Multi-level strategy."""
        from policy.partitioning_rules import select_strategy

        cols = [
            {"column": "CLIENT",  "frequency_count": 40, "frequency_pct": 0.50, "filter_type": "equality"},
            {"column": "BUDAT",   "frequency_count": 30, "frequency_pct": 0.35, "filter_type": "date_range"},
        ]
        strategy, _ = select_strategy(cols)
        assert strategy == "Multi-level"

    def test_roundrobin_when_no_dominant_filter(self):
        """No filter columns → Round-Robin with SAP Note 2044468."""
        from policy.partitioning_rules import select_strategy

        strategy, notes = select_strategy([])
        assert strategy == "Round-Robin"
        assert any("2044468" in n for n in notes)

    def test_ddl_contains_not_for_execution(self):
        """DDL preview always includes NOT FOR AUTONOMOUS EXECUTION."""
        from policy.partitioning_rules import generate_ddl_preview

        ddl = generate_ddl_preview("SCHEMA", "TABLE", "Hash",
                                   [{"column": "CLIENT", "justification": "test"}])
        assert "NOT FOR AUTONOMOUS EXECUTION" in ddl
