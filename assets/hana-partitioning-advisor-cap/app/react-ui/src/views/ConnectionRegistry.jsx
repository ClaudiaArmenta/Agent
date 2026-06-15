import { useState, useEffect, useRef } from 'react';
import {
  Button, Dialog, Input, Label, Table, TableHeaderRow, TableHeaderCell,
  TableRow, TableCell, Tag, Toast, FlexBox
} from '@ui5/webcomponents-react';
import { getConnections, createConnection, deactivateConnection } from '../api.js';

export default function ConnectionRegistry() {
  const [connections, setConnections] = useState([]);
  const [loading, setLoading] = useState(false);
  const [toastMsg, setToastMsg] = useState('');
  const [form, setForm] = useState({ alias: '', host: '', port: '', username: '', password: '' });
  const toastRef = useRef(null);
  const dialogRef = useRef(null);

  const showToast = (msg) => { setToastMsg(msg); toastRef.current?.show(); };
  const openDialog  = () => dialogRef.current?.show();
  const closeDialog = () => dialogRef.current?.close();

  const load = async () => {
    setLoading(true);
    try { setConnections(await getConnections()); }
    catch (e) { showToast('Error loading connections: ' + e.message); }
    finally { setLoading(false); }
  };

  useEffect(() => { load(); }, []);

  const handleCreate = async () => {
    try {
      await createConnection({
        alias: form.alias, host: form.host,
        port: parseInt(form.port, 10), username: form.username,
        password: form.password, status: 'active'
      });
      closeDialog();
      setForm({ alias: '', host: '', port: '', username: '', password: '' });
      showToast('Connection created');
      load();
    } catch (e) {
      showToast('Error: ' + e.message);
    }
  };

  const handleDeactivate = async (id) => {
    try {
      await deactivateConnection(id);
      showToast('Connection deactivated');
      load();
    } catch (e) {
      showToast('Error: ' + e.message);
    }
  };

  return (
    <div style={{ padding: '1rem' }}>
      <FlexBox justifyContent="SpaceBetween" alignItems="Center" style={{ marginBottom: '1rem' }}>
        <h2 style={{ margin: 0 }}>Connection Registry</h2>
        <Button design="Emphasized" onClick={openDialog}>+ New Connection</Button>
      </FlexBox>

      <Table
        overflowMode="Scroll"
        headerRow={
          <TableHeaderRow>
            <TableHeaderCell minWidth={150}>Alias</TableHeaderCell>
            <TableHeaderCell minWidth={200}>Host</TableHeaderCell>
            <TableHeaderCell minWidth={80}>Port</TableHeaderCell>
            <TableHeaderCell minWidth={120}>User</TableHeaderCell>
            <TableHeaderCell minWidth={100}>Status</TableHeaderCell>
            <TableHeaderCell minWidth={180}>Last Connected</TableHeaderCell>
            <TableHeaderCell minWidth={120}>Actions</TableHeaderCell>
          </TableHeaderRow>
        }
      >
        {connections.map(c => (
          <TableRow key={c.ID}>
            <TableCell>{c.alias}</TableCell>
            <TableCell>{c.host}</TableCell>
            <TableCell>{c.port}</TableCell>
            <TableCell>{c.username}</TableCell>
            <TableCell>
              <Tag design={c.status === 'active' ? 'Set1' : 'Set2'}>{c.status}</Tag>
            </TableCell>
            <TableCell>
              {c.lastConnectedAt ? new Date(c.lastConnectedAt).toLocaleString() : '—'}
            </TableCell>
            <TableCell>
              {c.status === 'active' && (
                <Button design="Negative" onClick={() => handleDeactivate(c.ID)}>
                  Deactivate
                </Button>
              )}
            </TableCell>
          </TableRow>
        ))}
        {!loading && connections.length === 0 && (
          <TableRow>
            <TableCell colSpan={7} style={{ textAlign: 'center', color: '#666' }}>
              No connections registered yet.
            </TableCell>
          </TableRow>
        )}
      </Table>

      {/* New Connection Dialog — controlled via ref (.show() / .close()) */}
      <Dialog
        ref={dialogRef}
        headerText="New HANA Connection"
        onClose={closeDialog}
        footer={
          <FlexBox justifyContent="End" style={{ gap: '0.5rem', padding: '0.5rem' }}>
            <Button design="Emphasized" onClick={handleCreate}>Save</Button>
            <Button onClick={closeDialog}>Cancel</Button>
          </FlexBox>
        }
      >
        <div style={{ display: 'grid', gridTemplateColumns: '120px 1fr', gap: '0.75rem', padding: '1rem', minWidth: '350px' }}>
          <Label>Alias</Label>
          <Input
            placeholder="My HANA Instance"
            value={form.alias}
            onInput={e => setForm(f => ({ ...f, alias: e.target.value }))}
          />
          <Label>Host</Label>
          <Input
            placeholder="hana.example.com"
            value={form.host}
            onInput={e => setForm(f => ({ ...f, host: e.target.value }))}
          />
          <Label>Port</Label>
          <Input
            type="Number"
            placeholder="39015"
            value={form.port}
            onInput={e => setForm(f => ({ ...f, port: e.target.value }))}
          />
          <Label>Username</Label>
          <Input
            placeholder="SYSTEM"
            value={form.username}
            onInput={e => setForm(f => ({ ...f, username: e.target.value }))}
          />
          <Label>Password</Label>
          <Input
            type="Password"
            placeholder="••••••••"
            value={form.password}
            onInput={e => setForm(f => ({ ...f, password: e.target.value }))}
          />
        </div>
      </Dialog>

      <Toast ref={toastRef}>{toastMsg}</Toast>
    </div>
  );
}
