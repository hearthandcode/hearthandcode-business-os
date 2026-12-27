// The OS shell — apps and modules as icons, windows docked to anchor points.
import { useCallback, useEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { getJSON } from './api.js';
import { Modules, Docs, Embeddings, ModulePage } from './App.jsx';
import './tokens.css';
import './styles.css';
import './os.css';

const APPS = [
  { id: 'launcher', title: 'Launcher', icon: '⊞' },
  { id: 'modules', title: 'Modules', icon: '▦' },
  { id: 'docs', title: 'Docs', icon: '▤' },
  { id: 'embeddings', title: 'Embeddings', icon: '◈' },
];
const KIND_ICON = { project: '▣', seam: '⇄', service: '⚙', domain: '✦', agent: '✧', ledger: '≣' };
const ZONES = ['left', 'center', 'right', 'bottom'];
const DOCK_BTN = { left: '◧', center: '▣', right: '◨', bottom: '▁' };

function Launcher({ onOpen }) {
  const [list, setList] = useState(null);
  const [q, setQ] = useState('');
  useEffect(() => {
    getJSON('/api/v1/modules').then((r) => setList(r.modules || [])).catch(() => setList([]));
  }, []);
  const rows = (list || []).filter((m) => !q || `${m.id} ${m.title}`.toLowerCase().includes(q.toLowerCase()));
  return (
    <div className="os-launcher">
      <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="filter modules" style={{ width: '100%' }} />
      <div className="os-tiles">
        {list && list.length === 0 ? <div className="muted small">no module yet — sync a source first (tools/bos_sync.py)</div> : null}
        {rows.map((m) => (
          <button key={m.id} className="os-tile" onClick={() => onOpen(m)} title={m.title}>
            <span className="os-tile-ico">{KIND_ICON[m.kind] || '▣'}</span>
            <span className="os-tile-id mono">{m.id}</span>
            <span className="muted small">{m.kind}</span>
          </button>
        ))}
      </div>
    </div>
  );
}

function ModuleWindow({ id }) {
  const [detail, setDetail] = useState(null);
  const [err, setErr] = useState(null);
  useEffect(() => {
    let alive = true;
    setDetail(null); setErr(null);
    getJSON('/api/v1/modules/' + encodeURIComponent(id))
      .then((r) => { if (alive) setDetail(r); })
      .catch((e) => { if (alive) setErr(String(e.message || e)); });
    return () => { alive = false; };
  }, [id]);
  return <ModulePage id={id} detail={detail} err={err} />;
}

function OsShell() {
  const [wins, setWins] = useState([]);
  const zc = useRef(1);
  const nextZ = () => ++zc.current;

  const openWindow = useCallback((w) => {
    setWins((ws) => {
      if (ws.some((x) => x.id === w.id)) return ws.map((x) => (x.id === w.id ? { ...x, z: nextZ() } : x));
      return [...ws, { ...w, z: nextZ() }];
    });
  }, []);
  const openApp = useCallback((a) => openWindow(
    { id: 'app:' + a.id, app: a.id, title: a.title, icon: a.icon, zone: 'center' }), [openWindow]);
  const openModule = useCallback((m) => openWindow(
    { id: 'mod:' + m.id, moduleId: m.id, title: m.id, icon: KIND_ICON[m.kind] || '▣', zone: 'center' }), [openWindow]);
  const dockWin = useCallback((id, zone) => setWins((ws) => ws.map((w) => (w.id === id ? { ...w, zone, z: nextZ() } : w))), []);
  const focusWin = useCallback((id) => setWins((ws) => ws.map((w) => (w.id === id ? { ...w, z: nextZ() } : w))), []);
  const closeWin = useCallback((id) => setWins((ws) => ws.filter((w) => w.id !== id)), []);

  const zone = (z) => wins.filter((w) => w.zone === z).sort((a, b) => (a.z || 0) - (b.z || 0));

  return (
    <div className="os">
      <header className="os-bar">
        <span className="os-brand">◈ Hearth &amp; Code OS</span>
        {APPS.map((a) => (
          <button key={a.id} className="os-appbtn" onClick={() => openApp(a)} title={a.title}>
            <span className="os-ico">{a.icon}</span>{a.title}
          </button>
        ))}
        <span className="os-grow" />
        <span className="muted small">dock a window: ◧ left · ▣ center · ◨ right · ▁ bottom</span>
        <a className="os-link small" href="./index.html">classic desk</a>
      </header>
      <div className="os-zones">
        {ZONES.map((z) => (
          <section key={z} className={`os-zone os-zone-${z}`}>
            <div className="os-zone-label">{z}</div>
            {zone(z).length === 0 ? <div className="os-empty muted small">dock a window here</div> : null}
            {zone(z).map((w) => (
              <div key={w.id} className="os-win" style={{ zIndex: w.z }} onMouseDown={() => focusWin(w.id)}>
                <div className="os-win-bar">
                  <span className="os-ico">{w.icon}</span>
                  <span className="os-win-title mono">{w.title}</span>
                  <span className="os-win-acts">
                    {ZONES.map((t) => (
                      <button key={t} className={`os-dockbtn ${w.zone === t ? 'on' : ''}`} title={`dock ${t}`}
                              onClick={(e) => { e.stopPropagation(); dockWin(w.id, t); }}>{DOCK_BTN[t]}</button>
                    ))}
                    <button className="os-dockbtn" title="close" onClick={(e) => { e.stopPropagation(); closeWin(w.id); }}>✕</button>
                  </span>
                </div>
                <div className="os-win-body">
                  {w.app === 'launcher' ? <Launcher onOpen={openModule} />
                    : w.app === 'modules' ? <Modules />
                    : w.app === 'docs' ? <Docs />
                    : w.app === 'embeddings' ? <Embeddings />
                    : w.moduleId ? <ModuleWindow id={w.moduleId} />
                    : null}
                </div>
              </div>
            ))}
          </section>
        ))}
      </div>
    </div>
  );
}

createRoot(document.getElementById('root')).render(<OsShell />);
