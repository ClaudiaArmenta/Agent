"""Unit tests for detect_skew tool."""
from __future__ import annotations

from unittest.mock import MagicMock

import pytest


@pytest.fixture(autouse=True)
def use_sys_path(add_agent_to_path):
    pass


def _make_mock_conn(partition_rows):
    cursor = MagicMock()
    cursor.fetchone.return_value = ("HDB",)
    cursor.fetchall.return_value = partition_rows
    conn = MagicMock()
    conn.cursor.return_value = cursor
    return conn


# Partition rows: (schema, table, part_id, record_count, disk_size_bytes)
BALANCED_PARTITIONS = [
    ("S", "T", 1, 1_000_000, 1_073_741_824),  # 1 GB
    ("S", "T", 2, 1_100_000, 1_073_741_824),
    ("S", "T", 3,   900_000, 1_073_741_824),
]

SKEWED_PARTITIONS = [
    # avg = (12_000_000 + 1_000_000 + 1_000_000) / 3 = 4_666_666
    # max = 12_000_000 > 3 * 4_666_666 = 14_000_000? No — need bigger skew
    # avg = (30_000_000 + 500_000 + 500_000) / 3 = 10_333_333
    # max = 30_000_000 > 3 * 10_333_333 = 31_000_000? Still No
    # Use clear 4× skew: avg = (40_000_000 + 1_000_000 + 1_000_000) / 3 = 14_000_000
    # max = 40_000_000 > 3 * 14_000_000 = 42_000_000? Still No
    # Better: (40_000_000 + 500_000 + 500_000) / 3 = 13_666_666; 40M > 3*13.7M=41M? No
    # Simplest: two tiny, one huge. avg=(50M+1+1)/3=16.7M; 50M > 3*16.7M=50.1M? Barely no
    # Use 4 partitions: avg=(50M+1M+1M+1M)/4=13.25M; 50M > 3*13.25M=39.75M? YES!
    ("S", "BIG_TABLE", 1, 50_000_000, 53_687_091_200),   # 50 GB
    ("S", "BIG_TABLE", 2,  1_000_000,  1_073_741_824),
    ("S", "BIG_TABLE", 3,  1_000_000,  1_073_741_824),
    ("S", "BIG_TABLE", 4,  1_000_000,  1_073_741_824),
]


class TestDetectSkew:
    def test_balanced_partitions_not_flagged(self):
        """Tables with balanced partitions are not reported as skewed."""
        import tools.hana_connection as hconn
        import tools.skew_detection as mod

        hconn._connection = _make_mock_conn(BALANCED_PARTITIONS)
        result = mod.detect_skew.invoke({"schema_filter": None})

        assert result["skewed_table_count"] == 0
        assert result["skewed_tables"] == []

    def test_skewed_table_detected(self):
        """Table where largest partition is 4× average is flagged as skewed."""
        import tools.hana_connection as hconn
        import tools.skew_detection as mod

        hconn._connection = _make_mock_conn(SKEWED_PARTITIONS)
        result = mod.detect_skew.invoke({"schema_filter": None})

        assert result["skewed_table_count"] == 1
        skewed = result["skewed_tables"][0]
        assert skewed["schema"] == "S"
        assert skewed["table"] == "BIG_TABLE"

    def test_ddl_rebalancing_generated_for_skewed_table(self):
        """Each skewed table has a ddl_rebalancing field annotated NOT FOR AUTONOMOUS EXECUTION."""
        import tools.hana_connection as hconn
        import tools.skew_detection as mod

        hconn._connection = _make_mock_conn(SKEWED_PARTITIONS)
        result = mod.detect_skew.invoke({})

        assert len(result["skewed_tables"]) == 1
        ddl = result["skewed_tables"][0]["ddl_rebalancing"]
        assert "NOT FOR AUTONOMOUS EXECUTION" in ddl
        assert result["skewed_tables"][0]["human_review_required"] is True

    def test_partition_metrics_include_deviation_pct(self):
        """partition_metrics contains deviation_pct for each partition."""
        import tools.hana_connection as hconn
        import tools.skew_detection as mod

        hconn._connection = _make_mock_conn(SKEWED_PARTITIONS)
        result = mod.detect_skew.invoke({})

        metrics = result["skewed_tables"][0]["partition_metrics"]
        assert len(metrics) == 4
        assert all("deviation_pct" in m for m in metrics)

    def test_no_connection_returns_error(self):
        """Returns error dict when no active connection."""
        import tools.hana_connection as hconn
        import tools.skew_detection as mod

        hconn._connection = None
        result = mod.detect_skew.invoke({})
        assert result["status"] == "error"

    def test_m4_achieved_log_emitted(self, caplog):
        """M4.achieved milestone log is emitted."""
        import logging
        import tools.hana_connection as hconn
        import tools.skew_detection as mod

        hconn._connection = _make_mock_conn(SKEWED_PARTITIONS)

        with caplog.at_level(logging.INFO, logger="tools.skew_detection"):
            mod.detect_skew.invoke({})

        assert any("M4.achieved" in r.message for r in caplog.records)
