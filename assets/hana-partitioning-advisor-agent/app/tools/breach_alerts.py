"""
Tool: check_breach_alerts
Checks partitions against safety ceilings and computes time-to-breach projections.
"""
from __future__ import annotations

import logging
import os
from datetime import datetime, timezone
from typing import Optional

import httpx
from langchain_core.tools import tool

from policy.partitioning_rules import SAFETY_CEILING_ROWS, SAFETY_CEILING_SIZE_MB
from tools.hana_connection import get_active_connection

logger = logging.getLogger(__name__)

CAP_SERVICE_URL = os.environ.get("CAP_SERVICE_URL", "http://localhost:4004")


@tool
def check_breach_alerts(schema_filter: Optional[str] = None) -> dict:
    """
    Check all HANA partitions against safety ceilings and compute time-to-breach projections.
    Uses snapshot history from the CAP service to estimate growth rates.

    Args:
        schema_filter: Optional schema name to restrict analysis.

    Returns:
        {
            "sid": "...", "alert_count": N,
            "alerts": [{
                "schema": "...", "table": "...", "partition_id": ...,
                "row_count": ..., "size_mb": ...,
                "pct_of_row_ceiling": ..., "pct_of_size_ceiling": ...,
                "growth_rate_rows_per_day": ...,
                "projected_days_to_breach": ...,
                "projection_available": bool
            }]
        }
    """
    conn = get_active_connection()
    if conn is None:
        return {"status": "error", "reason": "No active HANA connection. Call connect_to_hana first."}

    try:
        cursor = conn.cursor()
        cursor.execute("SELECT DATABASE_NAME FROM SYS.M_DATABASE")
        row = cursor.fetchone()
        sid = row[0] if row else "UNKNOWN"

        schema_clause = f"AND SCHEMA_NAME = '{schema_filter}'" if schema_filter else ""
        parts_sql = f"""
            SELECT SCHEMA_NAME, TABLE_NAME, PART_ID, RECORD_COUNT,
                   ALLOCATED_FIXED_PART_SIZE + ALLOCATED_VARIABLE_PART_SIZE AS DISK_SIZE
            FROM SYS.M_TABLE_PARTITIONS
            WHERE PART_ID > 0
              {schema_clause}
            ORDER BY SCHEMA_NAME, TABLE_NAME, PART_ID
        """
        cursor.execute(parts_sql)
        partition_rows = cursor.fetchall()
        cursor.close()

        alerts = []
        for schema, table, part_id, record_count, disk_size in partition_rows:
            row_count = record_count or 0
            size_mb = (disk_size or 0) / (1024 * 1024)

            pct_rows = row_count / SAFETY_CEILING_ROWS if SAFETY_CEILING_ROWS > 0 else 0.0
            pct_size = size_mb / SAFETY_CEILING_SIZE_MB if SAFETY_CEILING_SIZE_MB > 0 else 0.0

            if pct_rows < 0.50 and pct_size < 0.50:
                continue  # below 50% — not at risk

            # Fetch snapshot history from CAP service
            growth_rate, days_to_breach, projection_available = _compute_projection(
                sid, schema, table, part_id, row_count
            )

            alert = {
                "schema": schema,
                "table": table,
                "partition_id": part_id,
                "row_count": row_count,
                "size_mb": round(size_mb, 2),
                "pct_of_row_ceiling": round(pct_rows, 6),
                "pct_of_size_ceiling": round(pct_size, 6),
                "growth_rate_rows_per_day": growth_rate,
                "projected_days_to_breach": days_to_breach,
                "projection_available": projection_available,
            }
            alerts.append(alert)

            # Persist alert to CAP service (non-blocking)
            _persist_alert(alert, sid)

        logger.info("M5.achieved: alert check complete — %d partitions at risk, projections computed SID=%s",
                    len(alerts), sid)
        return {"sid": sid, "alert_count": len(alerts), "alerts": alerts}

    except Exception as exc:
        logger.error("M5.missed: alert check did not complete — reason=%s SID=%s", exc, "UNKNOWN")
        return {"status": "error", "reason": str(exc)}


def _compute_projection(
    sid: str, schema: str, table: str, part_id: int, current_rows: int
) -> tuple[Optional[float], Optional[float], bool]:
    """Fetch two most recent snapshots from CAP and compute growth rate."""
    try:
        url = (
            f"{CAP_SERVICE_URL}/PartitioningService/Snapshots"
            f"?$filter=instanceSid eq '{sid}' and tableSchema eq '{schema}' "
            f"and tableName eq '{table}' and partitionId eq {part_id}"
            f"&$orderby=capturedAt desc&$top=2"
        )
        resp = httpx.get(url, timeout=5.0)
        resp.raise_for_status()
        snapshots = resp.json().get("value", [])
    except Exception as e:
        logger.warning("Could not fetch snapshots from CAP: %s", e)
        return None, None, False

    if len(snapshots) < 2:
        return None, None, False

    # snapshots[0] is most recent, snapshots[1] is older
    try:
        t0 = datetime.fromisoformat(snapshots[1]["capturedAt"].replace("Z", "+00:00"))
        t1 = datetime.fromisoformat(snapshots[0]["capturedAt"].replace("Z", "+00:00"))
        delta_days = (t1 - t0).total_seconds() / 86400
        if delta_days <= 0:
            return None, None, False

        row_delta = snapshots[0]["rowCount"] - snapshots[1]["rowCount"]
        growth_rate = row_delta / delta_days

        remaining = SAFETY_CEILING_ROWS - current_rows
        if growth_rate <= 0:
            return round(growth_rate, 2), None, True

        days_to_breach = remaining / growth_rate
        return round(growth_rate, 2), round(days_to_breach, 2), True
    except Exception:
        return None, None, False


def _persist_alert(alert: dict, sid: str) -> None:
    """POST alert to CAP service. Non-blocking — logs failure and continues."""
    try:
        payload = {
            "instanceSid": sid,
            "tableSchema": alert["schema"],
            "tableName": alert["table"],
            "partitionId": alert["partition_id"],
            "rowCount": alert["row_count"],
            "sizeMb": alert["size_mb"],
            "pctOfRowCeiling": alert["pct_of_row_ceiling"],
            "pctOfSizeCeiling": alert["pct_of_size_ceiling"],
            "growthRateRowsPerDay": alert.get("growth_rate_rows_per_day"),
            "projectedDaysToBreach": alert.get("projected_days_to_breach"),
            "projectionAvailable": alert["projection_available"],
            "capturedAt": datetime.now(timezone.utc).isoformat(),
        }
        url = f"{CAP_SERVICE_URL}/PartitioningService/Alerts"
        httpx.post(url, json=payload, timeout=5.0)
    except Exception as e:
        logger.warning("persist_alert failed — CAP service unreachable, url=%s error=%s",
                       f"{CAP_SERVICE_URL}/PartitioningService/Alerts", e)
