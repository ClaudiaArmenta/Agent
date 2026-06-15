"""Unit tests for persist_snapshot tool."""
from __future__ import annotations

from unittest.mock import MagicMock, patch

import httpx
import pytest


@pytest.fixture(autouse=True)
def use_sys_path(add_agent_to_path):
    pass


VALID_PAYLOAD = {
    "instanceSid": "HDB",
    "tableSchema": "SAPHANADB",
    "tableName": "BKPF",
    "partitionId": 1,
    "rowCount": 500_000_000,
    "sizeMb": 20_480.0,
    "capturedAt": "2026-06-01T12:00:00+00:00",
}


class TestPersistSnapshot:
    def test_success_returns_persisted_status(self):
        """Successful POST returns {"status": "persisted", "snapshot_id": "..."}."""
        import tools.snapshot_persistence as mod

        mock_resp = MagicMock()
        mock_resp.json.return_value = {"ID": "abc-123"}
        mock_resp.raise_for_status = MagicMock()

        with patch("tools.snapshot_persistence.httpx.post", return_value=mock_resp):
            result = mod.persist_snapshot.invoke({"snapshot_payload": VALID_PAYLOAD})

        assert result["status"] == "persisted"
        assert result["snapshot_id"] == "abc-123"

    def test_connect_error_returns_persistence_failed(self):
        """CAP service unreachable → persistence_failed, non-blocking."""
        import tools.snapshot_persistence as mod

        with patch("tools.snapshot_persistence.httpx.post",
                   side_effect=httpx.ConnectError("connection refused")):
            result = mod.persist_snapshot.invoke({"snapshot_payload": VALID_PAYLOAD})

        assert result["status"] == "persistence_failed"
        assert "reason" in result

    def test_http_error_returns_persistence_failed(self):
        """HTTP 500 from CAP → persistence_failed with reason."""
        import tools.snapshot_persistence as mod

        mock_resp = MagicMock()
        mock_resp.status_code = 500
        mock_resp.text = "Internal Server Error"
        mock_resp.raise_for_status.side_effect = httpx.HTTPStatusError(
            "500", request=MagicMock(), response=mock_resp
        )

        with patch("tools.snapshot_persistence.httpx.post", return_value=mock_resp):
            result = mod.persist_snapshot.invoke({"snapshot_payload": VALID_PAYLOAD})

        assert result["status"] == "persistence_failed"
        assert "500" in result["reason"]

    def test_post_called_with_correct_url(self):
        """POST is sent to <CAP_SERVICE_URL>/PartitioningService/Snapshots."""
        import tools.snapshot_persistence as mod

        mock_resp = MagicMock()
        mock_resp.json.return_value = {"ID": "xyz"}
        mock_resp.raise_for_status = MagicMock()

        with patch("tools.snapshot_persistence.httpx.post", return_value=mock_resp) as mock_post:
            mod.persist_snapshot.invoke({"snapshot_payload": VALID_PAYLOAD})

        call_url = mock_post.call_args[0][0]
        assert "/PartitioningService/Snapshots" in call_url

    def test_unknown_id_fallback(self):
        """When CAP response has no ID, snapshot_id defaults to 'unknown'."""
        import tools.snapshot_persistence as mod

        mock_resp = MagicMock()
        mock_resp.json.return_value = {}  # no ID field
        mock_resp.raise_for_status = MagicMock()

        with patch("tools.snapshot_persistence.httpx.post", return_value=mock_resp):
            result = mod.persist_snapshot.invoke({"snapshot_payload": VALID_PAYLOAD})

        assert result["status"] == "persisted"
        assert result["snapshot_id"] == "unknown"
