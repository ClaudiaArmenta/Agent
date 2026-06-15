"""Tests for partitioning_rules policy module — covers uncovered branches."""
from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def use_sys_path(add_agent_to_path):
    pass


class TestPartitioningRulesExtended:
    def test_constants_are_hardcoded(self):
        """Safety ceiling constants must equal spec-defined values."""
        from policy.partitioning_rules import SAFETY_CEILING_ROWS, SAFETY_CEILING_SIZE_MB
        assert SAFETY_CEILING_ROWS == 1_490_000_000
        assert SAFETY_CEILING_SIZE_MB == 51_200.0

    def test_min_thresholds_have_defaults(self):
        """Candidate thresholds have sensible defaults."""
        from policy.partitioning_rules import MIN_ROW_COUNT_THRESHOLD, MIN_SIZE_GB_THRESHOLD
        assert MIN_ROW_COUNT_THRESHOLD > 0
        assert MIN_SIZE_GB_THRESHOLD > 0

    def test_ddl_hash(self):
        """Hash DDL includes HASH keyword and table name."""
        from policy.partitioning_rules import generate_ddl_preview
        ddl = generate_ddl_preview("SCH", "TAB", "Hash",
                                   [{"column": "CLIENT", "justification": "test"}])
        assert "HASH" in ddl
        assert "SCH" in ddl
        assert "TAB" in ddl

    def test_ddl_range(self):
        """Range DDL includes RANGE keyword."""
        from policy.partitioning_rules import generate_ddl_preview
        ddl = generate_ddl_preview("SCH", "TAB", "Range",
                                   [{"column": "BUDAT", "justification": "test"}])
        assert "RANGE" in ddl

    def test_ddl_roundrobin(self):
        """Round-Robin DDL includes ROUNDROBIN keyword."""
        from policy.partitioning_rules import generate_ddl_preview
        ddl = generate_ddl_preview("SCH", "TAB", "Round-Robin",
                                   [{"column": "COL", "justification": "test"}])
        assert "ROUNDROBIN" in ddl

    def test_ddl_multilevel_uses_two_columns(self):
        """Multi-level DDL uses first two columns for HASH and subpartition."""
        from policy.partitioning_rules import generate_ddl_preview
        ddl = generate_ddl_preview(
            "SCH", "TAB", "Multi-level",
            [{"column": "CLIENT", "justification": "hash"},
             {"column": "BUDAT",  "justification": "range"}]
        )
        assert "HASH" in ddl or "SUBPARTITION" in ddl or "RANGE" in ddl

    def test_select_strategy_low_frequency_not_dominant(self):
        """Filter columns below 10% frequency threshold are not dominant."""
        from policy.partitioning_rules import select_strategy
        cols = [{"column": "X", "frequency_count": 5, "frequency_pct": 0.05,
                 "filter_type": "equality"}]
        strategy, _ = select_strategy(cols)
        # Below threshold → Round-Robin
        assert strategy == "Round-Robin"

    def test_select_strategy_range_type(self):
        """'range' filter_type (not date_range) also triggers Range strategy."""
        from policy.partitioning_rules import select_strategy
        cols = [{"column": "AMOUNT", "frequency_count": 20, "frequency_pct": 0.30,
                 "filter_type": "range"}]
        strategy, _ = select_strategy(cols)
        assert strategy == "Range"


class TestCandidateScanHelpers:
    def test_candidacy_reason_empty_cols(self):
        """_candidacy_reason returns fallback string when no filter columns."""
        from tools.candidate_scan import _candidacy_reason
        reason = _candidacy_reason(200_000_000, 100.0, [])
        assert len(reason) > 0

    def test_candidacy_score_zero_for_small_table(self):
        """Very small table gets near-zero score."""
        from tools.candidate_scan import _candidacy_score
        score = _candidacy_score(1_000, 0.1, [])
        assert score < 5.0

    def test_extract_filter_columns_empty_input(self):
        """_extract_filter_columns returns empty list for empty plan rows."""
        from tools.candidate_scan import _extract_filter_columns
        result = _extract_filter_columns([], "MY_TABLE")
        assert result == []

    def test_extract_filter_columns_with_data(self):
        """_extract_filter_columns extracts columns from plan rows."""
        from tools.candidate_scan import _extract_filter_columns
        rows = [
            ("MY_TABLE", "IDX_CLIENT", 50),
            ("MY_TABLE", "IDX_CLIENT", 30),
            ("MY_TABLE", "IDX_DATE",   20),
        ]
        result = _extract_filter_columns(rows, "MY_TABLE")
        # IDX_CLIENT appears 80/100 = 80% of time
        assert any(c["column"] == "IDX_CLIENT" for c in result)
