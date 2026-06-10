# Specification: hana-partitioning-advisor-agent

> **Guidelines**: Read [guidelines.md](../guidelines.md) and [guidelines-agent.md](../guidelines-agent.md) before executing ANY tasks below. Follow all constraints described there throughout execution.

## Basic Setup

- [ ] Read the project input (`product-requirements-document.md`, `intent.md`)
- [ ] Bootstrap agent code in `assets/hana-partitioning-advisor-agent/` using skill `sap-agent-bootstrap` (invoke from inside `assets/hana-partitioning-advisor-agent/`, use copy commands — do NOT create files manually)
- [ ] Install dependencies, validate the agent starts and responds at `/.well-known/agent.json`

## Dependencies

- [ ] Add `hdbcli` to `requirements.txt` (SAP HANA Python client for all system-view queries)
- [ ] Add `httpx` or `aiohttp` to `requirements.txt` for async HTTP calls to the CAP OData service (snapshot persistence only — NOT for HANA or SAP API queries)
- [ ] Confirm all dependencies install cleanly in the local Python venv

## Configuration

- [ ] Read CAP service base URL from environment variable `CAP_SERVICE_URL` (e.g. `http://localhost:4004`)
- [ ] Read SAP Generative AI Hub endpoint and key from standard LiteLLM environment variables (provided at runtime — no `.env` file)
- [ ] Define partitioning candidate thresholds as module-level constants configurable via environment variables with documented defaults:
  - `MIN_ROW_COUNT_THRESHOLD` → default `100_000_000` (100M rows)
  - `MIN_SIZE_GB_THRESHOLD` → default `5` (5 GB)
- [ ] Define safety ceiling constants as **hardcoded** module-level constants in the policy module (NOT environment variables — intentional to prevent accidental override):
  - `SAFETY_CEILING_ROWS = 1_490_000_000`
  - `SAFETY_CEILING_SIZE_MB = 51_200` (50 GB in MB)

## System Prompt

- [ ] Write the agent system prompt in `app/agent.py` `@prompt_section` that instructs the agent to:
  - Always return findings as structured JSON — never prose summaries
  - Never execute DDL statements; always annotate DDL outputs with `"human_review_required": true` and the string `"NOT FOR AUTONOMOUS EXECUTION"`
  - Set result page sizes to a maximum of 100 rows on any query that accepts a limit to prevent context overflow; inform the user when this limit is applied
  - Never hallucinate partition metrics or query patterns — all data must originate from executed HANA system view queries
  - When hdbcli raises `authenticationError`, return a structured error JSON and do NOT retry with modified credentials
  - When a system view query is denied due to insufficient privileges, surface the missing privilege name and the SAP Note recommending the required role
  - If the CAP persistence service is unreachable when writing a snapshot, log the failure and still return the analysis result (persistence failure is non-blocking)

## Tool: connect_to_hana

- [ ] Implement `connect_to_hana(host: str, port: int, user: str, password: str) -> dict` as an agent tool in `app/tools/hana_connection.py`
- [ ] The tool establishes an `hdbcli` connection to the target HANA instance (read-only intent — no DDL or DML executed)
- [ ] On success, query `M_DATABASE` to retrieve HANA version and SID; return structured JSON: `{"status": "connected", "sid": "<SID>", "version": "<version>", "host": "<host>", "port": <port>}`
- [ ] On authentication failure, return structured error JSON: `{"status": "error", "error_type": "authentication_error", "reason": "<error_message>", "host": "<host>"}`
- [ ] Store the active connection handle in a module-level singleton (thread-safe, reset on each new `connect_to_hana` call)
- [ ] Emit milestone logs:
  - Achievement: `M1.achieved: hdbcli connection established to SID={sid} version={version}`
  - Miss: `M1.missed: hdbcli connection failed — reason={error_message} host={host}`

## Tool: scan_partition_candidates

- [ ] Implement `scan_partition_candidates(schema_filter: str | None = None) -> dict` as an agent tool in `app/tools/candidate_scan.py`
- [ ] Require an active hdbcli connection (fail with structured error if none)
- [ ] Query `M_TABLES` for all tables meeting either threshold: `RECORD_COUNT >= MIN_ROW_COUNT_THRESHOLD` OR `TABLE_SIZE / 1073741824.0 >= MIN_SIZE_GB_THRESHOLD`
- [ ] For each candidate table, query `M_SQL_PLAN_CACHE` to identify the top recurring equality-filter columns: extract `ACCESSED_TABLE_NAMES`, `ACCESSED_INDEX_NAMES` and parse filter predicate strings to count column frequency; flag as Hash/Range candidate if any column appears in ≥ 10% of plan cache entries for that table
- [ ] Apply optional `schema_filter` to scope queries to a specific schema
- [ ] Return structured JSON: `{"scan_timestamp": "<ISO8601>", "sid": "<SID>", "candidate_count": <N>, "candidates": [{"schema": "...", "table": "...", "row_count": ..., "size_mb": ..., "filter_columns": [{"column": "...", "frequency_count": ..., "frequency_pct": ...}], "candidacy_score": ..., "candidate_reason": "..."}]}`
- [ ] Emit milestone logs:
  - Achievement: `M2.achieved: candidate scan complete — {candidate_count} tables identified on SID={sid}`
  - Miss: `M2.missed: candidate scan did not complete — reason={error_message} SID={sid}`

