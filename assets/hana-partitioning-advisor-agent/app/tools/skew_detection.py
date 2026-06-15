"""
Tool: detect_skew
Detects partition skew in M_TABLE_PARTITIONS and generates DDL rebalancing statements.
"""
from __future__ import annotations

import logging
from typing import Optional

from langchain_core.tools import tool

from tools.hana_connection import get_active_connection

logger = logging.getLogger(__name__)

SKEW_RATIO_THRESHOLD = 3.0   # largest partition must exceed 3× average to be skewed


@tool
def detect_skew(schema_filter: Optional[str] = None) -> dict:
    """
    Detect partition skew across all partitioned HANA tables.
    A table is flagged as skewed when its largest partition exceeds 3× the average
    partition size (by row count OR disk size). Generates DDL rebalancing statements
    for human review — never executed autonomously.

    Args:
        schema_filter: Optional schema name to restrict analysis.

    Returns:
        {
            "sid": "...",
            "skewed_table_count": N,
            "skewed_tables": [...]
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
        rows = cursor.fetchall()
        cursor.close()

        # Group by (schema, table)
        from collections import defaultdict
        table_parts: dict[tuple, list] = defaultdict(list)
        for schema, table, part_id, record_count, disk_size in rows:
            table_parts[(schema, table)].append({
                "partition_id": part_id,
                "row_count": record_count or 0,
                "size_mb": round((disk_size or 0) / (1024 * 1024), 2),
            })

        skewed_tables = []
        for (schema, table), partitions in table_parts.items():
            if len(partitions) < 2:
                continue

            row_counts = [p["row_count"] for p in partitions]
            avg_rows = sum(row_counts) / len(row_counts)
            max_rows = max(row_counts)

            size_mbs = [p["size_mb"] for p in partitions]
            avg_size = sum(size_mbs) / len(size_mbs)
            max_size = max(size_mbs)

            is_skewed = (
                (avg_rows > 0 and max_rows > SKEW_RATIO_THRESHOLD * avg_rows) or
                (avg_size > 0 and max_size > SKEW_RATIO_THRESHOLD * avg_size)
            )

            if is_skewed:
                metrics = []
                for p in partitions:
                    dev_pct = round(
                        ((p["row_count"] - avg_rows) / avg_rows * 100) if avg_rows > 0 else 0.0, 1
                    )
                    metrics.append({**p, "deviation_pct": dev_pct})

                ddl = (
                    f'ALTER TABLE "{schema}"."{table}" PARTITION BY ROUNDROBIN PARTITIONS AUTO;'
                    f' -- NOT FOR AUTONOMOUS EXECUTION'
                )
                skewed_tables.append({
                    "schema": schema,
                    "table": table,
                    "partition_metrics": metrics,
                    "ddl_rebalancing": ddl,
                    "human_review_required": True,
                })

        logger.info("M4.achieved: skew analysis complete — %d skewed tables found, DDL produced SID=%s",
                    len(skewed_tables), sid)
        return {
            "sid": sid,
            "skewed_table_count": len(skewed_tables),
            "skewed_tables": skewed_tables,
        }

    except Exception as exc:
        logger.error("M4.missed: skew analysis did not complete — reason=%s SID=%s", exc, "UNKNOWN")
        return {"status": "error", "reason": str(exc)}
