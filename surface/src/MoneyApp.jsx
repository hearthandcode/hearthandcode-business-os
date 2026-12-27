import { useCallback, useEffect, useState } from 'react';
import { getJSON, postJSON } from './api.js';

const isoDay = () => new Date().toISOString().slice(0, 10);
const usd = (n) => (Number(n || 0) < 0 ? '-$' : '$') + Math.abs(Number(n || 0)).toFixed(2);

const BLANK = { direction: 'expense', amount: '', category: '', project: '', counterparty: '', note: '', date: isoDay() };

export default function MoneyApp() {
  const [data, setData] = useState(null);
  const [err, setErr] = useState(null);
  const [msg, setMsg] = useState(null);
  const [busy, setBusy] = useState(false);
  const [form, setForm] = useState(BLANK);

  const load = useCallback(async () => {
    try {
      const d = await getJSON('/api/v1/money/transactions');
      setData(d);
      setErr(null);
      setForm((f) => (f.category ? f : { ...f, category: (d.categories && d.categories[0]) || '' }));
    } catch (e) {
      setErr(String(e.message || e));
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true); setErr(null); setMsg(null);
    try {
      const r = await postJSON('/api/v1/money/transactions', { ...form, amount: Number(form.amount) });
      setMsg(`recorded ${r.record.id} — ${r.record.direction} ${usd(r.record.amount_usd)} (${r.record.category})`);
      setForm({ ...BLANK, category: form.category, date: isoDay() });
      await load();
    } catch (e2) {
      setErr(String(e2.message || e2));
    }
    setBusy(false);
  };

  if (err && !data) return <div className="err">{err}</div>;
  if (!data) return <div className="muted small">loading the books…</div>;

  const rows = data.transactions || [];

  return (
    <div className="stack">
      <div className="rowline">
        <b>{usd(data.summary.net)}</b>
        <span className="muted small">
          {usd(data.summary.income)} in · {usd(data.summary.expenses)} out · {data.total} transaction(s)
        </span>
      </div>

      <form className="rowline" onSubmit={submit} style={{ alignItems: 'flex-end' }}>
        <label className="f">direction
          <select value={form.direction} onChange={set('direction')}>
            <option value="expense">expense</option>
            <option value="income">income</option>
          </select>
        </label>
        <label className="f">amount USD
          <input type="number" step="0.01" min="0" value={form.amount} onChange={set('amount')} required style={{ width: 100 }} />
        </label>
        <label className="f">category
          <select value={form.category} onChange={set('category')} required>
            {(data.categories || []).map((c) => <option key={c} value={c}>{c}</option>)}
          </select>
        </label>
        <label className="f">date
          <input type="date" value={form.date} onChange={set('date')} />
        </label>
        <label className="f">counterparty
          <input value={form.counterparty} onChange={set('counterparty')} style={{ width: 130 }} />
        </label>
        <label className="f">note
          <input value={form.note} onChange={set('note')} style={{ width: 200 }} />
        </label>
        <button className="btn primary" disabled={busy} type="submit">{busy ? '…' : 'Add'}</button>
      </form>

      {err ? <div className="err">Error: {err}</div> : null}
      {msg ? <div className="ok">{msg}</div> : null}

      <div className="wrap">
        <table>
          <thead>
            <tr><th>id</th><th>date</th><th>dir</th><th className="num">USD</th><th>category</th><th>counterparty</th><th>note</th></tr>
          </thead>
          <tbody>
            {rows.length === 0 ? (
              <tr><td colSpan={7} className="muted">no transactions recorded yet — the honest state.</td></tr>
            ) : rows.map((t) => (
              <tr key={t.id}>
                <td className="mono">{t.id}</td>
                <td>{t.date}</td>
                <td>{t.direction}</td>
                <td className="num">{usd(t.amount_usd)}</td>
                <td>{t.category}</td>
                <td>{t.counterparty}</td>
                <td>{t.note}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
