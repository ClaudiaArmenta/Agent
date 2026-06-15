# Specification

> **Guidelines**: Read [guidelines.md](./guidelines.md) before executing ANY tasks below.

Check off items as completed.

## Solution Setup

- [x] Create asset directories: `mkdir -p assets/hana-partitioning-advisor-agent/ assets/hana-partitioning-advisor-cap/`
- [x] Invoke `setup-solution` skill to create `solution.yaml` and `asset.yaml` files for every asset
- [x] Validate all `asset.yaml` and `solution.yaml` files exist and are well-formed

## Asset Implementation

- [x] Execute specification/hana-partitioning-advisor-agent/specification.md (all items)
- [x] Execute specification/hana-partitioning-advisor-cap/specification.md (all items)
- [x] Cross-implementation compatibility check — interfaces align:
  - Agent `persist_snapshot` posts to `/odata/v4/PartitioningService/Snapshots` ✓
  - Agent `check_breach_alerts` reads from `/odata/v4/PartitioningService/Snapshots` with `instanceSid`, `tableSchema`, `tableName`, `partitionId`, `capturedAt` ✓
  - Agent posts Alerts to `/odata/v4/PartitioningService/Alerts` ✓
  - `findingType` values (`candidate`, `recommendation`, `skew`, `alert`) match CAP enum ✓
  - Environment variable `CAP_SERVICE_URL` defaults to `http://localhost:4004` ✓
