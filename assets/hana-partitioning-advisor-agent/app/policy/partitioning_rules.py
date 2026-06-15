"""
Partitioning strategy selection rules.
Version-controlled policy module aligned to SAP Notes 2044468 and 2289491.
Replace this file to update strategy logic without touching tool code.
"""

from __future__ import annotations

import os

# ---------------------------------------------------------------------------
# Safety ceilings — hardcoded intentionally to prevent accidental override
# ---------------------------------------------------------------------------
SAFETY_CEILING_ROWS: int = 1_490_000_000      # 1.49 billion rows
SAFETY_CEILING_SIZE_MB: float = 51_200.0       # 50 GB in MB

# ---------------------------------------------------------------------------
# Candidate thresholds — configurable via env vars
# ---------------------------------------------------------------------------
MIN_ROW_COUNT_THRESHOLD: int = int(os.environ.get("MIN_ROW_COUNT_THRESHOLD", "100000000"))
MIN_SIZE_GB_THRESHOLD: float = float(os.environ.get("MIN_SIZE_GB_THRESHOLD", "5"))

# ---------------------------------------------------------------------------
# Strategy selection rules
# ---------------------------------------------------------------------------

def select_strategy(filter_columns: list[dict]) -> tuple[str, list[str]]:
    """
    Deterministically selects a partitioning strategy based on observed filter columns.

    Rules (SAP Note references):
      - Hash:       dominant filter is equality on a high-cardinality column (SAP Note 2044468)
      - Range:      dominant filter is inequality/date-range on a monotone column (SAP Note 2289491)
      - Round-Robin: no dominant filter pattern; goal is parallel load distribution (SAP Note 2044468)
      - Multi-level: two distinct access patterns coexist on different column sets (SAP Note 2289491)

    Args:
        filter_columns: list of {"column": str, "frequency_count": int, "frequency_pct": float,
                                  "filter_type": str}  # "equality" | "range" | "date_range"

    Returns:
        (strategy_name, sap_note_references)
    """
    if not filter_columns:
        return "Round-Robin", ["2044468 §2.3 — Round-Robin for load distribution"]

    equality_cols = [c for c in filter_columns if c.get("filter_type") == "equality"]
    range_cols    = [c for c in filter_columns if c.get("filter_type") in ("range", "date_range")]

    dominant_equality = [c for c in equality_cols if c.get("frequency_pct", 0) >= 0.10]
    dominant_range    = [c for c in range_cols    if c.get("frequency_pct", 0) >= 0.10]

    if dominant_equality and dominant_range:
        # Two distinct access patterns → Multi-level
        return "Multi-level", [
            "2289491 §3.1 — Multi-level for mixed equality+range patterns",
            "2044468 §2.1 — Hash layer for equality filter",
        ]
    if dominant_equality:
        return "Hash", ["2044468 §2.1 — Hash for high-cardinality equality filter"]
    if dominant_range:
        return "Range", ["2289491 §2.2 — Range for monotone inequality/date filter"]

    return "Round-Robin", ["2044468 §2.3 — Round-Robin; no dominant filter pattern identified"]


def generate_ddl_preview(schema: str, table: str, strategy: str,
                          partition_columns: list[dict]) -> str:
    """Generate a DDL preview string — strictly FOR HUMAN REVIEW, never executed."""
    col_list = ", ".join(c["column"] for c in partition_columns) if partition_columns else "<COLUMN>"

    if strategy == "Hash":
        stmt = f"ALTER TABLE \"{schema}\".\"{table}\" PARTITION BY HASH({col_list}) PARTITIONS AUTO"
    elif strategy == "Range":
        stmt = f"ALTER TABLE \"{schema}\".\"{table}\" PARTITION BY RANGE({col_list})"
    elif strategy == "Multi-level":
        cols = [c["column"] for c in partition_columns]
        hash_col  = cols[0] if len(cols) > 0 else "<HASH_COLUMN>"
        range_col = cols[1] if len(cols) > 1 else "<RANGE_COLUMN>"
        stmt = (
            f"ALTER TABLE \"{schema}\".\"{table}\" "
            f"PARTITION BY HASH({hash_col}) PARTITIONS AUTO "
            f"SUBPARTITION BY RANGE({range_col})"
        )
    else:
        stmt = f"ALTER TABLE \"{schema}\".\"{table}\" PARTITION BY ROUNDROBIN PARTITIONS AUTO"

    return (
        f"{stmt};"
        f" -- FOR HUMAN REVIEW ONLY — NOT FOR AUTONOMOUS EXECUTION"
    )
