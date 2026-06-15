import { useState, useEffect, useMemo } from 'react';
import { Select, Option, MessageStrip } from '@ui5/webcomponents-react';
import {
  LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, Legend, ReferenceLine, ResponsiveContainer
} from 'recharts';
import { getSnapshots } from '../api.js';
import { SAFETY_CEILING_ROWS } from '../config.js';

export default function TrendChart() {
  const [snapshots, setSnapshots] = useState([]);
  const [selectedPartition, setSelectedPartition] = useState('');

  useEffect(() => {
    getSnapshots().then(setSnapshots).catch(console.error);
  }, []);

  // Build unique partition options from snapshots
  const partitions = useMemo(() => {
    const seen = new Set();
    return snapshots
      .map(s => ({ key: `${s.tableSchema}.${s.tableName}.${s.partitionId}`, s }))
      .filter(({ key }) => seen.has(key) ? false : seen.add(key))
      .map(({ key, s }) => ({ key, label: key, schema: s.tableSchema, table: s.tableName, pid: s.partitionId }));
  }, [snapshots]);

  // Filter & transform chart data for selected partition
  const chartData = useMemo(() => {
    if (!selectedPartition) return [];
    const [schema, table, pid] = selectedPartition.split('.');
    return snapshots
      .filter(s => s.tableSchema === schema && s.tableName === table && String(s.partitionId) === pid)
      .sort((a, b) => new Date(a.capturedAt) - new Date(b.capturedAt))
      .map(s => ({
        date: new Date(s.capturedAt).toLocaleDateString(),
        utilPct: +((s.rowCount / SAFETY_CEILING_ROWS) * 100).toFixed(2),
        rows: s.rowCount
      }));
  }, [snapshots, selectedPartition]);

  return (
    <div style={{ padding: '1rem' }}>
      <h2>Time-to-Breach Trend</h2>

      <div style={{ marginBottom: '1rem', display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
        <span>Partition:</span>
        <Select
          style={{ minWidth: '360px' }}
          onChange={e => setSelectedPartition(e.detail.selectedOption.value)}
        >
          <Option value="">— select a partition —</Option>
          {partitions.map(p => (
            <Option key={p.key} value={p.key}>{p.label}</Option>
          ))}
        </Select>
      </div>

      {!selectedPartition && (
        <MessageStrip design="Information" hideCloseButton>
          Select a partition above to view its row-count utilization over time.
        </MessageStrip>
      )}

      {selectedPartition && chartData.length === 0 && (
        <MessageStrip design="Warning" hideCloseButton>
          No snapshot data found for the selected partition.
        </MessageStrip>
      )}

      {selectedPartition && chartData.length > 0 && (
        <ResponsiveContainer width="100%" height={360}>
          <LineChart data={chartData} margin={{ top: 10, right: 30, left: 0, bottom: 0 }}>
            <CartesianGrid strokeDasharray="3 3" />
            <XAxis dataKey="date" />
            <YAxis
              domain={[0, Math.max(100, ...chartData.map(d => d.utilPct))]}
              tickFormatter={v => `${v}%`}
              label={{ value: '% of ceiling', angle: -90, position: 'insideLeft', offset: 10 }}
            />
            <Tooltip formatter={(v) => [`${v}%`, 'Utilization']} />
            <Legend />
            <ReferenceLine y={100} stroke="red" strokeDasharray="4 4" label="100% Breach" />
            <Line type="monotone" dataKey="utilPct" name="Utilization %" stroke="#0066cc" dot={true} />
          </LineChart>
        </ResponsiveContainer>
      )}
    </div>
  );
}
