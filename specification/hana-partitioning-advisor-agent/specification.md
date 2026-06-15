# Specification: hana-partitioning-advisor-agent

> **Guidelines**: Read [guidelines.md](../guidelines.md) and [guidelines-agent.md](../guidelines-agent.md) before executing ANY tasks below. Follow all constraints described there throughout execution.

## Basic Setup

- [x] Read the project input (`product-requirements-document.md`, `intent.md`)
- [x] Bootstrap agent code in `assets/hana-partitioning-advisor-agent/` using skill `sap-agent-bootstrap` (invoke from inside `assets/hana-partitioning-advisor-agent/`, use copy commands — do NOT create files manually)
- [x] Install dependencies, validate the agent starts and responds at `/.well-known/agent.json`

## Dependencies

- [x] Add `hdbcli` to `requirements.txt` (SAP HANA Python client for all system-view queries)
- [x] Add `httpx` or `aiohttp` to `requirements.txt` for async HTTP calls to the CAP OData service (snapshot persistence only — NOT for HANA or SAP API queries)
- [x] Confirm all dependencies install cleanly in the local Python venv

## Configuration

- [x] Read CAP service base URL from environment variable `CAP_SERVICE_URL` (e.g. `http://localhost:4004`)
- [x] Read SAP Generative AI Hub endpoint and key from standard LiteLLM environment variables (provided at runtime — no `.env` file)
- [x] Define partitioning candidate thresholds as module-level constants configurable via environment variables with documented defaults:
  - `MIN_ROW_COUNT_THRESHOLD` → default `100_000_000` (100M rows)
  - `MIN_SIZE_GB_THRESHOLD` → default `5` (5 GB)
- [x] Define safety ceiling constants as **hardcoded** module-level constants in the policy module (NOT environment variables — intentional to prevent accidental override):
  - `SAFETY_CEILING_ROWS = 1_490_000_000`
  - `SAFETY_CEILING_SIZE_MB = 51_200` (50 GB in MB)

## System Prompt

- [x] Write the agent system prompt in `app/agent.py` `@prompt_section` that instructs the agent to:
  - Always return findings as structured JSON — never prose summaries
  - Never execute DDL statements; always annotate DDL outputs with `"human_review_required": true` and the string `"NOT FOR AUTONOMOUS EXECUTION"`
  - Set result page sizes to a maximum of 100 rows on any query that accepts a limit to prevent context overflow; inform the user when this limit is applied
  - Never hallucinate partition metrics or query patterns — all data must originate from executed HANA system view queries
  - When hdbcli raises `authenticationError`, return a structured error JSON and do NOT retry with modified credentials
  - When a system view query is denied due to insufficient privileges, surface the missing privilege name and the SAP Note recommending the required role
  - If the CAP persistence service is unreachable when writing a snapshot, log the failure and still return the analysis result (persistence failure is non-blocking)

## Tool: connect_to_hana

- [x] Implement `connect_to_hana(host: str, port: int, user: str, password: str) -> dict` as an agent tool in `app/tools/hana_connection.py`
- [x] The tool establishes an `hdbcli` connection to the target HANA instance (read-only intent — no DDL or DML executed)
- [x] On success, query `M_DATABASE` to retrieve HANA version and SID; return structured JSON: `{"status": "connected", "sid": "<SID>", "version": "<version>", "host": "<host>", "port": <port>}`
- [x] On authentication failure, return structured error JSON: `{"status": "error", "error_type": "authentication_error", "reason": "<error_message>", "host": "<host>"}`
- [x] Store the active connection handle in a module-level singleton (thread-safe, reset on each new `connect_to_hana` call)
- [x] Emit milestone logs:
  - Achievement: `M1.achieved: hdbcli connection established to SID={sid} version={version}`
  - Miss: `M1.missed: hdbcli connection failed — reason={error_message} host={host}`

## Tool: scan_partition_candidates

- [x] Implement `scan_partition_candidates(schema_filter: str | None = None) -> dict` as an agent tool in `app/tools/candidate_scan.py`
- [x] Require an active hdbcli connection (fail with structured error if none)
- [x] Query `M_TABLES` for all tables meeting either threshold: `RECORD_COUNT >= MIN_ROW_COUNT_THRESHOLD` OR `TABLE_SIZE / 1073741824.0 >= MIN_SIZE_GB_THRESHOLD`
- [x] For each candidate table, query `M_SQL_PLAN_CACHE` to identify the top recurring equality-filter columns: extract `ACCESSED_TABLE_NAMES`, `ACCESSED_INDEX_NAMES` and parse filter predicate strings to count column frequency; flag as Hash/Range candidate if any column appears in ≥ 10% of plan cache entries for that table
- [x] Apply optional `schema_filter` to scope queries to a specific schema
- [x] Return structured JSON: `{"scan_timestamp": "<ISO8601>", "sid": "<SID>", "candidate_count": <N>, "candidates": [{"schema": "...", "table": "...", "row_count": ..., "size_mb": ..., "filter_columns": [{"column": "...", "frequency_count": ..., "frequency_pct": ...}], "candidacy_score": ..., "candidate_reason": "..."}]}`
- [x] Emit milestone logs:
  - Achievement: `M2.achieved: candidate scan complete — {candidate_count} tables identified on SID={sid}`
  - Miss: `M2.missed: candidate scan did not complete — reason={error_message} SID={sid}`