## Tool: recommend_partition_strategy

- [ ] Implement `recommend_partition_strategy(schema: str, table: str) -> dict` as an agent tool in `app/tools/strategy_recommendation.py`
- [ ] Implement a **policy module** `app/policy/partitioning_rules.py` encoding the SAP Note strategy selection rules (version-controlled, replaceable without touching `strategy_recommendation.py`):
  - Hash partitioning: dominant filter is equality on a high-cardinality column (SAP Note 2044468)
  - Range partitioning: dominant filter is inequality or date-range on a monotonically growing column (SAP Note 2289491)
  - Round-Robin: no dominant filter pattern; primary goal is parallel load distribution (SAP Note 2044468)
  - Multi-level (Hash + Range): two distinct access patterns coexist on different column sets (SAP Note 2289491)
- [ ] The tool applies deterministic policy rules first; then invokes the LLM **only** to generate the human-readable justification string citing actual query patterns observed
- [ ] Return structured JSON per candidate:
  ```json
  {
    "schema": "...", "table": "...",
    "recommended_strategy": "Hash|Range|Round-Robin|Multi-level",
    "partition_columns": [{"column": "...", "justification": "..."}],
    "sap_note_references": ["2044468 §...", "2289491 §..."],
    "rationale": "<LLM-generated, grounded in observed metrics>",
    "ddl_preview": "ALTER TABLE ... PARTITION BY ... -- FOR HUMAN REVIEW ONLY — DO NOT EXECUTE DIRECTLY",
    "human_review_required": true
  }
  ```
- [ ] Emit milestone logs:
  - Achievement: `M3.achieved: strategy recommended — table={schema}.{table} strategy={strategy_type} SID={sid}`
  - Miss: `M3.missed: recommendation not produced — table={schema}.{table} reason={error_message}`

## Tool: detect_skew

- [ ] Implement `detect_skew(schema_filter: str | None = None) -> dict` as an agent tool in `app/tools/skew_detection.py`
- [ ] Query `M_TABLE_PARTITIONS` and `M_TABLE_PARTITION_STATISTICS` for all partitioned tables (apply optional `schema_filter`)
- [ ] Flag a table as skewed when the largest partition exceeds 3× the average partition size (by row count OR disk size)
- [ ] For each skewed table, generate a DDL rebalancing statement string (ALTER TABLE … PARTITION BY … or equivalent redistribution DDL) — never execute it
- [ ] Return structured JSON:
  ```json
  {
    "sid": "...", "skewed_table_count": <N>,
    "skewed_tables": [{
      "schema": "...", "table": "...",
      "partition_metrics": [{"partition_id": ..., "row_count": ..., "size_mb": ..., "deviation_pct": ...}],
      "ddl_rebalancing": "ALTER TABLE ... -- NOT FOR AUTONOMOUS EXECUTION",
      "human_review_required": true
    }]
  }
  ```
- [ ] Emit milestone logs:
  - Achievement: `M4.achieved: skew analysis complete — {skewed_count} skewed tables found, DDL produced SID={sid}`
  - Miss: `M4.missed: skew analysis did not complete — reason={error_message} SID={sid}`

## Tool: check_breach_alerts

- [ ] Implement `check_breach_alerts(schema_filter: str | None = None) -> dict` as an agent tool in `app/tools/breach_alerts.py`
- [ ] Query `M_TABLE_PARTITIONS` for current row counts and sizes; apply optional `schema_filter`
- [ ] For each partition exceeding safety ceilings (`SAFETY_CEILING_ROWS` or `SAFETY_CEILING_SIZE_MB`), classify as at-risk
- [ ] Retrieve snapshot history from the CAP service via HTTP GET to `/odata/v4/PartitioningService/Snapshots?$filter=...` and compute growth rate (rows/day) from the two most recent snapshots for each partition
- [ ] If fewer than two snapshots exist, set `"projection_available": false` and return current utilization only
- [ ] Return structured JSON alert array:
  ```json
  {
    "sid": "...", "alert_count": <N>,
    "alerts": [{
      "schema": "...", "table": "...", "partition_id": ...,
      "row_count": ..., "size_mb": ...,
      "pct_of_row_ceiling": ..., "pct_of_size_ceiling": ...,
      "growth_rate_rows_per_day": ...,
      "projected_days_to_breach": ...,
      "projection_available": true|false
    }]
  }
  ```
- [ ] Persist each alert record to the CAP service via HTTP POST to `/odata/v4/PartitioningService/Alerts`; if the CAP service is unreachable, log the failure and continue — do NOT block the response
- [ ] Emit milestone logs:
  - Achievement: `M5.achieved: alert check complete — {alert_count} partitions at risk, projections computed SID={sid}`
  - Miss: `M5.missed: alert check did not complete — reason={error_message} SID={sid}`

