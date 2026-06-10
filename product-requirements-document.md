# Product Requirements Document (PRD)

**Title:** HANA Partitioning Advisor — AI Agent & Dashboard  
**Date:** 2026-06-10  
**Owner:** Platform Engineering / HANA DBA Team  
**Solution Category:** AI Agent, BTP Extension

---

## Product Purpose & Value Proposition

**Elevator Pitch:**  
HANA DBAs and platform engineers today make partitioning decisions reactively — after performance degradation or partition overflow. This solution provides an AI agent that queries HANA system views and SQL Plan Cache to proactively detect, recommend, and govern table partitioning strategies before problems occur.

**Business Need:**  
No SAP standard tooling provides automated, query-pattern-aware partitioning intelligence at the HANA system catalog level. Administrators must manually inspect M_TABLES, interpret SQL Plan Cache data, cross-reference SAP Notes 2044468 and 2289491, and assess growth trends — a time-intensive process prone to inconsistency and human error. Partition overflow incidents (hitting the 2-billion-row hard limit) can cause system downtime and are entirely preventable with early detection.

**Expected Value:**

- Eliminate reactive partition overflow incidents through pre-breach alerting at 1.49B rows / 50 GB ceiling.
- Reduce time-to-recommendation for partitioning strategy decisions from hours/days to seconds.
- Produce consistent, SAP-Note-aligned DDL rebalancing statements for human review, replacing ad-hoc scripting.
- Provide an auditable history of findings, alerts, and recommendations accessible via the dashboard.

**Product Objectives (Prioritized):**

1. Detect partitioning candidates reliably from SQL Plan Cache and table size metrics with zero false negatives on tables exceeding defined thresholds.
2. Issue pre-breach alerts with time-to-breach projections before any partition reaches 1.49B rows or 50 GB.
3. Deliver structured JSON recommendations aligned to SAP Notes 2044468 and 2289491 for all four strategy types.
4. Surface findings history, active alerts, and connection registry through the CAP + React dashboard.

---

## User Profiles & Personas

### Primary Persona: Alex — HANA Database Administrator

Alex is a 34-year-old senior DBA responsible for the performance and stability of 3–6 SAP HANA instances across development, QA, and production landscapes. He spends significant time each week manually running ad-hoc SQL against system views to detect growing tables and assess partition health. He knows the SAP Notes for partitioning but struggles to apply them consistently across all instances. He has been caught off-guard twice by partition-related incidents and is committed to preventing recurrence. Alex is highly technical, comfortable with SQL and Python, and wants findings in structured, scriptable formats — not prose reports.

### Secondary Persona: Maria — SAP BTP Platform Engineer

Maria is a 29-year-old BTP operator who manages infrastructure health across the platform layer. She owns the dashboard configuration and connection registry for HANA instances and acts as the first escalation point for platform-level alerts. She is less familiar with HANA internals but needs clear visualizations of which instances have active alerts, which partitions are approaching limits, and what DDL actions have been proposed. She values at-a-glance dashboards over raw data.

### Other User Types

- **IT Governance / Architecture Manager**: Consumes the findings history and trend data to track platform health over time and report on governance metrics.
- **SAP BTP Operator**: Manages deployment and credentials for the agent and dashboard on BTP.

---

## Goals and Non-Goals

### Goals (In Scope)

- Connect to target SAP HANA Cloud and Platform instances via hdbcli and query system catalog views.
- Detect candidate tables for partitioning based on row count, physical size, and recurring filter columns from M_SQL_PLAN_CACHE.
- Recommend Hash, Range, Round-Robin, and Multi-level partitioning strategies with query-pattern justification aligned to SAP Notes 2044468 and 2289491.
- Detect partition skew (significant size disparity across partitions) and generate human-review-only DDL rebalancing ALTER TABLE statements.
- Alert before any partition reaches the safety ceiling of 1.49B rows or 50 GB, with time-to-breach projections derived from real partition growth history snapshots.
- Deliver all agent findings exclusively as structured JSON through the A2A conversational interface.
- Persist findings, snapshots, and alert history in a CAP Node.js service backed by @cap-js/sqlite in all profiles.
- Provide a React + SAP UI5 Web Components dashboard for connection registry, findings history, active alerts, and time-to-breach trend visualization.

### Non-Goals (Out of Scope)

