# Specification: hana-partitioning-advisor-cap

> **Guidelines**: Read [guidelines.md](../guidelines.md) and [guidelines-cap.md](../guidelines-cap.md) before executing ANY tasks below. Follow all constraints described there throughout execution.

## Basic Setup

- [ ] Read the project input (`product-requirements-document.md`, `intent.md`)
- [ ] Invoke the `cap-development` skill from `assets/hana-partitioning-advisor-cap/` to set up the CAP project structure
- [ ] Install dependencies (`npm install`), validate the project starts (`cds watch`) and responds

## Data Model

- [ ] Create `db/schema.cds` with the following entities (all backed by `@cap-js/sqlite` — no HANA service binding):

  **Connections** — HANA instance connection registry:
  - `ID` (UUID, key, generated)
  - `alias` (String — display name for the connection)
  - `host` (String — HANA hostname)
  - `port` (Integer — HANA port)
  - `username` (String — HANA user; returned in GET responses)
  - `password` (String — stored encrypted; **NEVER returned in GET responses**)
  - `status` (String enum: `active` | `inactive` — default `active`)
  - `lastConnectedAt` (DateTime — nullable; set by agent on successful connect)
  - `createdAt` (DateTime, managed)
  - `modifiedAt` (DateTime, managed)

  **Snapshots** — partition row-count history for growth rate computation:
  - `ID` (UUID, key, generated)
  - `instanceSid` (String — HANA system ID)
  - `tableSchema` (String)
  - `tableName` (String)
  - `partitionId` (Integer)
  - `rowCount` (Integer large)
  - `sizeMb` (Decimal)
  - `capturedAt` (DateTime)

  **Findings** — historical record of agent analysis sessions:
  - `ID` (UUID, key, generated)
  - `sessionTimestamp` (DateTime)
  - `hanaSid` (String)
  - `findingType` (String enum: `candidate` | `recommendation` | `skew` | `alert`)
  - `tableSchema` (String — nullable)
  - `tableName` (String — nullable)
  - `payload` (LargeString — full structured JSON as returned by the agent)
  - `createdAt` (DateTime, managed)

  **Alerts** — persistent record of at-risk partitions:
  - `ID` (UUID, key, generated)
  - `instanceSid` (String)
  - `tableSchema` (String)
  - `tableName` (String)
  - `partitionId` (Integer)
  - `rowCount` (Integer large)
  - `sizeMb` (Decimal)
  - `pctOfRowCeiling` (Decimal)
  - `pctOfSizeCeiling` (Decimal)
  - `growthRateRowsPerDay` (Decimal — nullable)
  - `projectedDaysToBreach` (Decimal — nullable)
  - `projectionAvailable` (Boolean)
  - `capturedAt` (DateTime)

- [ ] Run `cds compile db/` to confirm model compiles without errors

## OData Service Definition

- [ ] Create `srv/partitioning-service.cds` exposing all four entities via OData V4:
  - `Connections` — full CRUD exposed; annotate `password` with `@Core.Computed: true` so it is excluded from read payloads (use a CAP handler to enforce — see custom handler below)
  - `Snapshots` — create and read only (no update, no delete — snapshots are immutable)
  - `Findings` — create and read only
  - `Alerts` — create and read only
- [ ] Annotate `Connections.status` with allowed enum values (`active`, `inactive`)
- [ ] Run `cds compile srv/` to confirm service compiles without errors

## Custom CAP Handlers

- [ ] Create `srv/partitioning-service.js` with the following custom handler logic:

  **Password masking on read** (R-07):
  - Register `BEFORE READ` handler on `Connections` — remove `password` field from every row in the result set before returning; never expose it in any GET response
  - Also register `AFTER READ` handler as secondary guard to scrub `password` from result entities

  **Soft-delete / deactivation** (R-07):
  - Register `UPDATE` handler for `Connections.status` — allow setting status to `inactive` but block deletion of connections with `status === 'active'` unless explicitly deactivated first
  - Expose a custom action `deactivateConnection(connectionID)` that sets `status = 'inactive'`

  **Findings payload validation**:
  - Register `BEFORE CREATE` handler on `Findings` — validate that `payload` is valid JSON (parse and re-serialize); reject with 400 if not parseable

- [ ] Write CAP handler tests for the password-masking, deactivation, and payload-validation logic (follow `cap-development` skill testing guidelines — never test generic CRUD)
- [ ] Run tests to confirm all custom handler logic passes

## SQLite Configuration