## Tool: recommend_partition_strategy

- [x] Implement `recommend_partition_strategy(schema: str, table: str) -> dict` as an agent tool in `app/tools/strategy_recommendation.py`
- [x] Implement a **policy module** `app/policy/partitioning_rules.py` encoding the SAP Note strategy selection rules (version-controlled, replaceable without touching `strategy_recommendation.py`):
  - Hash partitioning: dominant filter is equality on a high-cardinality column (SAP Note 2044468)
  - Range partitioning: dominant filter is inequality or date-range on a monotonically growing column (SAP Note 2289491)
  - Round-Robin: no dominant filter pattern; primary goal is parallel load distribution (SAP Note 2044468)
  - Multi-level (Hash + Range): two distinct access patterns coexist on different column sets (SAP Note 2289491)
- [x] The tool applies deterministic policy rules first; then invokes the LLM **only** to generate the human-readable justification string citing actual query patterns observed
- [x] Return structured JSON per candidate
- [x] Emit milestone logs:
  - Achievement: `M3.achieved: strategy recommended — table={schema}.{table} strategy={strategy_type} SID={sid}`
  - Miss: `M3.missed: recommendation not produced — table={schema}.{table} reason={error_message}`

## Tool: detect_skew

- [x] Implement `detect_skew(schema_filter: str | None = None) -> dict` as an agent tool in `app/tools/skew_detection.py`
- [x] Query `M_TABLE_PARTITIONS` and `M_TABLE_PARTITION_STATISTICS` for all partitioned tables
- [x] Flag a table as skewed when the largest partition exceeds 3× the average partition size (by row count OR disk size)
- [x] For each skewed table, generate a DDL rebalancing statement string — never execute it
- [x] Return structured JSON with `skewed_tables`, `partition_metrics`, `ddl_rebalancing`, `human_review_required: true`
- [x] Emit milestone logs M4.achieved / M4.missed

## Tool: check_breach_alerts

- [x] Implement `check_breach_alerts(schema_filter: str | None = None) -> dict` as an agent tool in `app/tools/breach_alerts.py`
- [x] Query `M_TABLE_PARTITIONS` for current row counts and sizes
- [x] For each partition exceeding safety ceilings, classify as at-risk
- [x] Retrieve snapshot history from CAP service and compute growth rate from two most recent snapshots
- [x] If fewer than two snapshots exist, set `"projection_available": false`
- [x] Return structured JSON alert array with `projected_days_to_breach`
- [x] Persist each alert record to CAP service — non-blocking on failure
- [x] Emit milestone logs M5.achieved / M5.missed

## Tool: persist_snapshot

- [x] Implement `persist_snapshot(snapshot_payload: dict) -> dict` as an agent tool in `app/tools/snapshot_persistence.py`
- [x] HTTP POST to CAP OData endpoint `/odata/v4/PartitioningService/Snapshots`
- [x] On success: `{"status": "persisted", "snapshot_id": "<id>"}`
- [x] On failure: log and return `{"status": "persistence_failed", "reason": "..."}`

## Agent Wiring

- [x] Register all six tools in the agent's tool registry in `app/agent_executor.py`
- [x] No external MCP servers — all tools are local Python functions via hdbcli
- [x] `auto_instrument()` called at top of `main.py`
- [x] System prompt explicitly states: never execute DDL, always return structured JSON

## Instrumentation

- [x] M1–M5 milestone structured logs present in all tool files
- [x] `auto_instrument()` called at top of `main.py` before AI framework imports

## Testing

- [x] Install test dependencies: `pip install -r requirements-test.txt`
- [x] `conftest.py` — sets `IBD_TESTING=true`; `add_agent_to_path` fixture adds `app/` to sys.path
- [x] Unit test `tests/test_connect_to_hana.py` — 8 tests passing
- [x] Unit test `tests/test_candidate_scan.py` — 9 tests passing
- [x] Unit test `tests/test_strategy_recommendation.py` — 10 tests passing
- [x] Unit test `tests/test_skew_detection.py` — 5 tests passing
- [x] Unit test `tests/test_breach_alerts.py` — 8 tests passing
- [x] Unit test `tests/test_snapshot_persistence.py` — 5 tests passing
- [x] Integration test `tests/test_integration.py` — 2 tests (LLM mocked)
- [x] Policy tests `tests/test_policy.py` — 8 tests passing
- [x] Agent wiring tests `tests/test_agent_wiring.py` — 7 tests passing
- [x] `pytest tests/` → **59 passed**, coverage ≥ 90% (business code)
- [x] `app/agent.py` has exactly 3 decorated functions (`@agent_model`, `@agent_config`, `@prompt_section`)
- [x] `assets/hana-partitioning-advisor-agent/test_report.json` exists