- Autonomous execution of any DDL statement — the agent generates DDL for human review only.
- Email, webhook, SMS, or PDF-based notification delivery.
- CLI tooling or batch scripts as primary interfaces.
- HDI deployer jobs, hdi-container bindings, or HANA service bindings for the dashboard persistence layer.
- Integration with SAP Analytics Cloud or SAP LeanIX.
- Coverage of SAP ASE, MaxDB, or non-HANA database platforms.
- Automated scheduling or cron-based agent triggers — all analysis is user-initiated via the conversational interface.

---

## Requirements

### Must-Have Requirements

---

**R-01**: HANA Instance Connection Management

- **Problem to Solve**: DBAs manage multiple HANA instances and need a reliable way to register, switch between, and validate connections without hard-coding credentials.
- **User Story**: As Alex (DBA), I need to register and select a target HANA instance so that the agent operates against the correct system without credential exposure.
- **Acceptance Criteria**:
  - Given a valid HANA hostname, port, user, and password, when I ask the agent to connect, then it establishes an hdbcli connection and confirms the HANA version and SID in the response JSON.
  - Given an invalid credential, when I attempt to connect, then the agent returns a structured error JSON with the failure reason.
  - Given a registered connection in the dashboard, when I select it from the connection registry, then the agent uses those credentials for subsequent analysis requests.
- **Maps to Objective**: Objective 1 — reliable candidate detection requires a stable, validated connection.
- **Priority Rank**: 1

---

**R-02**: Partitioning Candidate Detection

- **Problem to Solve**: Identifying which tables genuinely need partitioning requires cross-referencing multiple system views; DBAs cannot do this consistently at scale.
- **User Story**: As Alex (DBA), I need the agent to scan the connected HANA instance and return a prioritized list of candidate tables for partitioning so that I can focus review time on tables that matter.
- **Acceptance Criteria**:
  - Given a connected HANA instance, when I request a candidate scan, then the agent returns a structured JSON array of tables with: schema, table name, row count, physical size (MB), top recurring filter columns from M_SQL_PLAN_CACHE (column name + frequency count), and a candidacy score.
  - Tables with row count ≥ 100M rows OR physical size ≥ 5 GB are always included in the candidate list.
  - Tables with recurring equality-filter columns appearing in ≥ 10% of plan cache entries for that table are flagged as Hash/Range candidates.
  - The response includes the timestamp of the scan and the HANA SID.
- **Maps to Objective**: Objective 1.
- **Priority Rank**: 2

---

**R-03**: Partitioning Strategy Recommendation

- **Problem to Solve**: Choosing the wrong partitioning strategy degrades rather than improves performance; recommendations must be grounded in actual query patterns and SAP guidance.
- **User Story**: As Alex (DBA), I need the agent to recommend a specific partitioning strategy (Hash, Range, Round-Robin, or Multi-level) for each candidate table with justification, so that I can apply the right strategy with confidence.
- **Acceptance Criteria**:
  - Given a candidate table, when I request a recommendation, then the agent returns a structured JSON object containing: recommended strategy type, candidate partition column(s) with justification, the specific SAP Note clause(s) supporting the recommendation (2044468 or 2289491), a human-readable rationale string citing the actual query patterns observed, and an optional DDL preview (CREATE TABLE or ALTER TABLE … PARTITION BY).
  - Hash partitioning is recommended when the dominant filter pattern is equality on a high-cardinality column.
  - Range partitioning is recommended when dominant filters are inequality or date-range predicates on a monotonically growing column.
  - Round-Robin is recommended for tables without dominant filter patterns and where parallel load distribution is the primary goal.
  - Multi-level (e.g., Hash + Range) is recommended when two distinct access patterns coexist on different column sets.
  - The DDL preview in the recommendation is annotated as "FOR HUMAN REVIEW ONLY — DO NOT EXECUTE DIRECTLY".
- **Maps to Objective**: Objective 3.
- **Priority Rank**: 3

---

**R-04**: Partition Skew Detection and DDL Rebalancing

