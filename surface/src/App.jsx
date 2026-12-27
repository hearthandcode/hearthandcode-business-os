import { useCallback, useEffect, useMemo, useState } from 'react';
import { getJSON, postJSON } from './api.js';

const TABS = [
  ['overview', 'Overview'],
  ['money', 'Money'],
  ['projects', 'Projects'],
  ['modules', 'Modules'],
  ['docs', 'Docs'],
  ['embeddings', 'Embeddings'],
  ['workload', 'Workload'],
  ['threads', 'Threads'],
  ['agents', 'Agents'],
  ['security', 'Security'],
  ['ledger', 'Ledger'],
];

const num = (n) => Number(n || 0);
const usd = (n) => (num(n) < 0 ? '-$' : '$') + Math.abs(num(n)).toFixed(2);
const isoDay = () => new Date().toISOString().slice(0, 10);
const stageIndex = (data, s) => {
  const a = data.registry?.stages || [];
  const i = a.indexOf(s);
  return i < 0 ? 99 : i;
};

function Pill({ children, tone }) {
  return <span className={`pill ${tone || ''}`}>{children}</span>;
}
function Card({ title, children, wide }) {
  return (
    <div className="card" style={wide ? { gridColumn: '1 / -1' } : undefined}>
      {title ? <h2>{title}</h2> : null}
      {children}
    </div>
  );
}
function F({ label, children }) {
  return (
    <label className="f">
      {label}
      {children}
    </label>
  );
}
function Sev({ s }) {
  return <span className={`sev-${s || 'info'}`}>{s || 'info'}</span>;
}

export default function App() {
  const [tab, setTab] = useState('overview');
  const [data, setData] = useState(null);
  const [err, setErr] = useState(null);
  const [msg, setMsg] = useState(null);
  const [busy, setBusy] = useState(false);

  const refresh = useCallback(async () => {
    try {
      setData(await getJSON('/api/state'));
      setErr(null);
    } catch (e) {
      setErr(String(e.message || e));
    }
  }, []);

  useEffect(() => { refresh(); }, [refresh]);

  const run = useCallback(async (fn, okMsg) => {
    setBusy(true); setErr(null); setMsg(null);
    try {
      const r = await fn();
      setMsg(typeof okMsg === 'function' ? okMsg(r) : (okMsg || 'done'));
      await refresh();
    } catch (e) {
      setErr(String(e.message || e));
    } finally {
      setBusy(false);
    }
  }, [refresh]);

  const props = { data, run, busy };

  return (
    <div className="shell">
      <header className="top">
        <div>
          <div className="eyebrow">Hearth &amp; Code · the business desk</div>
          <h1>Business Desk</h1>
          <div className="muted small">
            the machine YAML state, an agent layer that proposes, and the owner who accepts
            {data ? <> · {data.generated}</> : null}
          </div>
        </div>
        <div className="rowline">
          {data && (data.problems || []).length === 0
            ? <Pill tone="ok">state ok</Pill>
            : <Pill tone="alert">{(data?.problems || []).length} problem(s)</Pill>}
          <button className="btn" disabled={busy} onClick={() => refresh()}>Refresh</button>
        </div>
      </header>

      {err ? <div className="err"><b>Error:</b> {err}</div> : null}
      {msg ? <div className="ok">{msg}</div> : null}

      <nav className="tabs" role="tablist">
        {TABS.map(([id, label]) => (
          <button key={id} className="tab" role="tab" aria-selected={tab === id} onClick={() => setTab(id)}>
            {label}
          </button>
        ))}
      </nav>

      {!data ? <div className="muted">loading…</div> : (
        <>
          {tab === 'overview' && <Overview {...props} />}
          {tab === 'money' && <Money {...props} />}
          {tab === 'projects' && <Projects {...props} />}
          {tab === 'modules' && <Modules {...props} />}
          {tab === 'docs' && <Docs {...props} />}
          {tab === 'embeddings' && <Embeddings {...props} />}
          {tab === 'workload' && <Workload {...props} />}
          {tab === 'threads' && <Threads {...props} />}
          {tab === 'agents' && <Agents {...props} />}
          {tab === 'security' && <Security {...props} />}
          {tab === 'ledger' && <Ledger {...props} />}
        </>
      )}
    </div>
  );
}

/* ── Overview ─────────────────────────────────────────────────────────────── */