- [ ] Confirm `package.json` includes `@cap-js/sqlite` as a dependency and that `cds.requires.db` is configured to use SQLite in **all** profiles (development, production) — no `hdi-container`, no `hana` service binding anywhere in the project
- [ ] Verify `db/` folder contains `.gitkeep` or initial data CSVs as needed
- [ ] Confirm `cds watch` starts without any HANA binding errors

## asset.yaml

- [ ] Create `assets/hana-partitioning-advisor-cap/asset.yaml` with the following content (SQLite only — no HDI deployer, no hdi-container per PRD constraint):

  ```yaml
  apiVersion: asset.sap/v1
  kind: Asset
  type: cap-app
  metadata:
    name: hana-partitioning-advisor-cap
  components:
    - name: srv
      buildPath: .
      outputPath: gen/srv
      provides:
        endpoints:
          - path: /odata/v4
            port: 4004
            protocol: http
        protocols: [odata-v4, rest]
      port: 4004
  ```

  Note: No `hdi-container` requirement and no `hdi-deployer` component — this is intentional per PRD (all profiles use @cap-js/sqlite).

## React + SAP UI5 Web Components Frontend

- [ ] Follow the `cap-development` skill to scaffold the React frontend in `assets/hana-partitioning-advisor-cap/ui/`
- [ ] Install SAP UI5 Web Components for React (`@ui5/webcomponents-react`)

  **View 1 — Connection Registry** (R-07):
  - [ ] Render a `ui5-table` listing all Connections with columns: Alias, Host, Port, User, Status (active/inactive badge), Last Connected
  - [ ] "New Connection" button opens a `ui5-dialog` form with fields: Alias, Host, Port, Username, Password (input type=password)
  - [ ] On submit, POST to `/odata/v4/PartitioningService/Connections`; show success/error toast
  - [ ] "Deactivate" action per row calls the `deactivateConnection` custom action; row status badge updates to inactive
  - [ ] Password field is never displayed in the table or any read view

  **View 2 — Findings History** (R-08):
  - [ ] Render a `ui5-table` of Findings sorted by `sessionTimestamp` descending with columns: Timestamp, HANA SID, Finding Type (badge/tag), Schema.Table
  - [ ] Clicking a row expands an inline `ui5-panel` or `ui5-dialog` rendering the full `payload` JSON in a `<pre>` block (pretty-printed)
  - [ ] Filter bar with `ui5-select` for Finding Type and a date-range picker for session timestamp

  **View 3 — Active Alerts Panel** (R-08):
  - [ ] Display all Alerts where `projectedDaysToBreach` is not null, sorted ascending by `projectedDaysToBreach`
  - [ ] Each alert card shows: Schema.Table.PartitionID, Current Row Count, % of ceiling (progress bar), Growth Rate (rows/day), Projected Days to Breach (highlighted red if < 30 days)
  - [ ] If `projectionAvailable = false`, display "Projection unavailable — insufficient snapshot history" instead of the days-to-breach value

  **View 4 — Time-to-Breach Trend Chart** (R-08):
  - [ ] Add a chart panel (use a lightweight charting library compatible with React, e.g. `recharts` or SAP UI5 Charts if available) showing partition utilization percentage over time
  - [ ] User selects a partition (schema + table + partition ID) from a dropdown populated from Snapshots
  - [ ] Line chart X-axis: `capturedAt`, Y-axis: `rowCount / SAFETY_CEILING_ROWS * 100` (% utilization)
  - [ ] Show a horizontal reference line at 100% (ceiling breach threshold)

  **App Shell**:
  - [ ] Use `ui5-shellbar` as the page header with title "HANA Partitioning Advisor"
  - [ ] Use `ui5-side-navigation` or `ui5-tab-container` to navigate between the four views
  - [ ] All API calls use the CAP OData V4 base URL from a single config constant (default `http://localhost:4004`)

## Validation

- [ ] Run `cds compile srv/` — must complete without errors
- [ ] Run `cds watch` — service must start and respond; curl `http://localhost:4004/odata/v4/PartitioningService/Connections` must return 200
- [ ] Confirm `password` is absent from the GET Connections response
- [ ] Confirm POSTing a Snapshot record succeeds and is retrievable via GET
- [ ] Confirm POSTing a Finding with invalid JSON payload returns 400
- [ ] Run `npm test` (or equivalent) to execute CAP handler tests
- [ ] Start the React dev server (`npm run start` or `npm run dev` from `ui/`); confirm the four views render without console errors
