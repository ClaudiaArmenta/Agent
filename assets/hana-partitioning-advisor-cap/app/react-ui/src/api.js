import { API_BASE } from './config.js';

async function request(path, options = {}) {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { 'Content-Type': 'application/json', ...options.headers },
    ...options,
    body: options.body ? JSON.stringify(options.body) : undefined,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ error: { message: res.statusText } }));
    throw new Error(err?.error?.message || res.statusText);
  }
  const text = await res.text();
  return text ? JSON.parse(text) : null;
}

// Connections
export const getConnections = () =>
  request('/Connections?$orderby=createdAt desc').then(r => r.value);

export const createConnection = (data) =>
  request('/Connections', { method: 'POST', body: data });

export const deactivateConnection = (id) =>
  request(`/Connections(${id})/PartitioningService.deactivateConnection`, { method: 'POST', body: {} });

export const deleteConnection = (id) =>
  request(`/Connections(${id})`, { method: 'DELETE' });

// Findings
export const getFindings = (params = {}) => {
  const qs = new URLSearchParams();
  qs.set('$orderby', 'sessionTimestamp desc');
  if (params.findingType) qs.set('$filter', `findingType eq '${params.findingType}'`);
  return request(`/Findings?${qs}`).then(r => r.value);
};

// Alerts
export const getAlerts = () =>
  request('/Alerts?$orderby=projectedDaysToBreach asc').then(r => r.value);

// Snapshots
export const getSnapshots = () =>
  request('/Snapshots?$orderby=capturedAt asc').then(r => r.value);