- **Problem to Solve**: After partitioning, uneven data distribution (skew) degrades query parallelism and can cause individual partitions to breach row limits prematurely.
- **User Story**: As Alex (DBA), I need the agent to identify partitioned tables with significant skew and provide DDL rebalancing statements so that I can assess and apply corrections after human review.
- **Acceptance Criteria**:
  - Given a connected instance, when I request a skew analysis, then the agent queries M_TABLE_PARTITIONS and returns a JSON array of tables where the largest partition exceeds 3× the average partition size (row count or disk size).
  - For each skewed table, the agent produces a DDL rebalancing statement (ALTER TABLE … PARTITION BY … or equivalent redistribution DDL) as a string field in the response.
  - Each DDL statement is wrapped with a `"human_review_required": true` flag and the annotation "NOT FOR AUTONOMOUS EXECUTION".
  - The response includes per-partition metrics: partition ID, row count, size (MB), and deviation percentage from the mean.
- **Maps to Objective**: Objective 3.
- **Priority Rank**: 4

---

**R-05**: Pre-Breach Alert with Time-to-Breach Projection

- **Problem to Solve**: Partition overflow at the 2-billion-row hard limit causes system-level errors; administrators have no automated early warning calibrated to actual growth velocity.
- **User Story**: As Alex (DBA), I need the agent to alert me when any partition is approaching the safety ceiling of 1.49B rows or 50 GB, with a projected time-to-breach, so that I can plan and execute remediation before an incident.
- **Acceptance Criteria**:
  - Given periodic partition row-count snapshots stored in the SQLite persistence layer, when I request an alert check (or the agent proactively surfaces alerts during any analysis session), then the agent returns a JSON array of at-risk partitions.
  - Each alert record includes: table schema, table name, partition ID, current row count, current size (MB), percentage of the 1.49B safety ceiling, growth rate (rows/day derived from snapshot history), and projected days-to-breach.
  - If fewer than two snapshots exist for a partition, the agent notes that a projection cannot yet be computed and returns current utilization only.
  - The safety ceiling thresholds are 1,490,000,000 rows OR 50 GB, whichever is reached first.
  - Alert records are persisted to the SQLite store with a timestamp for dashboard retrieval.
- **Maps to Objective**: Objective 2.
- **Priority Rank**: 1 (highest — prevents system downtime)

---

**R-06**: Snapshot Persistence for Growth Tracking

- **Problem to Solve**: Time-to-breach projections require a historical baseline of partition row counts; without periodic snapshots, growth rate cannot be computed.
- **User Story**: As Alex (DBA), I need the agent to persist partition row-count snapshots to the CAP SQLite store each time an analysis is run so that future breach projections become progressively more accurate.
- **Acceptance Criteria**:
  - Given a completed analysis session, when the agent reads partition metrics, then it writes a snapshot record to the CAP service (schema: instance SID, table schema, table name, partition ID, row count, size MB, captured-at timestamp).
  - The CAP service accepts snapshot writes from the agent via its REST/OData API.
  - Snapshots are retained indefinitely (no automatic purge in this release).
- **Maps to Objective**: Objective 2.
- **Priority Rank**: 2

---

**R-07**: CAP + React Dashboard — Connection Registry

- **Problem to Solve**: Maria (BTP Operator) and Alex need a central registry to manage multiple HANA instance connections without modifying agent configuration files.
- **User Story**: As Maria (BTP Operator), I need to register, edit, and deactivate HANA instance connections through the dashboard so that DBAs can select the right target without handling raw credentials.
- **Acceptance Criteria**:
  - The dashboard presents a connection registry list view with columns: alias, host, port, user (masked), status (active/inactive), last connected timestamp.
  - A "New Connection" form accepts alias, host, port, username, and password (stored as an encrypted field in the SQLite store).
  - Connections can be deactivated (soft-delete) without deletion.
  - The CAP service exposes connection CRUD via OData and enforces that passwords are never returned in GET responses.
- **Maps to Objective**: Objective 4.
- **Priority Rank**: 5

---

**R-08**: CAP + React Dashboard — Findings History and Alert Viewer

- **Problem to Solve**: Findings from agent sessions are transient in the chat interface; governance stakeholders need a persistent, browsable history.
- **User Story**: As Maria and an IT Governance Manager, I need a dashboard view showing historical analysis findings, active alerts, and time-to-breach trends so that I can track platform health over time.
- **Acceptance Criteria**:
  - The dashboard displays a findings history list (session timestamp, HANA SID, finding type: candidate/recommendation/skew/alert, table name).
  - Clicking a finding record expands the full structured JSON payload as returned by the agent.
  - An "Active Alerts" panel shows all partitions currently above the safety ceiling threshold, sorted by days-to-breach ascending.
  - A time-to-breach trend chart displays partition utilization percentage over time (line chart) for any selected partition, built from the snapshot history.
  - All dashboard persistence uses @cap-js/sqlite in every profile (dev, QA, prod) — no HDI deployer, no hdi-container, no HANA service binding.
