using { cuid, managed } from '@sap/cds/common';

// ---------------------------------------------------------------------------
// Status / type definitions
// ---------------------------------------------------------------------------
type ConnectionStatus : String(10);
type FindingType      : String(20);

// ---------------------------------------------------------------------------
// Connection Registry — HANA instance connection registry
// ---------------------------------------------------------------------------
entity Connections : cuid, managed {
  alias           : String(100)       not null;
  host            : String(255)       not null;
  port            : Integer           not null;
  username        : String(100)       not null;
  password        : String(500);          // stored; NEVER returned in GET responses
  status          : ConnectionStatus  not null default 'active';
  lastConnectedAt : DateTime;
}

// ---------------------------------------------------------------------------
// Snapshots — partition row-count history for growth rate computation
// ---------------------------------------------------------------------------
entity Snapshots : cuid {
  instanceSid : String(10)  not null;
  tableSchema : String(128) not null;
  tableName   : String(128) not null;
  partitionId : Integer     not null;
  rowCount    : Integer64   not null;
  sizeMb      : Decimal(15,3);
  capturedAt  : DateTime    not null;
}

// ---------------------------------------------------------------------------
// Findings — historical record of agent analysis sessions
// ---------------------------------------------------------------------------
entity Findings : cuid, managed {
  sessionTimestamp : Timestamp   not null;
  hanaSid          : String(10)  not null;
  findingType      : FindingType not null;
  tableSchema      : String(128);
  tableName        : String(128);
  payload          : LargeString not null;  // full structured JSON
}

// ---------------------------------------------------------------------------
// Alerts — persistent record of at-risk partitions
// ---------------------------------------------------------------------------
entity Alerts : cuid {
  instanceSid           : String(10)    not null;
  tableSchema           : String(128)   not null;
  tableName             : String(128)   not null;
  partitionId           : Integer       not null;
  rowCount              : Integer64     not null;
  sizeMb                : Decimal(15,3) not null;
  pctOfRowCeiling       : Decimal(8,4)  not null;
  pctOfSizeCeiling      : Decimal(8,4)  not null;
  growthRateRowsPerDay  : Decimal(15,3);
  projectedDaysToBreach : Decimal(10,2);
  projectionAvailable   : Boolean       not null default false;
  capturedAt            : DateTime      not null;
}
