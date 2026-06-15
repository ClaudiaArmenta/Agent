"""
Tool: connect_to_hana
Establishes a read-only hdbcli connection to a target SAP HANA instance.
"""
from __future__ import annotations

import logging
from typing import Any

from langchain_core.tools import tool

logger = logging.getLogger(__name__)

# Module-level singleton — reset on each new connect_to_hana call
_connection: Any = None


def get_active_connection() -> Any | None:
    """Return the current active HANA connection handle (may be None)."""
    return _connection


def _set_connection(conn: Any) -> None:
    global _connection
    _connection = conn


@tool
def connect_to_hana(host: str, port: int, user: str, password: str) -> dict:
    """
    Connect to a SAP HANA instance via hdbcli and return connection metadata.

    Args:
        host:     HANA hostname or IP address
        port:     HANA SQL port (e.g. 39015)
        user:     HANA database user
        password: HANA database password

    Returns:
        On success:  {"status": "connected", "sid": "...", "version": "...", "host": "...", "port": ...}
        On failure:  {"status": "error", "error_type": "authentication_error"|"connection_error",
                      "reason": "...", "host": "..."}
    """
    try:
        from hdbcli import dbapi  # type: ignore[import]
    except ImportError:
        logger.error("hdbcli not installed")
        return {"status": "error", "error_type": "dependency_error",
                "reason": "hdbcli not installed", "host": host}

    try:
        conn = dbapi.connect(address=host, port=port, user=user, password=password)
        cursor = conn.cursor()
        cursor.execute("SELECT DATABASE_NAME, VERSION FROM SYS.M_DATABASE")
        row = cursor.fetchone()
        cursor.close()

        sid = row[0] if row else "UNKNOWN"
        version = row[1] if row else "UNKNOWN"
        _set_connection(conn)

        logger.info("M1.achieved: hdbcli connection established to SID=%s version=%s", sid, version)
        return {"status": "connected", "sid": sid, "version": version, "host": host, "port": port}

    except Exception as exc:
        err_msg = str(exc)
        is_auth = "authentication" in err_msg.lower() or "invalid credentials" in err_msg.lower()
        error_type = "authentication_error" if is_auth else "connection_error"
        logger.warning("M1.missed: hdbcli connection failed — reason=%s host=%s", err_msg, host)
        return {"status": "error", "error_type": error_type, "reason": err_msg, "host": host}
