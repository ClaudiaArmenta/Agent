# Specification: hana-partitioning-advisor-cap

> **Guidelines**: Read [guidelines.md](../guidelines.md) and [guidelines-cap.md](../guidelines-cap.md) before executing ANY tasks below. Follow all constraints described there throughout execution.

## Basic Setup

- [x] Read the project input (`product-requirements-document.md`, `intent.md`)
- [x] Invoke the `cap-development` skill from `assets/hana-partitioning-advisor-cap/` to set up the CAP project structure
- [x] Install dependencies (`npm install`), validate the project starts (`cds watch`) and responds

## Data Model

- [x] Create `db/schema.cds` with entities: `Connections`, `Snapshots`, `Findings`, `Alerts`
  - `Connections` — alias, host, port, username, password, status, lastConnectedAt, managed timestamps
  - `Snapshots` — instanceSid, tableSchema, tableName, partitionId, rowCount, sizeMb, capturedAt
  - `Findings` — sessionTimestamp, hanaSid, findingType, tableSchema, tableName, payload (LargeString)
  - `Alerts` — instanceSid, tableSchema, tableName, partitionId, rowCount, sizeMb, pctOfRowCeiling, pctOfSizeCeiling, growthRateRowsPerDay, projectedDaysToBreach, projectionAvailable, capturedAt
- [x] Named types `ConnectionStatus` and `FindingType` for enum validation
- [x] `cds compile db/` passes without errors

## OData Service Definition

- [x] `srv/partitioning-service.cds` — full CRUD for Connections; create+read only for Snapshots, Findings, Alerts via `@Capabilities`
- [x] `cds compile srv/` passes without errors

## Custom CAP Handlers

- [x] `srv/partitioning-service.js` with:
  - Password masking on read (BEFORE READ + AFTER READ)
  - Soft-delete guard: block DELETE of active connections
  - `deactivateConnection` custom action
  - Findings payload JSON validation (BEFORE CREATE)
- [x] 7/7 CAP handler tests passing (`test/partitioning-service.test.js`)

## SQLite Configuration

- [x] `@cap-js/sqlite` as sole db dependency; no HANA binding
- [x] `db.sqlite` deployed at project root
- [x] `cds watch` starts without HANA binding errors

## asset.yaml

- [x] `assets/hana-partitioning-advisor-cap/asset.yaml` created with `type: cap-app`, port 4004, no HDI

## React + SAP UI5 Web Components Frontend

- [x] React frontend in `assets/hana-partitioning-advisor-cap/app/react-ui/`
- [x] SAP UI5 Web Components for React installed (`@ui5/webcomponents-react`)
- [x] View 1 — Connection Registry: ui5-table, New Connection dialog, deactivate action
- [x] View 2 — Findings History: ui5-table sorted desc, inline JSON payload viewer, filter bar
- [x] View 3 — Active Alerts Panel: alert cards with progress bars, projected days to breach
- [x] View 4 — Time-to-Breach Trend Chart: recharts line chart, partition dropdown, 100% ceiling reference line
- [x] App Shell: ui5-shellbar + ui5-side-navigation
- [x] Vite dev server proxy configured for `/PartitioningService`
- [x] Production build (`npm run build`) successful

## Validation

- [x] `cds compile srv/` — passes without errors
- [x] `cds watch` — service starts and responds
- [x] `password` absent from GET Connections response (verified in tests)
- [x] Snapshot POST/GET works (verified in tests)
- [x] Finding with invalid JSON payload returns 400 (verified in tests)
- [x] 7/7 CAP handler tests passing
- [x] React UI builds without errors
