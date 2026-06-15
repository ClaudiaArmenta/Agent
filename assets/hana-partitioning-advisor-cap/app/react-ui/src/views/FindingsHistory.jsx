import { useState, useEffect, Fragment } from 'react';
import {
  Table, TableHeaderRow, TableHeaderCell, TableRow, TableCell,
  Tag, Select, Option, Panel, FlexBox
} from '@ui5/webcomponents-react';
import { getFindings } from '../api.js';

const FINDING_TYPES = ['', 'candidate', 'recommendation', 'skew', 'alert'];
const TYPE_COLOR = {
  candidate: 'Set1',
  recommendation: 'Set2',
  skew: 'Set3',
  alert: 'Negative',
};

export default function FindingsHistory() {
  const [findings, setFindings] = useState([]);
  const [loading, setLoading] = useState(false);
  const [typeFilter, setTypeFilter] = useState('');
  const [expandedId, setExpandedId] = useState(null);

  const load = async () => {
    setLoading(true);
    try {
      const params = typeFilter ? { findingType: typeFilter } : {};
      setFindings(await getFindings(params));
    } catch (e) {
      console.error(e);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { load(); }, [typeFilter]);

  const toggleExpand = (id) => setExpandedId(prev => prev === id ? null : id);

  return (
    <div style={{ padding: '1rem' }}>
      <FlexBox justifyContent="SpaceBetween" alignItems="Center" style={{ marginBottom: '1rem' }}>
        <h2 style={{ margin: 0 }}>Findings History</h2>
        <FlexBox alignItems="Center" style={{ gap: '0.5rem' }}>
          <span>Type:</span>
          <Select onChange={e => setTypeFilter(e.detail.selectedOption.value)}>
            {FINDING_TYPES.map(t => (
              <Option key={t} value={t} selected={t === typeFilter}>{t || 'All'}</Option>
            ))}
          </Select>
        </FlexBox>
      </FlexBox>

      <Table
        overflowMode="Scroll"
        headerRow={
          <TableHeaderRow>
            <TableHeaderCell minWidth={180}>Timestamp</TableHeaderCell>
            <TableHeaderCell minWidth={100}>HANA SID</TableHeaderCell>
            <TableHeaderCell minWidth={140}>Finding Type</TableHeaderCell>
            <TableHeaderCell minWidth={200}>Schema.Table</TableHeaderCell>
            <TableHeaderCell minWidth={80}>Details</TableHeaderCell>
          </TableHeaderRow>
        }
      >
        {findings.map(f => (
          <Fragment key={f.ID}>
            <TableRow>
              <TableCell>{new Date(f.sessionTimestamp).toLocaleString()}</TableCell>
              <TableCell>{f.hanaSid}</TableCell>
              <TableCell>
                <Tag design={TYPE_COLOR[f.findingType] || 'Set1'}>{f.findingType}</Tag>
              </TableCell>
              <TableCell>
                {f.tableSchema && f.tableName ? `${f.tableSchema}.${f.tableName}` : '—'}
              </TableCell>
              <TableCell>
                <span
                  style={{ cursor: 'pointer', color: '#0066cc', textDecoration: 'underline' }}
                  onClick={() => toggleExpand(f.ID)}
                >
                  {expandedId === f.ID ? '▲ Hide' : '▼ Show'}
                </span>
              </TableCell>
            </TableRow>
            {expandedId === f.ID && (
              <TableRow>
                <TableCell colSpan={5}>
                  <Panel headerText="Payload JSON" collapsed={false} style={{ width: '100%' }}>
                    <pre style={{
                      background: '#f5f5f5', padding: '1rem', borderRadius: '4px',
                      overflowX: 'auto', fontSize: '12px', whiteSpace: 'pre-wrap'
                    }}>
                      {JSON.stringify(JSON.parse(f.payload), null, 2)}
                    </pre>
                  </Panel>
                </TableCell>
              </TableRow>
            )}
          </Fragment>
        ))}
        {!loading && findings.length === 0 && (
          <TableRow>
            <TableCell colSpan={5} style={{ textAlign: 'center', color: '#666' }}>
              No findings recorded yet.
            </TableCell>
          </TableRow>
        )}
      </Table>
    </div>
  );
}
