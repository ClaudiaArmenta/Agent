"""Unit tests for check_breach_alerts tool."""
from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest


@pytest.fixture(autouse=True)
def use_sys_path(add_agent_to_path):
    pass


# Partition at 95% of the 1.49B-row ceiling
AT_RISK_ROW_COUNT = int(1_490_000_000 * 0.95)   # ~1.415B rows

PARTITION_ROWS_AT_RISK = [
    ("SAPHANADB", "BKPF", 1, AT_RISK_ROW_COUNT, 40 * 1024 * 1024 * 1024),  # 40 GB
]

TWO_SNAPSHOTS = [
    # Ordered desc by capturedAt (most recent first) — matching CAP $orderby=capturedAt desc
    {
        "capturedAt": "2026-05-21T00:00:00Z",
        "rowCount": AT_RISK_ROW_COUNT,
        "instanceSid": "HDB", "tableSchema": "SAPHANADB",
        "tableName": "BKPF", "partitionId": 1,
    },
    {
        "capturedAt": "2026-05-01T00:00:00Z",
        "rowCount": AT_RISK_ROW_COUNT - 5_000_000,
        "instanceSid": "HDB", "tableSchema": "SAPHANADB",
        "tableName": "BKPF", "partitionId": 1,
    },
]


def _make_mock_conn(partition_rows):
    cursor = MagicMock()
    cursor.fetchone.return_value = ("HDB",)
    cursor.fetchall.return_value = partition_rows
    conn = MagicMock()
    conn.cursor.return_value = cursor
    return conn


class TestCheckBreachAlerts:
    def test_at_risk_partition_detected(self):
        """Partition at 95% ceiling is included in alert list."""
        import tools.hana_connection as hconn
        import tools.breach_alerts as mod

        hconn._connection = _make_mock_conn(PARTITION_ROWS_AT_RISK)

        # Mock CAP snapshots endpoint and POST
        cap_response = MagicMock()
        cap_response.status_code = 200
        cap_response.json.return_value = {"value": TWO_SNAPSHOTS}
        cap_response.raise_for_status = MagicMock()

        post_response = MagicMock()
        post_response.raise_for_status = MagicMock()

        with patch("tools.breach_alerts.httpx.get", return_value=cap_response), \
             patch("tools.breach_alerts.httpx.post", return_value=post_response):
            result = mod.check_breach_alerts.invoke({"schema_filter": None})

        assert result["alert_count"] == 1
        alert = result["alerts"][0]
        assert alert["schema"] == "SAPHANADB"
        assert alert["table"] == "BKPF"
        assert alert["partition_id"] == 1
        assert alert["pct_of_row_ceiling"] > 0.90

    def test_projection_computed_with_two_snapshots(self):
        """With two snapshots, projection_available=True and projected_days_to_breach is set."""
        import tools.hana_connection as hconn
        import tools.breach_alerts as mod

        hconn._connection = _make_mock_conn(PARTITION_ROWS_AT_RISK)

        cap_response = MagicMock()
        cap_response.status_code = 200
        cap_response.json.return_value = {"value": TWO_SNAPSHOTS}
        cap_response.raise_for_status = MagicMock()
        post_response = MagicMock()
        post_response.raise_for_status = MagicMock()

        with patch("tools.breach_alerts.httpx.get", return_value=cap_response), \
             patch("tools.breach_alerts.httpx.post", return_value=post_response):
            result = mod.check_breach_alerts.invoke({})

        alert = result["alerts"][0]
        assert alert["projection_available"] is True
        assert alert["projected_days_to_breach"] is not None
        assert alert["growth_rate_rows_per_day"] is not None

    def test_projection_unavailable_with_one_snapshot(self):
        """With fewer than two snapshots, projection_available=False."""
        import tools.hana_connection as hconn
        import tools.breach_alerts as mod

        hconn._connection = _make_mock_conn(PARTITION_ROWS_AT_RISK)

        cap_response = MagicMock()
        cap_response.status_code = 200
        cap_response.json.return_value = {"value": [TWO_SNAPSHOTS[0]]}  # only one
        cap_response.raise_for_status = MagicMock()
        post_response = MagicMock()
        post_response.raise_for_status = MagicMock()

        with patch("tools.breach_alerts.httpx.get", return_value=cap_response), \
             patch("tools.breach_alerts.httpx.post", return_value=post_response):
            result = mod.check_breach_alerts.invoke({})

        alert = result["alerts"][0]
        assert alert["projection_available"] is False

    def test_cap_unreachable_does_not_block_result(self):
        """CAP persistence failure is non-blocking — alert result still returned."""
        import httpx
        import tools.hana_connection as hconn
        import tools.breach_alerts as mod

        hconn._connection = _make_mock_conn(PARTITION_ROWS_AT_RISK)

        cap_get_response = MagicMock()
        cap_get_response.status_code = 200
        cap_get_response.json.return_value = {"value": []}
        cap_get_response.raise_for_status = MagicMock()

        with patch("tools.breach_alerts.httpx.get", return_value=cap_get_response), \
             patch("tools.breach_alerts.httpx.post", side_effect=httpx.ConnectError("refused")):
            result = mod.check_breach_alerts.invoke({})

        # alert still returned despite CAP POST failure
        assert result["alert_count"] == 1

    def test_no_connection_returns_error(self):
        """Returns error dict when no active connection."""
        import tools.hana_connection as hconn
        import tools.breach_alerts as mod

        hconn._connection = None
        result = mod.check_breach_alerts.invoke({})
        assert result["status"] == "error"

    def test_m5_achieved_log_emitted(self, caplog):
        """M5.achieved milestone log is emitted."""
        import logging
        import tools.hana_connection as hconn
        import tools.breach_alerts as mod

        hconn._connection = _make_mock_conn(PARTITION_ROWS_AT_RISK)

        cap_response = MagicMock()
        cap_response.status_code = 200
        cap_response.json.return_value = {"value": []}
        cap_response.raise_for_status = MagicMock()
        post_response = MagicMock()
        post_response.raise_for_status = MagicMock()

        with patch("tools.breach_alerts.httpx.get", return_value=cap_response), \
             patch("tools.breach_alerts.httpx.post", return_value=post_response):
            with caplog.at_level(logging.INFO, logger="tools.breach_alerts"):
                mod.check_breach_alerts.invoke({})

        assert any("M5.achieved" in r.message for r in caplog.records)
