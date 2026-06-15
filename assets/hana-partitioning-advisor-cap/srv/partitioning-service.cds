using {
  Connections as dbConnections,
  Snapshots   as dbSnapshots,
  Findings    as dbFindings,
  Alerts      as dbAlerts
} from '../db/schema';

service PartitioningService @(path: '/PartitioningService') {

  // --- Connection Registry ---
  // Full CRUD; password is never returned in read responses (enforced by handler)
  entity Connections as projection on dbConnections
    actions {
      action deactivateConnection() returns Connections;
    };

  // --- Snapshots: create + read only (no update, no delete) ---
  @Capabilities: {
    InsertRestrictions.Insertable: true,
    UpdateRestrictions.Updatable: false,
    DeleteRestrictions.Deletable: false
  }
  entity Snapshots as projection on dbSnapshots;

  // --- Findings: create + read only ---
  @Capabilities: {
    InsertRestrictions.Insertable: true,
    UpdateRestrictions.Updatable: false,
    DeleteRestrictions.Deletable: false
  }
  entity Findings as projection on dbFindings;

  // --- Alerts: create + read only ---
  @Capabilities: {
    InsertRestrictions.Insertable: true,
    UpdateRestrictions.Updatable: false,
    DeleteRestrictions.Deletable: false
  }
  entity Alerts as projection on dbAlerts;
}