- **Maps to Objective**: Objective 4.
- **Priority Rank**: 6

---

### High-Want Requirements

**R-09**: Multi-Instance Batch Scan

- **Problem to Solve**: Alex manages several instances and wants a summary scan across all registered connections in one request.
- **User Story**: As Alex, I need to request a scan across all active registered connections so that I receive a consolidated alert and candidate report without issuing separate requests per instance.
- **Priority Rank**: 1

**R-10**: Recommendation Explanation Depth Toggle

- **Problem to Solve**: Different audiences need different levels of detail — a DBA wants full technical justification; a governance manager wants a one-line summary.
- **User Story**: As a user, I need to specify a verbosity level (concise | detailed) for recommendations so that outputs are appropriate to my current context.
- **Priority Rank**: 2

---

## Solution Architecture

**Architecture Overview:**  
Two independently deployable assets on SAP BTP. The Python AI Agent runs as a Cloud Foundry application (or container) exposing an A2A-compatible conversational endpoint. It connects to target HANA instances via hdbcli at request time. The CAP Node.js service (Asset 2) provides OData endpoints consumed by the React frontend and by the agent for snapshot persistence. Both assets use only SAP BTP standard services; the CAP service uses @cap-js/sqlite for persistence in all profiles.

**Key Components:**

- **HANA Partitioning Advisor Agent (Python, A2A)**: Core reasoning engine. Establishes hdbcli connections, executes system-view queries, applies partitioning logic (SAP Notes 2044468/2289491), formats structured JSON responses.
- **hdbcli connector**: Low-level HANA Python client used for all system view queries. Read-only access to target instances.
- **CAP Node.js Service**: OData V4 service providing entities: Connections, Snapshots, Findings, Alerts. Backed by @cap-js/sqlite.
- **React + SAP UI5 Web Components Frontend**: SPA served from Cloud Foundry static buildpack. Consumes the CAP OData service. Provides connection registry, findings history, alert viewer, and trend charts.
- **SQLite Database (via @cap-js/sqlite)**: Single-file persistence for all CAP entities across all deployment profiles. No HANA binding required.

**Integration Points:**

- Agent → HANA instances: hdbcli TCP/TLS connection; read-only; on-demand per analysis request.
- Agent → CAP service: HTTP POST to OData endpoints to persist snapshots, findings, and alerts after each analysis.
- React frontend → CAP service: OData V4 read operations for all dashboard views.

**Deployment Environments:**

- Development: Local CAP with SQLite (cds watch), agent in local Python venv.
- Production (BTP CF): CAP service deployed as CF app; React served as CF static app; agent deployed as CF Python app.

---

### Agent Extensibility & Instrumentation

**Agent Extensibility:**  
The agent is designed with a modular tool registry. Each analytical capability (candidate detection, strategy recommendation, skew detection, alert check) is implemented as a discrete tool function registered with the A2A framework. New tool functions can be added without modifying the orchestration layer. The system prompt and tool schema are version-controlled and externalized from the agent runtime to support future capability extensions.

Extension points:
- **Tool registry**: New HANA analysis tools can be added by implementing the tool interface and registering with the agent manifest.
- **Strategy ruleset**: The partitioning recommendation rules (aligned to SAP Notes) are encoded in a separate, replaceable policy module — enabling rule updates when SAP Notes are revised without agent redeployment.
- **Persistence adapter**: The CAP snapshot writer is abstracted behind an interface; future persistence targets (e.g., HANA Cloud itself) can be swapped in.

**Business Step Instrumentation:**  
All five business milestones emit structured log statements. Log format: `[MILESTONE_ID].[achieved|missed]: <description>`. These logs are written at INFO level to the agent's structured log stream and are observable via SAP BTP application logging.

---

### Automation & Agent Behaviour

**Automation Level:** Autonomous agent (tool-calling, multi-step reasoning)

**Actions the system performs without human approval:**

- Querying HANA system views (M_TABLES, M_TABLE_PARTITIONS, M_TABLE_PARTITION_STATISTICS, M_SQL_PLAN_CACHE) — read-only.
- Writing snapshot, finding, and alert records to the CAP SQLite persistence layer.
- Computing growth rates and time-to-breach projections.
- Generating DDL rebalancing statements as string values in the JSON response.

