# Specification

> **Guidelines**: Read [guidelines.md](./guidelines.md) before executing ANY tasks below.

Check off items as completed.

## Solution Setup

- [ ] Create asset directories: `mkdir -p assets/hana-partitioning-advisor-agent/ assets/hana-partitioning-advisor-cap/`
- [ ] Invoke `setup-solution` skill to create `solution.yaml` and `asset.yaml` files for every asset
- [ ] Validate all `asset.yaml` and `solution.yaml` files exist and are well-formed

## Asset Implementation

- [ ] Execute specification/hana-partitioning-advisor-agent/specification.md (all items)
- [ ] Execute specification/hana-partitioning-advisor-cap/specification.md (all items)
- [ ] Cross-implementation compatibility check — verify the following interfaces align between both assets before proceeding:
  - Agent `persist_snapshot` tool posts to `/odata/v4/PartitioningService/Snapshots` — confirm this matches the CAP OData service path
  - Agent `check_breach_alerts` reads from `/odata/v4/PartitioningService/Snapshots` — confirm entity name and filter fields match (`instanceSid`, `tableSchema`, `tableName`, `partitionId`, `capturedAt`)
  - Agent posts Alerts to `/odata/v4/PartitioningService/Alerts` — confirm Alert entity fields match the agent's alert payload schema
  - Agent posts Findings to `/odata/v4/PartitioningService/Findings` — confirm `findingType` values (`candidate`, `recommendation`, `skew`, `alert`) match the CAP entity enum
  - Environment variable `CAP_SERVICE_URL` in the agent matches the CAP service base URL (default `http://localhost:4004`)
  - Fix any field name or URL mismatches before marking this item complete
