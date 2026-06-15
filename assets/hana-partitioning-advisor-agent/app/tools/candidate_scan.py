"""
Tool: scan_partition_candidates
Scans M_TABLES and M_SQL_PLAN_CACHE to identify partition candidates.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Optional

from langchain_core.tools import tool

from policy.partitioning_rules import MIN_ROW_COUNT_THRESHOLD, MIN_SIZE_GB_THRESHOLD
from tools.hana_connection import get_active_connection

logger = logging.getLogger(__name__)

_PLAN_CACHE_FREQUENCY_THRESHOLD = 0.10   # 10% of cached plans must reference the column


@tool
def scan_partition_candidates(schema_filter: Optional[str] = None) -> dict:
    """
    Scan M_TABLES and M_SQL_PLAN_CACHE to identify HANA tables that are
    candidates for partitioning based on row count, size, and filter column frequency.

    Args:
        schema_filter: Optional schema name to restrict the scan.

    Returns:
        {
            "scan_timestamp": "<ISO8601>",
            "sid": "<SID>",
            "candidate_count": N,
            "candidates": [...]
        }
    """
    conn = get_active_connection()
    if conn is None:
        return {"status": "error", "reason": "No active HANA connection. Call connect_to_hana first."}

    try:
        cursor = conn.cursor()

        # Retrieve SID
        cursor.execute("SELECT DATABASE_NAME FROM SYS.M_DATABASE")
        row = cursor.fetchone()
        sid = row[0] if row else "UNKNOWN"

        # Query candidate tables from M_TABLES
        min_size_bytes = MIN_SIZE_GB_THRESHOLD * 1_073_741_824
        schema_clause = f"AND SCHEMA_NAME = '{schema_filter}'" if schema_filter else ""
        tables_sql = f"""
            SELECT SCHEMA_NAME, TABLE_NAME, RECORD_COUNT, TABLE_SIZE
            FROM SYS.M_TABLES
            WHERE IS_COLUMN_TABLE = 'TRUE'
              AND (RECORD_COUNT >= {MIN_ROW_COUNT_THRESHOLD}
                   OR TABLE_SIZE >= {min_size_bytes})
              {schema_clause}
            ORDER BY RECORD_COUNT DESC
            LIMIT 100
        """
        cursor.execute(tables_sql)
        table_rows = cursor.fetchall()

        candidates = []
        for schema, table, record_count, table_size in table_rows:
            size_mb = (table_size or 0) / (1024 * 1024)

            # Query M_SQL_PLAN_CACHE for filter column frequency
            plan_cache_sql = f"""
                SELECT ACCESSED_TABLE_NAMES, ACCESSED_INDEX_NAMES, EXECUTION_COUNT
                FROM SYS.M_SQL_PLAN_CACHE
                WHERE SCHEMA_NAME = '{schema}'
                  AND ACCESSED_TABLE_NAMES LIKE '%{table}%'
                LIMIT 200
            """
            try:
                cursor.execute(plan_cache_sql)
                plan_rows = cursor.fetchall()
            except Exception:
                plan_rows = []

            filter_columns = _extract_filter_columns(plan_rows, table)

            # Compute candidacy score
            score = _candidacy_score(record_count, size_mb, filter_columns)
            reason = _candidacy_reason(record_count, size_mb, filter_columns)

            candidates.append({
                "schema": schema,
                "table": table,
                "row_count": record_count,
                "size_mb": round(size_mb, 2),
                "filter_columns": filter_columns,
                "candidacy_score": score,
                "candidate_reason": reason,
            })

        cursor.close()
        candidate_count = len(candidates)
        logger.info("M2.achieved: candidate scan complete — %d tables identified on SID=%s",
                    candidate_count, sid)
        return {
            "scan_timestamp": datetime.now(timezone.utc).isoformat(),
            "sid": sid,
            "candidate_count": candidate_count,
            "candidates": candidates,
        }

    except Exception as exc:
        sid = "UNKNOWN"
        logger.error("M2.missed: candidate scan did not complete — reason=%s SID=%s", exc, sid)
        return {"status": "error", "reason": str(exc)}


def _extract_filter_columns(plan_rows: list, table: str) -> list[dict]:
    """Parse M_SQL_PLAN_CACHE rows to count filter column frequency."""
    from collections import Counter
    col_counter: Counter = Counter()
    total_executions = 0

    for accessed_tables, accessed_indexes, exec_count in plan_rows:
        count = exec_count or 1
        total_executions += count
        # accessed_indexes often encodes filtered columns as INDEX names
        if accessed_indexes:
            for idx_entry in str(accessed_indexes).split(","):
                idx_entry = idx_entry.strip().strip('"').strip("'")
                if idx_entry and idx_entry != table:
                    col_counter[idx_entry] += count

    if not total_executions:
        return []

    results = []
    for col, cnt in col_counter.most_common(10):
        freq_pct = cnt / total_executions
        if freq_pct >= _PLAN_CACHE_FREQUENCY_THRESHOLD:
            results.append({
                "column": col,
                "frequency_count": cnt,
                "frequency_pct": round(freq_pct, 4),
                "filter_type": "equality",   # default; LLM justification refines this
            })
    return results


def _candidacy_score(row_count: int, size_mb: float, filter_columns: list) -> float:
    """Compute a 0–100 candidacy score."""
    row_score  = min(row_count  / (MIN_ROW_COUNT_THRESHOLD * 10), 1.0) * 50
    size_score = min(size_mb    / (MIN_SIZE_GB_THRESHOLD * 1024 * 10), 1.0) * 30
    col_score  = min(len(filter_columns) / 3.0, 1.0) * 20
    return round(row_score + size_score + col_score, 1)


def _candidacy_reason(row_count: int, size_mb: float, filter_columns: list) -> str:
    reasons = []
    if row_count >= MIN_ROW_COUNT_THRESHOLD:
        reasons.append(f"row count {row_count:,} exceeds {MIN_ROW_COUNT_THRESHOLD:,} threshold")
    if size_mb >= MIN_SIZE_GB_THRESHOLD * 1024:
        reasons.append(f"size {size_mb:.1f} MB exceeds {MIN_SIZE_GB_THRESHOLD} GB threshold")
    if filter_columns:
        top = filter_columns[0]["column"]
        reasons.append(f"recurring filter column '{top}' found in SQL plan cache")
    return "; ".join(reasons) if reasons else "meets size/row threshold"