**Actions that require human review or approval:**

- Any DDL statement generated by the agent (CREATE TABLE … PARTITION BY, ALTER TABLE … PARTITION BY) — always annotated `"human_review_required": true` and never executed by the agent.
- Connection credential registration (performed by the user through the dashboard).

**Model or engine used:** LLM via SAP Generative AI Hub (GPT-4o or equivalent) for natural-language reasoning and tool orchestration; deterministic Python functions for all system-view queries and metric computations.

**Knowledge & data sources accessed:**

- M_TABLES: table row count, physical size, schema, table type.
- M_TABLE_PARTITIONS: partition-level row counts, sizes, partition type.
- M_TABLE_PARTITION_STATISTICS: partition statistics for skew computation.
- M_SQL_PLAN_CACHE: filter column frequency per table, query execution counts.
- M_CS_TABLES / M_RS_TABLES: column store / row store classification.
- SQLite (via CAP): historical snapshots for growth rate computation.

**Tools or connectors invoked:**

- `connect_to_hana(host, port, user, password)` — establishes hdbcli connection; read-only side effect on target instance.
- `scan_partition_candidates(schema_filter?)` — queries M_TABLES, M_SQL_PLAN_CACHE; read-only.
- `recommend_partition_strategy(schema, table)` — deterministic rule engine + LLM justification; read-only.
- `detect_skew(schema_filter?)` — queries M_TABLE_PARTITIONS, M_TABLE_PARTITION_STATISTICS; read-only.
- `check_breach_alerts(schema_filter?)` — queries M_TABLE_PARTITIONS, reads snapshots from CAP; writes alert records to CAP.
- `persist_snapshot(snapshot_payload)` — HTTP POST to CAP OData; write to SQLite.

**Guardrails & fail-safes:**

- The agent MUST NOT execute any DDL statement. DDL appears only as a string field in the JSON response, never as an executed hdbcli command.
- No SMTP, webhook, HTTP callback, or file export is ever invoked by the agent.
- If hdbcli raises an authentication error, the agent returns a structured error JSON and does not retry with modified credentials.
- If a query against a system view is denied due to insufficient privileges, the agent surfaces the missing privilege name and the SAP Note recommending the required role.
- All LLM-generated justification text is accompanied by the deterministic metric data that produced it — the agent never returns a recommendation without supporting evidence from the system views.
- If the CAP service is unreachable when persisting a snapshot, the agent logs the failure and still returns the analysis result to the user (persistence failure is non-blocking for the conversational response).

---

### Configuration & Data

**Configuration Scope:**  
- Target HANA instance credentials stored via the dashboard Connection Registry (CAP entity, SQLite-backed).
- Agent environment variables: CAP service base URL, SAP Generative AI Hub endpoint and key, log level.
- Partitioning candidate thresholds (min row count: 100M, min size: 5 GB) are configurable via agent environment variables with documented defaults.
- Safety ceiling thresholds (1.49B rows, 50 GB) are hardcoded constants in the agent policy module; updating requires a redeploy (by design — prevents accidental threshold override).

**Organisational & Master Data:**  
No SAP master data entities are created or modified. All data is operational metadata read from HANA system views and snapshots written to the local SQLite store.

---

## Milestones

### M1: HANA Instance Connected

- **Description**: Agent establishes a validated hdbcli connection to the target HANA instance and confirms system metadata accessibility.
- **Achieved when**: hdbcli connection succeeds and at least one row is returned from M_DATABASE.
- **Log on achievement**: `M1.achieved: hdbcli connection established to SID={sid} version={version}`
- **Log on miss**: `M1.missed: hdbcli connection failed — reason={error_message} host={host}`

### M2: Candidate Table Analysis Complete

- **Description**: Agent has queried M_TABLES and M_SQL_PLAN_CACHE and produced a non-empty candidate list or a confirmed-empty result.
- **Achieved when**: The candidate scan query completes and a structured JSON candidate array is returned (may be empty if no tables meet thresholds).
- **Log on achievement**: `M2.achieved: candidate scan complete — {candidate_count} tables identified on SID={sid}`
- **Log on miss**: `M2.missed: candidate scan did not complete — reason={error_message} SID={sid}`

### M3: Partitioning Strategy Recommended

