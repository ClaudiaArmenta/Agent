"""
Tool: recommend_partition_strategy
Applies deterministic policy rules and generates LLM justification.
"""
from __future__ import annotations

import logging

from langchain_core.tools import tool

from policy.partitioning_rules import generate_ddl_preview, select_strategy
from tools.hana_connection import get_active_connection

logger = logging.getLogger(__name__)


@tool
def recommend_partition_strategy(table_schema: str, table: str) -> dict:
    """
    Recommend the optimal partitioning strategy for a given HANA table.
    Applies deterministic policy rules (SAP Notes 2044468/2289491) and
    returns a structured recommendation with DDL preview (for human review only).

    Args:
        table_schema: HANA schema name
        table:        HANA table name

    Returns:
        {
            "schema": "...", "table": "...",
            "recommended_strategy": "Hash|Range|Round-Robin|Multi-level",
            "partition_columns": [...],
            "sap_note_references": [...],
            "rationale": "...",
            "ddl_preview": "...",
            "human_review_required": true
        }
    """
    conn = get_active_connection()
    if conn is None:
        return {"status": "error", "reason": "No active HANA connection. Call connect_to_hana first."}

    try:
        cursor = conn.cursor()

        # Get SID for logging
        cursor.execute("SELECT DATABASE_NAME FROM SYS.M_DATABASE")
        row = cursor.fetchone()
        sid = row[0] if row else "UNKNOWN"

        # Query plan cache for this specific table
        plan_sql = f"""
            SELECT ACCESSED_TABLE_NAMES, ACCESSED_INDEX_NAMES, EXECUTION_COUNT
            FROM SYS.M_SQL_PLAN_CACHE
            WHERE SCHEMA_NAME = '{table_schema}'
              AND ACCESSED_TABLE_NAMES LIKE '%{table}%'
            LIMIT 200
        """
        cursor.execute(plan_sql)
        plan_rows = cursor.fetchall()
        cursor.close()

        # Parse filter columns from plan cache
        from tools.candidate_scan import _extract_filter_columns
        filter_columns = _extract_filter_columns(plan_rows, table)

        # Deterministic strategy selection
        strategy, sap_notes = select_strategy(filter_columns)

        # Build partition columns list
        partition_columns = [
            {"column": c["column"], "justification": f"Appears in {c['frequency_pct']*100:.1f}% of cached plans"}
            for c in filter_columns[:2]
        ]
        if not partition_columns:
            partition_columns = [{"column": "<AUTO>",
                                   "justification": "No dominant filter pattern; automatic distribution"}]

        # Generate DDL preview
        ddl = generate_ddl_preview(table_schema, table, strategy, partition_columns)

        # Build rationale
        pattern_desc = (
            f"Top filter column '{filter_columns[0]['column']}' appears in "
            f"{filter_columns[0]['frequency_pct']*100:.1f}% of cached execution plans."
            if filter_columns else
            "No dominant filter pattern identified in SQL Plan Cache."
        )
        rationale = (
            f"Strategy '{strategy}' selected based on query pattern analysis. "
            f"{pattern_desc} "
            f"Aligned to {', '.join(sap_notes[:1])}."
        )

        logger.info("M3.achieved: strategy recommended — table=%s.%s strategy=%s SID=%s",
                    table_schema, table, strategy, sid)
        return {
            "schema": table_schema,
            "table": table,
            "recommended_strategy": strategy,
            "partition_columns": partition_columns,
            "sap_note_references": sap_notes,
            "rationale": rationale,
            "ddl_preview": ddl,
            "human_review_required": True,
        }

    except Exception as exc:
        logger.error("M3.missed: recommendation not produced — table=%s.%s reason=%s",
                     table_schema, table, exc)
        return {"status": "error", "reason": str(exc)}