## Tool: persist_snapshot

- [ ] Implement `persist_snapshot(snapshot_payload: dict) -> dict` as an agent tool in `app/tools/snapshot_persistence.py`
- [ ] The tool sends an HTTP POST to the CAP OData service endpoint `/odata/v4/PartitioningService/Snapshots` with the snapshot payload
- [ ] Snapshot payload schema: `{"instanceSid": "...", "tableSchema": "...", "tableName": "...", "partitionId": ..., "rowCount": ..., "sizeMb": ..., "capturedAt": "<ISO8601>"}`
- [ ] On success, return `{"status": "persisted", "snapshot_id": "<id>"}`
- [ ] On CAP service unreachable, log: `persist_snapshot failed — CAP service unreachable, url={url}` and return `{"status": "persistence_failed", "reason": "..."}`
- [ ] This tool is automatically called after each `scan_partition_candidates` and `check_breach_alerts` execution with the current partition metrics

## Agent Wiring

- [ ] Register all six tools (`connect_to_hana`, `scan_partition_candidates`, `recommend_partition_strategy`, `detect_skew`, `check_breach_alerts`, `persist_snapshot`) in the agent's tool registry in `app/agent.py`
- [ ] Since there are no external MCP servers for this agent (all tools are local Python functions querying HANA directly via hdbcli), there is NO `mcp_tools.py` MCP wiring step — skip Path A and Path B from the MCP guidelines
- [ ] Verify `auto_instrument()` is called at the top of `main.py` before any AI framework imports
- [ ] Ensure the agent system prompt explicitly states it never executes DDL and always returns structured JSON

## Instrumentation

- [ ] Implement business step instrumentation for all five milestones (M1–M5) with structured logging and OpenTelemetry custom spans:
  - `M1: hana-instance-connected`
  - `M2: candidate-table-analysis-complete`
  - `M3: partitioning-strategy-recommended`
  - `M4: skew-detection-ddl-produced`
  - `M5: pre-breach-alert-issued`
- [ ] Extract all business logic from `stream()` into `_run_agent()` helper — instrument `_run_agent()` with spans; NEVER wrap `yield` inside `with tracer.start_as_current_span(...)`
- [ ] Verify `auto_instrument()` is called at the top of `main.py` before any AI framework imports

## Testing

- [ ] Install test dependencies: `pip install -r requirements-test.txt` from `assets/hana-partitioning-advisor-agent/`
- [ ] Set up `conftest.py` — sets `IBD_TESTING=true` only; mock `hdbcli` connections to return deterministic fixture data; mock HTTP calls to CAP service for snapshot persistence; mock LLM (`ChatLiteLLM`) to return canned recommendation justification strings
- [ ] Write unit test for `connect_to_hana` — mock hdbcli, assert success JSON and M1 milestone log; run immediately
- [ ] Write unit test for `scan_partition_candidates` — mock M_TABLES and M_SQL_PLAN_CACHE results, assert candidate JSON structure and candidacy scoring; run immediately
- [ ] Write unit test for `recommend_partition_strategy` — mock system-view results and LLM response, assert strategy type, SAP Note references, DDL preview contains `"FOR HUMAN REVIEW ONLY"`, and `"human_review_required": true`; run immediately
- [ ] Write unit test for `detect_skew` — mock M_TABLE_PARTITIONS data with a known skewed table (largest partition 4× average), assert skew detection and DDL generation; run immediately
- [ ] Write unit test for `check_breach_alerts` — mock M_TABLE_PARTITIONS with a partition at 95% of `SAFETY_CEILING_ROWS`, mock two CAP snapshot records for growth rate; assert alert JSON and `projected_days_to_breach`; run immediately
- [ ] Write unit test for `persist_snapshot` — mock HTTP POST to CAP service, assert success response; mock connection failure, assert non-blocking error response; run immediately
- [ ] Write one integration test in `tests/test_integration.py` — invoke the agent's `invoke` function with a natural language prompt like "Scan for partitioning candidates and check for breach alerts on the connected HANA instance"; mock hdbcli and CAP HTTP calls; assert the agent calls the relevant tools and returns structured JSON; LLM must be mocked
- [ ] Run `pytest` from `assets/hana-partitioning-advisor-agent/` — fix failures; ensure coverage ≥ 70%
- [ ] Verify `assets/hana-partitioning-advisor-agent/app/agent.py` has exactly 3 decorated functions: run `grep -c "^@agent_model\|^@agent_config\|^@prompt_section" assets/hana-partitioning-advisor-agent/app/agent.py` — must return `3`
- [ ] Run `pytest` again (no args) from `assets/hana-partitioning-advisor-agent/` to generate final `test_report.json`
- [ ] Verify `assets/hana-partitioning-advisor-agent/test_report.json` exists
