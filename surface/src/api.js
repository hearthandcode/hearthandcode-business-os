// The business desk API client. Served from 5290 (projections) → API on 5292;
// served from 5292 itself → same origin.
export const API_BASE =
  typeof location !== 'undefined' && location.port === '5292'
    ? ''
    : 'http://127.0.0.1:5292';

async function read(r) {
  let data = null;
  try { data = await r.json(); } catch { /* not json */ }
  if (!r.ok || (data && data.ok === false)) {
    const msg = (data && (data.error || data.detail)) || `HTTP ${r.status}`;
    throw new Error(msg);
  }
  return data;
}

export async function getJSON(path) {
  const r = await fetch(API_BASE + path, { headers: { Accept: 'application/json' } });
  return read(r);
}

export async function postJSON(path, body = {}) {
  const r = await fetch(API_BASE + path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  return read(r);
}
