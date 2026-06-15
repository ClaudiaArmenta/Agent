import { useState, useEffect } from 'react';
import {
  Card, CardHeader, ProgressIndicator, FlexBox, Tag, MessageStrip
} from '@ui5/webcomponents-react';
import { getAlerts } from '../api.js';

function AlertCard({ alert: a }) {
  const daysLabel = a.projectionAvailable
    ? String(Math.round(a.projectedDaysToBreach ?? 0))
    : null;
  const isUrgent = a.projectedDaysToBreach != null && a.projectedDaysToBreach < 30;

  return (
    <Card
      style={{ minWidth: '320px', maxWidth: '420px' }}
      header={
        <CardHeader
          titleText={`${a.tableSchema}.${a.tableName} — P${a.partitionId}`}
          subtitleText={`Instance: ${a.instanceSid}`}
          status={isUrgent ? '⚠ URGENT' : 'Active'}
        />
      }
    >
      <div style={{ padding: '1rem', display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
        <div>
          <span style={{ fontWeight: 600 }}>Row Utilization</span>
          <ProgressIndicator
            value={Math.min(Math.round(parseFloat(a.pctOfRowCeiling ?? 0) * 100), 100)}
            valueState={isUrgent ? 'Negative' : parseFloat(a.pctOfRowCeiling) > 0.75 ? 'Critical' : 'Positive'}
            displayValue={`${(parseFloat(a.pctOfRowCeiling ?? 0) * 100).toFixed(1)}%`}
          />
        </div>
        <div>
          <span style={{ fontWeight: 600 }}>Size Utilization</span>
          <ProgressIndicator
            value={Math.min(Math.round(parseFloat(a.pctOfSizeCeiling ?? 0) * 100), 100)}
            valueState={parseFloat(a.pctOfSizeCeiling) > 0.75 ? 'Critical' : 'Positive'}
            displayValue={`${(parseFloat(a.pctOfSizeCeiling ?? 0) * 100).toFixed(1)}%`}
          />
        </div>
        <FlexBox style={{ gap: '0.5rem', flexWrap: 'wrap' }}>
          <Tag design="Set3">Rows: {(a.rowCount ?? 0).toLocaleString()}</Tag>
          <Tag design="Set3">Size: {(a.sizeMb ?? 0).toFixed(0)} MB</Tag>
          {a.growthRateRowsPerDay != null && (
            <Tag design="Set2">Growth: {parseFloat(a.growthRateRowsPerDay).toFixed(0)} rows/day</Tag>
          )}
        </FlexBox>
        {a.projectionAvailable ? (
          <div
            style={{
              fontWeight: 700, fontSize: '1.1rem',
              color: isUrgent ? '#bb0000' : '#333'
            }}
          >
            ⏳ {daysLabel} days to breach
          </div>
        ) : (
          <MessageStrip design="Warning" hideCloseButton>
            Projection unavailable — insufficient snapshot history
          </MessageStrip>
        )}
      </div>
    </Card>
  );
}

export default function ActiveAlerts() {
  const [alerts, setAlerts] = useState([]);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    setLoading(true);
    getAlerts()
      .then(setAlerts)
      .catch(console.error)
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <div style={{ padding: '2rem' }}>Loading alerts…</div>;

  return (
    <div style={{ padding: '1rem' }}>
      <h2>Active Alerts</h2>
      {alerts.length === 0 ? (
        <MessageStrip design="Positive" hideCloseButton>
          No active alerts — all partitions are within safe limits.
        </MessageStrip>
      ) : (
        <FlexBox wrap="Wrap" style={{ gap: '1rem' }}>
          {alerts.map(a => <AlertCard key={a.ID} alert={a} />)}
        </FlexBox>
      )}
    </div>
  );
}