function Overview({ data }) {
  const m = data.money.month;
  const h = data.hours;
  const pending = (data.proposals || []).filter((p) => p.status === 'pending');
  const active = (data.threads || []).filter((t) => t.status === 'active');
  const next = [...(data.projects || [])]
    .filter((p) => ['active', 'ready', 'candidate', 'blocked'].includes(p.status))
    .sort((a, b) => stageIndex(data, a.stage) - stageIndex(data, b.stage) || String(a.id).localeCompare(String(b.id)));

  return (
    <div className="grid">
      <Card title="This month">
        <div className="kpis">
          <div className="kpi"><span className="kpi-n">{usd(m.net)}</span><span className="kpi-l">net · {usd(m.income)} in · {usd(m.expenses)} out</span></div>
          <div className="kpi"><span className="kpi-n">{h.month.toFixed(1)} h</span><span className="kpi-l">of the {h.line} h guard · {h.remaining_this_month} h left</span></div>
          <div className="kpi"><span className="kpi-n">{data.projects.length}</span><span className="kpi-l">projects · {(data.threads || []).length} threads</span></div>
          <div className="kpi"><span className="kpi-n">{pending.length}</span><span className="kpi-l">proposals awaiting the owner</span></div>
        </div>
        <div className={`bar ${h.over_line ? 'over' : ''}`}><div style={{ width: `${Math.min(100, h.line ? (h.month / h.line) * 100 : 0)}%` }} /></div>
        <div className="muted small">spandala: {data.spandala.nodes} nodes · {data.spandala.edges} edges · {data.spandala.tensions} tension(s)</div>
      </Card>

      <Card title="Signals">
        {data.signals.length === 0 ? <div className="muted small">nothing signals.</div> : (
          <div className="list">
            {data.signals.map((s) => (
              <div key={s.id} className="item">
                <Sev s={s.severity} /> <span className="small">{s.text}</span>
              </div>
            ))}
          </div>
        )}
      </Card>

      <Card title="Next actions — projects by stage" wide>
        <div className="wrap">
          <table>
            <thead><tr><th>id</th><th>stage</th><th>status</th><th>title</th><th>next action</th></tr></thead>
            <tbody>
              {next.map((p) => (
                <tr key={p.id}>
                  <td className="mono">{p.id}</td><td>{p.stage}</td><td>{p.status}</td>
                  <td>{p.title}</td><td>{p.next_action || <span className="muted">—</span>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <Card title="Threads in flight" wide>
        {active.length === 0 ? <div className="muted small">no active thread.</div> : (
          <div className="list">
            {active.map((t) => (
              <div key={t.id} className="item">
                <div className="head"><b>{t.id} · {t.title}</b><span className="muted small">{t.updated}</span></div>
                <div className="small">{t.next_action}</div>
              </div>
            ))}
          </div>
        )}
      </Card>
    </div>
  );
}

/* ── Money ────────────────────────────────────────────────────────────────── */

function Money({ data, run, busy }) {
  const cats = (data.budget?.categories || []).map((c) => c.name);
  const [form, setForm] = useState({
    direction: 'expense', amount: '', category: cats[0] || '', project: '', counterparty: '', method: '', receipt: '', note: '', date: isoDay(),
  });
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });
  const txs = [...(data.money.transactions || [])].sort((a, b) => String(b.date).localeCompare(String(a.date)) || String(b.id).localeCompare(String(a.id)));
  const submit = (e) => {
    e.preventDefault();
    run(() => postJSON('/api/tx', { ...form, amount: Number(form.amount) }), (r) => `added ${r.record.id} (${r.record.direction} ${usd(r.record.amount_usd)})`)
      .then(() => setForm({ ...form, amount: '', counterparty: '', method: '', receipt: '', note: '' }));
  };
  return (
    <div className="stack">
      <Card title="Add a transaction">
        <form className="row" onSubmit={submit}>
          <F label="direction"><select value={form.direction} onChange={set('direction')}><option>expense</option><option>income</option></select></F>
          <F label="amount USD"><input type="number" step="0.01" min="0" value={form.amount} onChange={set('amount')} required style={{ width: 110 }} /></F>
          <F label="category"><select value={form.category} onChange={set('category')}>{cats.map((c) => <option key={c}>{c}</option>)}</select></F>
          <F label="project"><select value={form.project} onChange={set('project')}><option value="">—</option>{data.projects.map((p) => <option key={p.id} value={p.id}>{p.id} {p.title}</option>)}</select></F>
          <F label="counterparty"><input value={form.counterparty} onChange={set('counterparty')} /></F>
          <F label="method"><input value={form.method} onChange={set('method')} style={{ width: 110 }} /></F>
          <F label="receipt"><input value={form.receipt} onChange={set('receipt')} style={{ width: 110 }} /></F>
          <F label="date"><input type="date" value={form.date} onChange={set('date')} /></F>
          <F label="note"><input value={form.note} onChange={set('note')} style={{ width: 220 }} /></F>
          <button className="btn primary" disabled={busy} type="submit">Add</button>
        </form>
        <div className="muted small">expenses and income are append-only records in books/TRANSACTIONS.jsonl · categories from books/BUDGET.yaml · nothing is filed or sent.</div>
      </Card>

      <Card title={`Transactions (${txs.length})`}>
        <div className="muted small">month net {usd(data.money.month.net)} · all time net {usd(data.money.all_time.net)}</div>
        <div className="wrap">
          <table>
            <thead><tr><th>id</th><th>date</th><th>dir</th><th className="num">USD</th><th>category</th><th>project</th><th>counterparty</th><th>method</th><th>receipt</th><th>note</th></tr></thead>
            <tbody>
              {txs.length === 0 ? <tr><td colSpan={10} className="muted">no transactions recorded yet — the honest state.</td></tr> : txs.map((t) => (
                <tr key={t.id}>
                  <td className="mono">{t.id}</td><td>{t.date}</td><td>{t.direction}</td>
                  <td className="num">{usd(t.amount_usd)}</td><td>{t.category}</td><td>{t.project}</td>
                  <td>{t.counterparty}</td><td>{t.method}</td><td>{t.receipt}</td><td>{t.note}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}

/* ── Projects ─────────────────────────────────────────────────────────────── */

function Projects({ data, run, busy }) {
  const list = [...data.projects].sort((a, b) => stageIndex(data, a.stage) - stageIndex(data, b.stage) || String(a.id).localeCompare(String(b.id)));
  return (
    <div className="stack">
      {list.map((p) => <ProjectCard key={p.id} p={p} data={data} run={run} busy={busy} />)}
    </div>
  );
}

function ProjectCard({ p, data, run, busy }) {
  const [status, setStatus] = useState(p.status);
  const [next, setNext] = useState(p.next_action || '');
  const [logText, setLogText] = useState('');
  useEffect(() => { setStatus(p.status); setNext(p.next_action || ''); }, [p.status, p.next_action]);

  return (
    <div className="item">
      <div className="head">
        <div><b>{p.id} · {p.title}</b> <span className="muted small">{p.slug} · {p.stage} · {p.locus?.join(',')}</span></div>
        <span className="muted small">updated {p.updated}</span>
      </div>
      {p.goal ? <div className="small muted">{p.goal}</div> : null}
      <div className="rowline" style={{ marginTop: 6 }}>
        <F label="status">
          <select value={status} onChange={(e) => setStatus(e.target.value)}>
            {(data.registry.statuses || []).map((s) => <option key={s}>{s}</option>)}
          </select>
        </F>
        <F label="next action" >
          <input value={next} onChange={(e) => setNext(e.target.value)} style={{ minWidth: 420 }} />
        </F>
        <button className="btn primary" disabled={busy} onClick={() => run(() => postJSON(`/api/projects/${p.id}/update`, { status, next_action: next }), `saved ${p.id}`)}>Save</button>
      </div>
      <div className="rowline" style={{ marginTop: 6 }}>
        <F label="append a log line">
          <input value={logText} onChange={(e) => setLogText(e.target.value)} style={{ minWidth: 420 }} placeholder="one line — what happened" />
        </F>
        <button className="btn" disabled={busy || !logText.trim()} onClick={() => { run(() => postJSON(`/api/projects/${p.id}/log`, { text: logText }), `logged ${p.id}`); setLogText(''); }}>Log</button>
      </div>
      {p.blocked_by?.length ? <div className="muted small">blocked by {p.blocked_by.join(', ')}</div> : null}
    </div>
  );
}

/* ── Workload ─────────────────────────────────────────────────────────────── */

function Workload({ data, run, busy }) {
  const h = data.hours;
  const kinds = ['build', 'delivery', 'admin', 'other'];
  const [form, setForm] = useState({ hours: '', project: '', kind: 'build', billable: false, note: '', date: isoDay() });
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.value });
  const entries = [...(h.entries || [])].sort((a, b) => String(b.date).localeCompare(String(a.date)) || String(b.id).localeCompare(String(a.id)));
  const byProject = useMemo(() => {
    const out = {};
    for (const e of entries) out[e.project || '—'] = (out[e.project || '—'] || 0) + num(e.hours);
    return Object.entries(out).sort((a, b) => b[1] - a[1]);
  }, [entries]);
  const submit = (e) => {
    e.preventDefault();
    run(() => postJSON('/api/hours', { ...form, hours: Number(form.hours) }), (r) => `logged ${r.record.id}: ${r.record.hours} h ${r.record.kind}`)
      .then(() => setForm({ ...form, hours: '', note: '' }));
  };
  return (
    <div className="stack">
      <Card title="Hours against the guard">
        <div className="rowline" style={{ gap: 16 }}>
          <b style={{ fontSize: '1.4rem' }}>{h.month.toFixed(1)} h</b>
          <span className="muted">this month of {h.line} h line{data.month ? ` · ${data.month}` : ''} · {h.remaining_this_month} h left · all time {h.all_time} h</span>
        </div>
        <div className={`bar ${h.over_line ? 'over' : ''}`}><div style={{ width: `${Math.min(100, h.line ? (h.month / h.line) * 100 : 0)}%` }} /></div>
        <div className="muted small">The 80 h/month guard: a guard, not a target. The hours ledger is books/HOURS.jsonl.</div>
        {byProject.length ? (
          <div className="rowline small muted" style={{ marginTop: 6 }}>
            {byProject.map(([k, v]) => <span key={k}>{k}: {v.toFixed(1)} h</span>)}
          </div>
        ) : null}
      </Card>

      <Card title="Log hours">
        <form className="row" onSubmit={submit}>
          <F label="hours"><input type="number" step="0.25" min="0" max="24" value={form.hours} onChange={set('hours')} required style={{ width: 90 }} /></F>
          <F label="project"><select value={form.project} onChange={set('project')}><option value="">—</option>{data.projects.map((p) => <option key={p.id} value={p.id}>{p.id} {p.title}</option>)}</select></F>
          <F label="kind"><select value={form.kind} onChange={set('kind')}>{kinds.map((k) => <option key={k}>{k}</option>)}</select></F>
          <F label="billable"><input type="checkbox" checked={form.billable} onChange={set('billable')} /></F>
          <F label="date"><input type="date" value={form.date} onChange={set('date')} /></F>
          <F label="note"><input value={form.note} onChange={set('note')} style={{ width: 260 }} /></F>
          <button className="btn primary" disabled={busy} type="submit">Log</button>
        </form>
      </Card>

      <Card title={`Hours entries (${entries.length})`}>
        <div className="wrap">
          <table>
            <thead><tr><th>id</th><th>date</th><th className="num">h</th><th>kind</th><th>project</th><th>billable</th><th>note</th></tr></thead>
            <tbody>
              {entries.length === 0 ? <tr><td colSpan={7} className="muted">no hours recorded yet.</td></tr> : entries.map((e) => (
                <tr key={e.id}><td className="mono">{e.id}</td><td>{e.date}</td><td className="num">{e.hours}</td><td>{e.kind}</td><td>{e.project}</td><td>{e.billable ? 'yes' : ''}</td><td>{e.note}</td></tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}

/* ── Threads ──────────────────────────────────────────────────────────────── */

const THREAD_GROUPS = ['active', 'open', 'paused', 'closed'];
const THREAD_STATUSES = ['open', 'active', 'paused', 'closed'];

function Threads({ data, run, busy }) {
  const all = data.threads || [];
  const [nf, setNf] = useState({ title: '', goal: '', next_action: '', resume: '', project: '', status: 'open' });
  const setN = (k) => (e) => setNf({ ...nf, [k]: e.target.value });
  const create = (e) => {
    e.preventDefault();
    run(() => postJSON('/api/threads', nf), (r) => `opened ${r.thread.id}`)
      .then(() => setNf({ title: '', goal: '', next_action: '', resume: '', project: '', status: 'open' }));
  };
  return (
    <div className="stack">
      <Card title="Open a thread">
        <form className="row" onSubmit={create}>
          <F label="title"><input value={nf.title} onChange={setN('title')} required style={{ minWidth: 260 }} /></F>
          <F label="goal"><input value={nf.goal} onChange={setN('goal')} style={{ minWidth: 260 }} /></F>
          <F label="next action"><input value={nf.next_action} onChange={setN('next_action')} style={{ minWidth: 260 }} /></F>
          <F label="resume"><input value={nf.resume} onChange={setN('resume')} style={{ minWidth: 220 }} /></F>
          <F label="project"><select value={nf.project} onChange={setN('project')}><option value="">—</option>{data.projects.map((p) => <option key={p.id} value={p.id}>{p.id}</option>)}</select></F>
          <F label="status"><select value={nf.status} onChange={setN('status')}>{THREAD_STATUSES.map((s) => <option key={s}>{s}</option>)}</select></F>
          <button className="btn primary" disabled={busy} type="submit">Open thread</button>
        </form>
        <div className="muted small">the thread ledger is threads/THREADS.yaml — every open line of work with its next action and where a cold session picks it up.</div>
      </Card>

      {THREAD_GROUPS.map((g) => {
        const rows = all.filter((t) => t.status === g);
        if (!rows.length) return null;
        return (
          <div key={g}>
            <h2>{g} <span className="muted small">({rows.length})</span></h2>
            <div className="stack">
              {rows.map((t) => <ThreadCard key={t.id} t={t} data={data} run={run} busy={busy} />)}
            </div>
          </div>
        );
      })}
    </div>
  );
}

function ThreadCard({ t, run, busy }) {
  const [status, setStatus] = useState(t.status);
  const [next, setNext] = useState(t.next_action || '');
  const [state, setState] = useState(t.state || '');
  const [note, setNote] = useState('');
  useEffect(() => { setStatus(t.status); setNext(t.next_action || ''); setState(t.state || ''); }, [t.status, t.next_action, t.state]);

  return (
    <div className="item">
      <div className="head">
        <div><b>{t.id} · {t.title}</b> {t.project ? <span className="muted small">· {t.project}</span> : null}</div>
        <span className="muted small">updated {t.updated}{t.closed ? ` · closed ${t.closed}` : ''}</span>
      </div>
      {t.goal ? <div className="small muted">goal: {t.goal}</div> : null}
      {t.resume ? <div className="small muted">resume: {t.resume}</div> : null}
      <div className="rowline" style={{ marginTop: 6 }}>
        <F label="status">
          <select value={status} onChange={(e) => setStatus(e.target.value)}>{THREAD_STATUSES.map((s) => <option key={s}>{s}</option>)}</select>
        </F>
        <F label="next action"><input value={next} onChange={(e) => setNext(e.target.value)} style={{ minWidth: 460 }} /></F>
        <button className="btn primary" disabled={busy} onClick={() => run(() => postJSON(`/api/threads/${t.id}/update`, { status, next_action: next }), `saved ${t.id}`)}>Save</button>
      </div>
      <div className="rowline" style={{ marginTop: 6 }}>
        <F label="state"><textarea value={state} onChange={(e) => setState(e.target.value)} style={{ minWidth: 460 }} rows={2} /></F>
        <button className="btn" disabled={busy} onClick={() => run(() => postJSON(`/api/threads/${t.id}/update`, { state }), `saved ${t.id} state`)}>Save state</button>
      </div>
      <div className="rowline" style={{ marginTop: 6 }}>
        <F label="log"><input value={note} onChange={(e) => setNote(e.target.value)} style={{ minWidth: 360 }} placeholder="a line of progress" /></F>
        <button className="btn" disabled={busy || !note.trim()} onClick={() => { run(() => postJSON(`/api/threads/${t.id}/log`, { text: note }), `logged ${t.id}`); setNote(''); }}>Log</button>
        {t.status !== 'closed' ? <button className="btn warn" disabled={busy} onClick={() => run(() => postJSON(`/api/threads/${t.id}/close`, { outcome: note || 'closed' }), `closed ${t.id}`)}>Close</button> : null}
      </div>
      {t.blockers?.length ? <div className="muted small">blockers: {t.blockers.join(', ')}</div> : null}
      {(t.log || []).length ? (
        <details style={{ marginTop: 4 }}>
          <summary className="small muted">log ({t.log.length})</summary>
          <ul className="small">{t.log.map((l, i) => <li key={i}>{l.date} — {l.text}</li>)}</ul>
        </details>
      ) : null}
    </div>
  );
}

/* ── Agents ───────────────────────────────────────────────────────────────── */

function Agents({ data, run, busy }) {
  const [agent, setAgent] = useState('steward');
  const [note, setNote] = useState('');
  const roster = data.roster || [];
  const pending = (data.proposals || []).filter((p) => p.status === 'pending');
  const recent = [...(data.proposals || [])].reverse().filter((p) => p.status !== 'pending').slice(0, 12);
  const runsList = [...(data.runs || [])].reverse();

  const fire = () => run(() => postJSON('/api/agents/run', { agent }), (r) => {
    if (r.run) return `${r.run.id} — ${r.run.status}${r.run.note ? ': ' + r.run.note : ''} · ${r.proposals?.length || 0} proposal(s)`;
    return 'done';
  });

  return (
    <div className="stack">
      <Card title="The roster">
        <div className="list">
          {roster.map((a) => (
            <div key={a.id} className="item">
              <div className="head"><b>{a.name} <span className="mono muted">({a.id})</span></b><span className="muted small">lens: {a.lens}</span></div>
              <div className="small muted">{a.role}</div>
            </div>
          ))}
        </div>
      </Card>

      <Card title="Run an agent">
        <div className="rowline">
          <F label="agent">
            <select value={agent} onChange={(e) => setAgent(e.target.value)}>
              {roster.map((a) => <option key={a.id} value={a.id}>{a.name} ({a.id})</option>)}
              <option value="all">all agents</option>
            </select>
          </F>
          <button className="btn primary" disabled={busy} onClick={fire}>{busy ? 'running…' : 'Run'}</button>
        </div>
        <div className="muted small">an agent reads the state and drafts proposals — it never writes state; the owner accepts or rejects below. The model is called through the loopback gateway; the run is recorded in agents/RUNS.yaml.</div>
      </Card>

      <Card title={`Proposals awaiting the owner (${pending.length})`}>
        {pending.length === 0 ? <div className="muted small">nothing pending — run an agent to draft proposals.</div> : (
          <div className="list">
            {pending.map((p) => (
              <div key={p.id} className="item">
                <div className="head"><b>{p.id} · {p.kind}{p.project ? ` · ${p.project}` : ''}</b><span className="muted small">{p.agent} · {p.run}</span></div>
                <div className="small">{p.text}</div>
                {p.rationale ? <div className="small muted">why: {p.rationale}</div> : null}
                <div className="rowline" style={{ marginTop: 6 }}>
                  <input value={note} onChange={(e) => setNote(e.target.value)} placeholder="decision note (optional)" style={{ minWidth: 260 }} />
                  <button className="btn primary" disabled={busy} onClick={() => run(() => postJSON(`/api/proposals/${p.id}/decision`, { decision: 'accepted', note }), `accepted ${p.id}`)}>Accept</button>
                  <button className="btn warn" disabled={busy} onClick={() => run(() => postJSON(`/api/proposals/${p.id}/decision`, { decision: 'rejected', note }), `rejected ${p.id}`)}>Reject</button>
                </div>
              </div>
            ))}
          </div>
        )}
      </Card>

      <Card title="Recent decisions">
        {recent.length === 0 ? <div className="muted small">no decisions yet.</div> : (
          <div className="wrap"><table>
            <thead><tr><th>id</th><th>agent</th><th>kind</th><th>project</th><th>text</th><th>status</th><th>note</th></tr></thead>
            <tbody>{recent.map((p) => (
              <tr key={p.id}><td className="mono">{p.id}</td><td>{p.agent}</td><td>{p.kind}</td><td>{p.project}</td><td>{p.text}</td><td>{p.status}</td><td>{p.decision_note}</td></tr>
            ))}</tbody>
          </table></div>
        )}
      </Card>

      <Card title={`Runs (${runsList.length})`}>
        {runsList.length === 0 ? <div className="muted small">no runs yet.</div> : (
          <div className="wrap"><table>
            <thead><tr><th>id</th><th>at</th><th>agent</th><th>model</th><th>status</th><th>proposals</th><th>note</th></tr></thead>
            <tbody>{runsList.map((r) => (
              <tr key={r.id}><td className="mono">{r.id}</td><td>{r.at}</td><td>{r.agent}</td><td>{r.model}</td><td>{r.status}</td><td>{(r.proposals || []).join(', ')}</td><td>{r.note}</td></tr>
            ))}</tbody>
          </table></div>
        )}
      </Card>
    </div>
  );
}

/* ── Security ─────────────────────────────────────────────────────────────── */

function Security({ data }) {
  const risks = [...(data.risks || [])].sort((a, b) => String(a.id).localeCompare(String(b.id)));
  const open = risks.filter((r) => r.status === 'open');
  const high = open.filter((r) => ['critical', 'high'].includes(r.severity));
  return (
    <div className="stack">
      <Card title="Risk register (security/RISK-REGISTER.yaml)">
        <div className="rowline" style={{ gap: 14 }}>
          <Pill tone={high.length ? 'alert' : 'ok'}>{high.length} open high</Pill>
          <span className="muted small">{open.length} open / {risks.length} total · policy drafts in security/ (owner adoption pending)</span>
        </div>
        <div className="wrap" style={{ marginTop: 8 }}>
          <table>
            <thead><tr><th>id</th><th>severity</th><th>status</th><th>title</th><th>owner</th><th>mitigation</th><th>review</th></tr></thead>
            <tbody>{risks.map((r) => (
              <tr key={r.id}>
                <td className="mono">{r.id}</td><td><Sev s={r.severity} /></td><td>{r.status}</td>
                <td>{r.title}</td><td>{r.owner}</td><td className="small">{r.mitigation}</td><td>{r.review_on}</td>
              </tr>
            ))}</tbody>
          </table>
        </div>
        <div className="muted small" style={{ marginTop: 6 }}>
          Evidence and the full statements are in security/RISK-REGISTER.yaml; the policy is security/CYBERSECURITY-POLICY.md (draft v0.1, owner review).
        </div>
      </Card>
    </div>
  );
}

/* ── Ledger ───────────────────────────────────────────────────────────────── */

function Ledger({ data }) {
  const l = data.ledger || {};
  return (
    <div className="stack">
      <Card title="Offers">
        <div className="wrap"><table>
          <thead><tr><th>id</th><th>what</th><th>buyer class</th><th>price</th><th>status</th></tr></thead>
          <tbody>{(l.offers || []).map((o) => (
            <tr key={o.id}><td className="mono">{o.id}</td><td>{o.what}</td><td>{o.buyer_class}</td><td>{o.price}</td><td>{o.status}</td></tr>
          ))}</tbody>
        </table></div>
      </Card>

      <Card title="Funding routes">
        <div className="wrap"><table>
          <thead><tr><th>id</th><th>name</th><th>status</th><th>blocker</th><th>next</th></tr></thead>
          <tbody>{(l.funding_routes || []).map((r) => (
            <tr key={r.id}><td className="mono">{r.id}</td><td>{r.name}</td><td>{r.status}</td><td>{r.blocker || ''}</td><td>{r.next_action || ''}</td></tr>
          ))}</tbody>
        </table></div>
      </Card>

      <Card title="Open questions">
        <div className="wrap"><table>
          <thead><tr><th>id</th><th>question</th><th>blocks</th><th>note</th></tr></thead>
          <tbody>{(l.open_questions || []).map((q) => (
            <tr key={q.id}><td className="mono">{q.id}</td><td>{q.question}</td><td>{q.blocks}</td><td className="small">{q.note || q.owner_action || ''}</td></tr>
          ))}</tbody>
        </table></div>
      </Card>

      <Card title="Recent decisions">
        <div className="wrap"><table>
          <thead><tr><th>date</th><th>decision</th><th>rationale</th></tr></thead>
          <tbody>{[...(l.decisions || [])].reverse().slice(0, 15).map((d, i) => (
            <tr key={i}><td>{d.date}</td><td>{d.decision || d.note}</td><td className="small">{d.rationale || ''}</td></tr>
          ))}</tbody>
        </table></div>
      </Card>
    </div>
  );
}

/* ── Modules — the BOS registry (GET /api/v1/modules over Postgres schema bos) ── */

function Modules() {
  const [list, setList] = useState(null);
  const [err, setErr] = useState(null);
  const [q, setQ] = useState('');
  const [kind, setKind] = useState('');
  const [status, setStatus] = useState('');
  const [sel, setSel] = useState(null);
  const [detail, setDetail] = useState(null);
  const [dErr, setDErr] = useState(null);
  const [closed, setClosed] = useState({});

  const load = useCallback(async () => {
    try { const r = await getJSON('/api/v1/modules'); setList(r.modules || []); setErr(null); }
    catch (e) { setErr(String(e.message || e)); }
  }, []);
  useEffect(() => { load(); }, [load]);

  useEffect(() => {
    if (!sel) { setDetail(null); setDErr(null); return undefined; }
    let alive = true;
    setDetail(null); setDErr(null);
    getJSON('/api/v1/modules/' + encodeURIComponent(sel))
      .then((r) => { if (alive) setDetail(r); })
      .catch((e) => { if (alive) setDErr(String(e.message || e)); });
    return () => { alive = false; };
  }, [sel]);

  const kinds = useMemo(() => [...new Set((list || []).map((m) => m.kind))].sort(), [list]);
  const statuses = useMemo(() => [...new Set((list || []).map((m) => m.status))].sort(), [list]);
  const needle = q.trim().toLowerCase();
  const rows = (list || []).filter((m) =>
    (!kind || m.kind === kind) && (!status || m.status === status) &&
    (!needle || `${m.id} ${m.title} ${m.summary || ''}`.toLowerCase().includes(needle)));
  const tree = useMemo(() => {
    const g = {};
    for (const m of rows) (g[m.namespace] = g[m.namespace] || []).push(m);
    return Object.keys(g).sort().map((ns) => [ns, g[ns].slice().sort((a, b) => a.id.localeCompare(b.id))]);
  }, [rows]);

  return (
    <div className="split">
      <div className="tree">
        <div className="tree-head">
          <div className="eyebrow">Modules</div>
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="filter id, title, summary" style={{ width: '100%' }} />
          <div className="rowline" style={{ marginTop: 4 }}>
            <select value={kind} onChange={(e) => setKind(e.target.value)}>
              <option value="">all kinds</option>{kinds.map((k) => <option key={k}>{k}</option>)}
            </select>
            <select value={status} onChange={(e) => setStatus(e.target.value)}>
              <option value="">all status</option>{statuses.map((k) => <option key={k}>{k}</option>)}
            </select>
          </div>
          <div className="muted small">{list ? `${rows.length} of ${list.length}` : 'loading…'}</div>
        </div>
        {err ? <div className="err">{err}</div> : null}
        {tree.map(([ns, ms]) => (
          <div key={ns} className="tgroup">
            <button className="tgroup-btn" onClick={() => setClosed({ ...closed, [ns]: !closed[ns] })}>
              {closed[ns] ? '▸' : '▾'} <b>{ns}</b> <span className="muted small">({ms.length})</span>
            </button>
            {!closed[ns] && ms.map((m) => (
              <button key={m.id} className={`tnode ${sel === m.id ? 'on' : ''}`} onClick={() => setSel(m.id)} title={m.title}>
                <span className="mono">{m.id}</span>
                <span className="muted small">{m.kind} · {m.status}</span>
              </button>
            ))}
          </div>
        ))}
      </div>
      <div className="pane">
        {!sel ? (
          <div className="muted small">
            Pick a module in the tree — its page opens here: threads, risks, edges, decisions,
            ledger entries, artifacts, freshness.
          </div>
        ) : null}
        {sel ? <ModulePage id={sel} detail={detail} err={dErr} /> : null}
      </div>
    </div>
  );
}

function ModulePage({ id, detail, err }) {
  if (err) return <div className="err"><b>Error:</b> {err}</div>;
  if (!detail) return <div className="muted small">loading {id}…</div>;
  const m = detail.module;
  if (!m) return <div className="muted small">no module {id}</div>;
  const st = detail.status || {};
  return (
    <div className="stack">
      <div className="item">
        <div className="head">
          <div>
            <span className="mono"><b>{m.id}</b></span>{' '}
            <Pill>{m.kind}</Pill>{' '}
            <Pill tone={m.status === 'active' ? 'ok' : m.status === 'retired' ? 'alert' : ''}>{m.status}</Pill>
          </div>
          <span className="muted small">{m.source} · {m.repo || '—'}</span>
        </div>
        <h2 style={{ marginTop: 6 }}>{m.title}</h2>
        {m.summary ? <div className="small">{m.summary}</div> : null}
        <div className="muted small mono" style={{ marginTop: 4 }}>
          {[m.canonical_ref, m.path].filter(Boolean).join(' · ')}
        </div>
        {m.tags?.length ? <div className="muted small">tags: {m.tags.join(', ')}</div> : null}
        {m.provides?.length ? <div className="muted small">provides: {m.provides.join(', ')}</div> : null}
        {m.docs?.length ? <div className="muted small">docs: {m.docs.join(', ')}</div> : null}
        <div className="kpis" style={{ marginTop: 10 }}>
          <div className="kpi"><span className="kpi-n">{st.open_threads ?? 0}</span><span className="kpi-l">open threads</span></div>
          <div className="kpi"><span className="kpi-n">{st.open_high_risks ?? 0}</span><span className="kpi-l">open high risks</span></div>
          <div className="kpi"><span className="kpi-n">{detail.artifacts?.count ?? 0}</span><span className="kpi-l">artifacts</span></div>
          <div className="kpi"><span className="kpi-n">{(detail.ledger_entries || []).length}</span><span className="kpi-l">ledger entries</span></div>
        </div>
        <div className="muted small" style={{ marginTop: 6 }}>
          {detail.freshness
            ? `freshness: ${detail.freshness.source} · as of ${detail.freshness.as_of} · ${detail.freshness.ok ? 'ok' : 'errors'} · digest ${String(detail.freshness.source_digest || '').slice(0, 12)}`
            : 'no freshness row'}
        </div>
      </div>

      {(detail.threads || []).length ? (
        <Card title="Threads">
          <div className="wrap"><table>
            <thead><tr><th>id</th><th>status</th><th>title</th><th>next action</th><th>updated</th></tr></thead>
            <tbody>{detail.threads.map((t) => (
              <tr key={t.id}><td className="mono">{t.id}</td><td>{t.status}</td><td>{t.title}</td><td className="small">{t.next_action || ''}</td><td>{t.updated || ''}</td></tr>
            ))}</tbody>
          </table></div>
        </Card>
      ) : null}

      {(detail.risks || []).length ? (
        <Card title="Risks">
          <div className="wrap"><table>
            <thead><tr><th>id</th><th>severity</th><th>status</th><th>title</th><th>review</th></tr></thead>
            <tbody>{detail.risks.map((r) => (
              <tr key={r.id}><td className="mono">{r.id}</td><td><Sev s={r.severity} /></td><td>{r.status}</td><td>{r.title}</td><td>{r.review_on || ''}</td></tr>
            ))}</tbody>
          </table></div>
        </Card>
      ) : null}

      {(detail.edges_out || []).length || (detail.edges_in || []).length ? (
        <Card title="Edges">
          <div className="wrap"><table>
            <thead><tr><th>from</th><th>relation</th><th>to</th><th>provenance</th></tr></thead>
            <tbody>
              {(detail.edges_out || []).map((e, i) => (
                <tr key={`o${i}`}><td className="mono">{m.id}</td><td>{e.relation}</td><td className="mono">{e.to} <span className="muted small">{e.title || ''}</span></td><td className="small muted">{e.provenance || ''}</td></tr>
              ))}
              {(detail.edges_in || []).map((e, i) => (
                <tr key={`i${i}`}><td className="mono">{e.from} <span className="muted small">{e.title || ''}</span></td><td>{e.relation}</td><td className="mono">{m.id}</td><td className="small muted">{e.provenance || ''}</td></tr>
              ))}
            </tbody>
          </table></div>
        </Card>
      ) : null}

      {(detail.decisions || []).length ? (
        <Card title="Decisions">
          <div className="wrap"><table>
            <thead><tr><th>date</th><th>id</th><th>decision</th><th>status</th></tr></thead>
            <tbody>{detail.decisions.map((d) => (
              <tr key={d.id}><td>{d.date || ''}</td><td className="mono">{d.id}</td><td>{d.decision}</td><td>{d.status || ''}</td></tr>
            ))}</tbody>
          </table></div>
        </Card>
      ) : null}

      {(detail.ledger_entries || []).length ? (
        <Card title={`Ledger entries (${detail.ledger_entries.length})`}>
          <div className="wrap"><table>
            <thead><tr><th>ledger</th><th>id</th><th>title</th><th>status</th><th>date</th></tr></thead>
            <tbody>{detail.ledger_entries.map((l) => (
              <tr key={l.key}><td>{l.ledger}</td><td className="mono">{l.entry_id}</td><td className="small">{l.title}</td><td>{l.status || ''}</td><td>{l.date || ''}</td></tr>
            ))}</tbody>
          </table></div>
        </Card>
      ) : null}

      {(detail.artifacts?.sample || []).length ? (
        <Card title={`Artifacts — ${detail.artifacts.count} (first ${detail.artifacts.sample.length})`}>
          <div className="wrap"><table>
            <thead><tr><th>path</th><th>kind</th><th>sha256</th></tr></thead>
            <tbody>{detail.artifacts.sample.map((a) => (
              <tr key={a.id}><td className="mono small">{a.path}</td><td>{a.kind}</td><td className="mono small muted">{String(a.sha256 || '').slice(0, 16)}</td></tr>
            ))}</tbody>
          </table></div>
        </Card>
      ) : null}
    </div>
  );
}

/* ── Docs — the documentation index (LanceDB sidecar, /api/v1/docs) ───────── */

function Docs() {
  const [state, setState] = useState(null);
  const [list, setList] = useState(null);
  const [err, setErr] = useState(null);
  const [q, setQ] = useState('');
  const [filter, setFilter] = useState('');
  const [results, setResults] = useState(null);
  const [searching, setSearching] = useState(false);
  const [sel, setSel] = useState(null);
  const [doc, setDoc] = useState(null);
  const [dErr, setDErr] = useState(null);
  const [closed, setClosed] = useState({});

  useEffect(() => {
    getJSON('/api/v1/docs/state').then(setState).catch((e) => setErr(String(e.message || e)));
    getJSON('/api/v1/docs/list').then((r) => setList(r.docs || [])).catch((e) => setErr(String(e.message || e)));
  }, []);

  useEffect(() => {
    if (!sel) { setDoc(null); setDErr(null); return undefined; }
    let alive = true;
    setDoc(null); setDErr(null);
    getJSON('/api/v1/docs/doc?id=' + encodeURIComponent(sel))
      .then((r) => { if (alive) setDoc(r); })
      .catch((e) => { if (alive) setDErr(String(e.message || e)); });
    return () => { alive = false; };
  }, [sel]);

  const fl = filter.trim().toLowerCase();
  const rows = (list || []).filter((d) => !fl || `${d.doc_id} ${d.path || ''}`.toLowerCase().includes(fl));
  const tree = useMemo(() => {
    const out = {};
    for (const d of rows) {
      const ns = d.namespace || '—';
      const k = d.doc_kind || 'doc';
      out[ns] = out[ns] || {};
      (out[ns][k] = out[ns][k] || []).push(d);
    }
    return Object.keys(out).sort().map((ns) => {
      const kinds = Object.keys(out[ns]).sort().map((k) => {
        const list = out[ns][k].slice().sort((a, b) => String(a.path || '').localeCompare(String(b.path || '')));
        return [k, list];
      });
      return [ns, kinds];
    });
  }, [rows]);

  const search = async (e) => {
    e.preventDefault();
    if (!q.trim()) return;
    setSearching(true); setErr(null);
    try {
      const r = await getJSON('/api/v1/docs/search?limit=12&q=' + encodeURIComponent(q));
      setSel(null);
      setResults(r.results || []);
    } catch (e2) { setErr(String(e2.message || e2)); }
    setSearching(false);
  };

  return (
    <div className="stack">
      <Card title="Documentation index — LanceDB sidecar">
        {state ? (
          <div className="rowline" style={{ gap: 16 }}>
            <b>{state.documents} docs</b>
            <span className="muted small">{state.chunks} chunks · {state.model} · {state.dim}-d</span>
          </div>
        ) : <div className="muted small">loading index state…</div>}
        <form className="row" onSubmit={search}>
          <F label="search the docs (semantic)">
            <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="e.g. how does the bos registry sync work" style={{ minWidth: 340 }} />
          </F>
          <button className="btn primary" disabled={searching} type="submit">{searching ? 'searching…' : 'Search'}</button>
          {results ? <button className="btn" type="button" onClick={() => setResults(null)}>clear results</button> : null}
        </form>
        {err ? <div className="err"><b>Error:</b> {err}</div> : null}
      </Card>

      <div className="split">
        <div className="tree">
          <div className="tree-head">
            <div className="eyebrow">Docs</div>
            <input value={filter} onChange={(e) => setFilter(e.target.value)} placeholder="filter path or doc id" style={{ width: '100%' }} />
            <div className="muted small">{list ? `${rows.length} of ${list.length} documents` : 'loading…'}</div>
          </div>
          {tree.map(([ns, kinds]) => (
            <div key={ns} className="tgroup">
              <button className="tgroup-btn" onClick={() => setClosed({ ...closed, [ns]: !closed[ns] })}>
                {closed[ns] ? '▸' : '▾'} <b>{ns}</b> <span className="muted small">({kinds.reduce((a, k) => a + k[1].length, 0)})</span>
              </button>
              {!closed[ns] && kinds.map(([k, ds]) => {
                const key = ns + '/' + k;
                return (
                  <div key={key}>
                    <button className="tgroup-btn" style={{ paddingLeft: 14 }} onClick={() => setClosed({ ...closed, [key]: !closed[key] })}>
                      {closed[key] ? '▸' : '▾'} {k} <span className="muted small">({ds.length})</span>
                    </button>
                    {!closed[key] && ds.map((d) => (
                      <button key={d.doc_id} className={`tnode ${sel === d.doc_id ? 'on' : ''}`} style={{ paddingLeft: 22 }} onClick={() => setSel(d.doc_id)} title={d.doc_id}>
                        <span className="mono">{d.path || d.doc_id}</span>
                        <span className="muted small">{d.chunks} chunks</span>
                      </button>
                    ))}
                  </div>
                );
              })}
            </div>
          ))}
        </div>
        <div className="pane">
          {sel ? <DocView id={sel} doc={doc} err={dErr} onClose={() => setSel(null)} /> : (
            results ? (
              <Card title={`Search results (${results.length})`}>
                {results.length === 0 ? <div className="muted small">no result.</div> : (
                  <div className="list">
                    {results.map((r, i) => (
                      <div key={i} className="item">
                        <div className="head">
                          <button className="btn sm" onClick={() => setSel(r.doc_id)}>{r.doc_id}</button>
                          <span className="muted small">score {r.score} · {r.doc_kind}{r.record_id ? ' · ' + r.record_id : ''}</span>
                        </div>
                        {r.heading ? <div className="small muted">{r.heading}</div> : null}
                        <div className="small">{r.text}</div>
                      </div>
                    ))}
                  </div>
                )}
              </Card>
            ) : (
              <div className="muted small">
                Pick a document in the tree — its sections (chunks) open here. Search runs a semantic query
                over all {state ? state.documents : '…'} documents.
              </div>
            )
          )}
        </div>
      </div>
    </div>
  );
}

function DocView({ id, doc, err, onClose }) {
  if (err) return <div className="err"><b>Error:</b> {err}</div>;
  if (!doc) return <div className="muted small">loading {id}…</div>;
  return (
    <div className="stack">
      <div className="item">
        <div className="head">
          <span className="mono"><b>{doc.doc.doc_id}</b></span>
          <button className="btn sm" onClick={onClose}>close</button>
        </div>
        <div className="muted small">{doc.doc.namespace} · {doc.doc.doc_kind} · {doc.doc.chunks} chunks · {doc.doc.path}</div>
      </div>
      {doc.chunks.map((c, i) => (
        <div key={i} className="item">
          <div className="small muted">
            {c.heading || '—'}{c.source_kind === 'mermaid' ? ' · mermaid' : ''}{c.record_id ? ' · ' + c.record_id : ''}
          </div>
          <pre className="pre">{c.text}</pre>
        </div>
      ))}
    </div>
  );
}

/* ── Embeddings — the index state, staleness, and reindex (D3) ───────────── */

function Embeddings() {
  const [state, setState] = useState(null);
  const [check, setCheck] = useState(null);
  const [ri, setRi] = useState(null);
  const [err, setErr] = useState(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      setState(await getJSON('/api/v1/docs/state'));
      setCheck(await getJSON('/api/v1/docs/check'));
      setRi(await getJSON('/api/v1/docs/reindex'));
      setErr(null);
    } catch (e) { setErr(String(e.message || e)); }
  }, []);

  useEffect(() => { load(); }, [load]);

  useEffect(() => {
    if (!ri || !ri.running) return undefined;
    const t = setInterval(load, 3000);
    return () => clearInterval(t);
  }, [ri, load]);

  const start = async () => {
    setBusy(true); setErr(null);
    try { setRi(await postJSON('/api/v1/docs/reindex', {})); await load(); }
    catch (e) { setErr(String(e.message || e)); }
    setBusy(false);
  };

  const bySource = {};
  for (const s of (state && state.sources) || []) bySource[s.source] = s;
  const checks = (check && check.sources) || [];

  return (
    <div className="stack">
      <Card title="Embedding index — LanceDB sidecar">
        {state ? (
          <div className="rowline" style={{ gap: 16 }}>
            <b>{state.documents} docs</b>
            <span className="muted small">{state.chunks} chunks · {state.model} · {state.dim}-d</span>
            {check ? (check.ok ? <Pill tone="ok">index fresh</Pill> : <Pill tone="alert">{check.stale} source(s) stale</Pill>) : null}
          </div>
        ) : <div className="muted small">loading…</div>}
        <div className="rowline" style={{ marginTop: 8 }}>
          <button className="btn" disabled={busy} onClick={load}>Check now</button>
          <button className="btn primary" disabled={busy || (ri && ri.running)} onClick={start}>{ri && ri.running ? 'reindexing…' : 'Reindex'}</button>
          {ri ? (
            <span className="muted small">
              {ri.running ? `running since ${ri.started_at}` : ri.finished_at ? `last run finished ${ri.finished_at}` : 'no run in this process'}
              {ri.error ? ` · error: ${ri.error}` : ''}
              {ri.result ? ` · updated ${ri.result.updated_docs} docs, +${ri.result.chunks_added} chunks` : ''}
            </span>
          ) : null}
        </div>
        {err ? <div className="err">{err}</div> : null}
      </Card>

      <Card title="Sources">
        <div className="wrap"><table>
          <thead><tr><th>source</th><th>state</th><th className="num">docs</th><th className="num">indexed</th><th className="num">chunks</th><th>digest</th><th>as of</th></tr></thead>
          <tbody>
            {checks.length === 0 ? <tr><td colSpan={7} className="muted">no sources</td></tr> : checks.map((c) => {
              const s = bySource[c.source] || {};
              return (
                <tr key={c.source}>
                  <td className="mono">{c.source}</td>
                  <td><Pill tone={c.state === 'fresh' ? 'ok' : 'alert'}>{c.state}</Pill></td>
                  <td className="num">{c.documents}</td>
                  <td className="num">{c.indexed == null ? '—' : c.indexed}</td>
                  <td className="num">{c.chunks == null ? (s.chunks == null ? '—' : s.chunks) : c.chunks}</td>
                  <td className="mono small">{c.digest}</td>
                  <td className="small">{s.as_of || ''}</td>
                </tr>
              );
            })}
          </tbody>
        </table></div>
        <div className="muted small">
          the index is the LanceDB sidecar over bos/docs-sources.yaml — built by tools/docs_index.py, read by /api/v1/docs.
          Strictly project-management docs; the Postgres document_engine RAG is not touched.
        </div>
      </Card>
    </div>
  );
}

export { Modules, Docs, Embeddings, ModulePage };