- **Description**: Agent has produced at least one partitioning strategy recommendation with SAP Note alignment and query-pattern justification.
- **Achieved when**: A recommendation JSON object with strategy type, column(s), SAP Note reference, and justification is returned for a given table.
- **Log on achievement**: `M3.achieved: strategy recommended — table={schema}.{table} strategy={strategy_type} SID={sid}`
- **Log on miss**: `M3.missed: recommendation not produced — table={schema}.{table} reason={error_message}`

### M4: Skew Detection and DDL Produced

- **Description**: Agent has completed skew analysis and generated DDL rebalancing statements for all skewed tables found.
- **Achieved when**: M_TABLE_PARTITIONS has been queried and at least one skewed table result (or a confirmed-clean result) is returned with associated DDL where applicable.
- **Log on achievement**: `M4.achieved: skew analysis complete — {skewed_count} skewed tables found, DDL produced SID={sid}`
- **Log on miss**: `M4.missed: skew analysis did not complete — reason={error_message} SID={sid}`

### M5: Pre-Breach Alert Issued

- **Description**: Agent has evaluated all partitions against the safety ceiling and surfaced alert payloads with time-to-breach projections where data permits.
- **Achieved when**: Alert check query completes, results are returned as structured JSON, and alert records are persisted to the CAP SQLite store.
- **Log on achievement**: `M5.achieved: alert check complete — {alert_count} partitions at risk, projections computed SID={sid}`
- **Log on miss**: `M5.missed: alert check did not complete — reason={error_message} SID={sid}`

---

## Risks, Assumptions, and Dependencies

### Risks

- **Insufficient HANA system view privileges**: The agent's HANA user may lack SELECT on M_SQL_PLAN_CACHE or M_TABLE_PARTITION_STATISTICS in hardened environments. Mitigation: document required roles (MONITORING, DATA_ADMIN read-only grants) and surface missing privilege errors clearly.
- **Sparse snapshot history reduces projection accuracy**: Time-to-breach projections are only as reliable as snapshot frequency. A newly registered instance with one snapshot cannot project growth rate. Mitigation: agent clearly communicates projection confidence based on snapshot count.
- **SAP Note content changes**: SAP Notes 2044468 and 2289491 may be updated; the policy module encoding their rules must be maintained accordingly. Mitigation: policy module is version-controlled and annotated with Note revision dates.

### Assumptions

- The HANA user configured for agent access has at minimum SELECT privilege on all required M_* monitoring views.
- SAP BTP Cloud Foundry is available as the deployment target for both assets.
- The CAP Node.js service is accessible from the agent runtime via HTTP (same CF space or via route).
- HANA instances are network-reachable from the BTP CF space where the agent is deployed.

### Dependencies

- hdbcli Python package (SAP HANA Client) — must be installable in the BTP CF Python buildpack environment.
- @cap-js/sqlite — available as an npm package; no additional BTP service binding required.
- SAP Generative AI Hub — required for LLM-based recommendation justification; LLM is not used for raw metric queries.

---

## Appendix

### Glossary

- **hdbcli**: SAP HANA Client Python driver for direct HANA TCP/TLS connections.
- **M_TABLES**: HANA system view providing table-level metadata including row count and disk size.
- **M_TABLE_PARTITIONS**: HANA system view providing per-partition row counts and sizes.
- **M_SQL_PLAN_CACHE**: HANA system view containing cached SQL execution plan statistics including filter columns.
- **A2A Protocol**: Agent-to-Agent conversational protocol used for structured JSON interaction with the Python agent.
- **Partition Skew**: Condition where partitions of the same table have significantly unequal row counts or sizes.
- **Safety Ceiling**: The pre-breach threshold of 1,490,000,000 rows or 50 GB per partition, below the HANA 2B-row hard limit.
- **DDL (Data Definition Language)**: SQL statements such as ALTER TABLE … PARTITION BY that modify table structure; always human-review-only in this solution.

### References

- SAP Note 2044468: HANA Partitioning — General Guidelines
- SAP Note 2289491: HANA Table Partitioning — Strategy Selection
- SAP HANA System Views Reference: M_TABLES, M_TABLE_PARTITIONS, M_TABLE_PARTITION_STATISTICS, M_SQL_PLAN_CACHE
- CAP Node.js Documentation: https://cap.cloud.sap/docs/
- @cap-js/sqlite: https://cap.cloud.sap/docs/guides/databases-sqlite
- SAP HANA Client (hdbcli): https://pypi.org/project/hdbcli/
