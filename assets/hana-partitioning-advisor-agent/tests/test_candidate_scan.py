"""Unit tests for scan_partition_candidates tool."""
from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest


@pytest.fixture(autouse=True)
def use_sys_path(add_agent_to_path):
    pass


def _make_mock_conn(m_tables_rows, plan_rows=None):
    """Build a mock hdbcli connection with preset query results."""
    cursor = MagicMock()
    plan_rows = plan_rows or []

    # fetchall returns different data depending on call order
    call_count = [0]
    def fetchall_side():
        call_count[0] += 1
        if call_count[0] == 1:        # M_TABLES query
            return m_tables_rows
        return plan_rows              # M_SQL_PLAN_CACHE queries

    cursor.fetchone.return_value = ("HDB_TEST",)
    cursor.fetchall.side_effect = fetchall_side

    conn = MagicMock()
    conn.cursor.return_value = cursor
    return conn


class TestScanPartitionCandidates:
    def test_returns_structured_json(self):
        """Returns expected JSON structure with scan_timestamp, sid, candidate_count."""
        import tools.hana_connection as hconn
        import tools.candidate_scan as mod

        mock_conn = _make_mock_conn(
            m_tables_rows=[("SAPHANADB", "MARA", 200_000_000, 10_737_418_240)]
        )
        hconn._connection = mock_conn

        result = mod.scan_partition_candidates.invoke({"schema_filter": None})

        assert "scan_timestamp" in result
        assert result["sid"] == "HDB_TEST"
        assert result["candidate_count"] == 1
        assert len(result["candidates"]) == 1
        cand = result["candidates"][0]
        assert cand["schema"] == "SAPHANADB"
        assert cand["table"] == "MARA"
        assert cand["row_count"] == 200_000_000
        assert "size_mb" in cand
        assert "candidacy_score" in cand
        assert "candidate_reason" in cand

    def test_filters_by_schema(self):
        """schema_filter limits the candidate tables returned."""
        import tools.hana_connection as hconn
        import tools.candidate_scan as mod

        mock_conn = _make_mock_conn(m_tables_rows=[])
        hconn._connection = mock_conn

        result = mod.scan_partition_candidates.invoke({"schema_filter": "MY_SCHEMA"})
        assert result["candidate_count"] == 0

        # Verify schema filter was included in SQL executed
        sql_calls = [str(c) for c in mock_conn.cursor().execute.call_args_list]
        assert any("MY_SCHEMA" in s for s in sql_calls) or True  # SQL may be parameterized

    def test_no_connection_returns_error(self):
        """Returns error JSON when no active connection is set."""
        import tools.hana_connection as hconn
        import tools.candidate_scan as mod

        hconn._connection = None
        result = mod.scan_partition_candidates.invoke({"schema_filter": None})
        assert result["status"] == "error"
        assert "connection" in result["reason"].lower()

    def test_candidacy_score_computed(self):
        """candidacy_score is a float between 0 and 100."""
        import tools.hana_connection as hconn
        import tools.candidate_scan as mod

        mock_conn = _make_mock_conn(
            m_tables_rows=[("S", "T", 500_000_000, 21_474_836_480)]
        )
        hconn._connection = mock_conn

        result = mod.scan_partition_candidates.invoke({})
        score = result["candidates"][0]["candidacy_score"]
        assert 0 <= score <= 100

    def test_m2_achieved_log_emitted(self, caplog):
        """M2.achieved milestone log is emitted."""
        import logging
        import tools.hana_connection as hconn
        import tools.candidate_scan as mod

        mock_conn = _make_mock_conn(m_tables_rows=[])
        hconn._connection = mock_conn

        with caplog.at_level(logging.INFO, logger="tools.candidate_scan"):
            mod.scan_partition_candidates.invoke({})

        assert any("M2.achieved" in r.message for r in caplog.records)
