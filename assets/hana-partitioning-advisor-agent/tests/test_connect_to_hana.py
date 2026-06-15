"""Unit tests for connect_to_hana tool."""
from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest


@pytest.fixture(autouse=True)
def use_sys_path(add_agent_to_path):
    pass


class TestConnectToHana:
    def test_success_returns_connected_status(self):
        """Successful connection returns structured JSON with sid, version, host, port."""
        mock_conn = MagicMock()
        mock_cursor = MagicMock()
        mock_cursor.fetchone.return_value = ("HDB", "2.00.070.00")
        mock_conn.cursor.return_value = mock_cursor

        mock_dbapi = MagicMock()
        mock_dbapi.connect.return_value = mock_conn

        with patch.dict("sys.modules", {"hdbcli": MagicMock(), "hdbcli.dbapi": mock_dbapi}):
            with patch("tools.hana_connection.dbapi", mock_dbapi, create=True):
                # Import inside patch context
                import importlib
                import tools.hana_connection as mod
                mod._connection = None  # reset singleton

                with patch("hdbcli.dbapi", mock_dbapi, create=True):
                    # Directly invoke the underlying function
                    result = mod.connect_to_hana.invoke(
                        {"host": "hana.test", "port": 39015, "user": "SYSTEM", "password": "pass"}
                    )

        assert result["status"] == "connected"
        assert result["sid"] == "HDB"
        assert result["version"] == "2.00.070.00"
        assert result["host"] == "hana.test"
        assert result["port"] == 39015

    def test_auth_failure_returns_error_json(self):
        """Authentication failure returns structured error JSON without raising."""
        mock_dbapi = MagicMock()
        mock_dbapi.connect.side_effect = Exception("authentication error: invalid credentials")

        with patch.dict("sys.modules", {"hdbcli": MagicMock(), "hdbcli.dbapi": mock_dbapi}):
            import tools.hana_connection as mod
            mod._connection = None

            with patch("hdbcli.dbapi", mock_dbapi, create=True):
                result = mod.connect_to_hana.invoke(
                    {"host": "hana.test", "port": 39015, "user": "BAD_USER", "password": "wrong"}
                )

        assert result["status"] == "error"
        assert result["error_type"] == "authentication_error"
        assert "reason" in result
        assert result["host"] == "hana.test"

    def test_connection_error_returns_connection_error_type(self):
        """Network-level failure returns connection_error type."""
        mock_dbapi = MagicMock()
        mock_dbapi.connect.side_effect = Exception("connection refused")

        with patch.dict("sys.modules", {"hdbcli": MagicMock(), "hdbcli.dbapi": mock_dbapi}):
            import tools.hana_connection as mod
            mod._connection = None

            with patch("hdbcli.dbapi", mock_dbapi, create=True):
                result = mod.connect_to_hana.invoke(
                    {"host": "unreachable.host", "port": 39015, "user": "U", "password": "p"}
                )

        assert result["status"] == "error"
        assert result["error_type"] == "connection_error"

    def test_missing_hdbcli_returns_dependency_error(self):
        """Missing hdbcli package returns dependency_error without crashing."""
        import tools.hana_connection as mod
        mod._connection = None

        with patch.dict("sys.modules", {"hdbcli": None, "hdbcli.dbapi": None}):
            result = mod.connect_to_hana.invoke(
                {"host": "h", "port": 39015, "user": "u", "password": "p"}
            )

        assert result["status"] == "error"
        assert result["error_type"] == "dependency_error"

    def test_m1_achieved_log_emitted(self, caplog):
        """M1.achieved milestone log is emitted on successful connection."""
        import logging
        mock_conn = MagicMock()
        mock_cursor = MagicMock()
        mock_cursor.fetchone.return_value = ("SID001", "2.0")
        mock_conn.cursor.return_value = mock_cursor
        mock_dbapi = MagicMock()
        mock_dbapi.connect.return_value = mock_conn

        with patch.dict("sys.modules", {"hdbcli": MagicMock(), "hdbcli.dbapi": mock_dbapi}):
            import tools.hana_connection as mod
            mod._connection = None

            with patch("hdbcli.dbapi", mock_dbapi, create=True):
                with caplog.at_level(logging.INFO, logger="tools.hana_connection"):
                    mod.connect_to_hana.invoke(
                        {"host": "h", "port": 39015, "user": "u", "password": "p"}
                    )

        assert any("M1.achieved" in r.message for r in caplog.records)
