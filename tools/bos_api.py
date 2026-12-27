#!/usr/bin/env python3
"""bos_api.py — the /api/v1 read surface: the BOS registry over Postgres schema `bos`.

Called by tools/biz_surface.py (the desk API on 127.0.0.1:5292) for every
GET /api/v1/... path. Read-only: every query is a SELECT over schema bos; the
only writes to bos.events come from the desk's write routes (biz_surface._ev)
and the sync (bos_sync).

    GET /api/v1/health
    GET /api/v1/modules?kind=&status=&namespace=&q=&limit=
    GET /api/v1/modules/<id>            (the id may contain slashes; URL-encode them)
    GET /api/v1/threads?module=&status=&q=
    GET /api/v1/threads/<id>
    GET /api/v1/risks?status=&module=
    GET /api/v1/decisions?limit=
    GET /api/v1/ledger?module=&ledger=&q=&limit=
    GET /api/v1/events?since=&kind=&limit=
    GET /api/v1/search?q=
    GET /api/v1/freshness

(/api/v1/state is served by biz_surface itself: the /api/state shape.)

The design is design/AGENT-API.md — the actor header and the capability split
(agents propose, the owner decides) arrive in P3.
"""

from __future__ import annotations

from pathlib import Path
from urllib.parse import unquote

import yaml

from bos_db import json_query, lit

APPS_FILE = Path(__file__).resolve().parent.parent / "bos" / "apps.yaml"

LIMIT_MAX = 1000


def _int(v, default, lo=1, hi=LIMIT_MAX):
    try:
        return max(lo, min(hi, int(v)))
    except (TypeError, ValueError):
        return default


def _like(q: str) -> str:
    """A safe ILIKE pattern for a user string."""
    s = str(q).replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{s}%"


def _ok(obj: dict, code: int = 200):
    return code, {"ok": True, **obj}


# ── reads ────────────────────────────────────────────────────────────────────

def health():
    row = json_query("""
SELECT json_build_object(
  'service', 'bos-registry',
  'schema', 'bos',
  'modules', (SELECT count(*) FROM bos.modules),
  'edges', (SELECT count(*) FROM bos.module_edges),
  'threads', (SELECT count(*) FROM bos.threads),
  'risks', (SELECT count(*) FROM bos.risks),
  'decisions', (SELECT count(*) FROM bos.decisions),
  'ledger_entries', (SELECT count(*) FROM bos.ledger_entries),
  'artifacts', (SELECT count(*) FROM bos.artifacts),
  'events', (SELECT count(*) FROM bos.events),
  'sources', (SELECT coalesce(json_agg(json_build_object(
      'source', source, 'as_of', as_of, 'ok', ok, 'digest', left(source_digest, 12))
      ORDER BY source), '[]') FROM bos.projection_state)
);
""")
    return _ok(row or {})


def modules(kind=None, status=None, namespace=None, q=None, limit=None):
    where = []
    if kind:
        where.append(f"m.kind = {lit(kind)}")
    if status:
        where.append(f"m.status = {lit(status)}")
    if namespace:
        where.append(f"m.namespace = {lit(namespace)}")
    if q:
        pat = lit(_like(q))
        where.append(f"(m.id ILIKE {pat} OR m.title ILIKE {pat} OR coalesce(m.summary, '') ILIKE {pat})")
    w = ("WHERE " + " AND ".join(where)) if where else ""
    lim = _int(limit, 500)
    rows = json_query(f"""
SELECT coalesce(json_agg(x), '[]') FROM (
  SELECT m.id, m.namespace, m.kind, m.status, m.title, m.repo, m.path, m.canonical_ref,
         m.summary, m.source,
         coalesce(v.open_threads, 0) AS open_threads,
         coalesce(v.open_high_risks, 0) AS open_high_risks,
         v.last_thread_update
  FROM bos.modules m
  LEFT JOIN bos.v_module_status v ON v.id = m.id
  {w}
  ORDER BY m.namespace, m.id
  LIMIT {lim}
) x;
""") or []
    return _ok({"count": len(rows), "modules": rows})


def module(mid: str):
    mid = unquote(mid)
    x = lit(mid)
    r = json_query(f"""
SELECT json_build_object(
  'module', (SELECT row_to_json(m) FROM (
      SELECT id, source, namespace, kind, title, status, source_status, owner, repo, path,
             canonical_ref, summary, provides, docs, threads, tags, data_class,
             manifest_sha256, synced_at, created_at, updated_at
      FROM bos.modules WHERE id = {x}) m),
  'status', (SELECT row_to_json(v) FROM (
      SELECT open_threads, open_high_risks, last_thread_update
      FROM bos.v_module_status WHERE id = {x}) v),
  'edges_out', (SELECT coalesce(json_agg(json_build_object(
        'to', e.dst, 'relation', e.relation,
        'title', (SELECT title FROM bos.modules WHERE id = e.dst),
        'provenance', e.provenance, 'falsifier', e.falsifier)
        ORDER BY e.relation, e.dst), '[]')
      FROM bos.module_edges e WHERE e.src = {x}),
  'edges_in', (SELECT coalesce(json_agg(json_build_object(
        'from', e.src, 'relation', e.relation,
        'title', (SELECT title FROM bos.modules WHERE id = e.src),
        'provenance', e.provenance)
        ORDER BY e.relation, e.src), '[]')
      FROM bos.module_edges e WHERE e.dst = {x}),
  'threads', (SELECT coalesce(json_agg(json_build_object(
        'id', t.id, 'title', t.title, 'status', t.status,
        'next_action', t.next_action, 'updated', t.updated)
        ORDER BY t.id), '[]')
      FROM bos.threads t
      WHERE t.module_id = {x}
         OR t.id = ANY(COALESCE((SELECT m2.threads FROM bos.modules m2 WHERE m2.id = {x}), '{{}}'::text[]))),
  'risks', (SELECT coalesce(json_agg(json_build_object(
        'id', r.id, 'title', r.title, 'severity', r.severity,
        'status', r.status, 'review_on', r.review_on)
        ORDER BY r.id), '[]')
      FROM bos.risks r WHERE r.module_id = {x}),
  'decisions', (SELECT coalesce(json_agg(json_build_object(
        'id', d.id, 'date', d.date, 'decision', d.decision, 'status', d.status)
        ORDER BY d.date, d.id), '[]')
      FROM bos.decisions d WHERE d.module_id = {x}),
  'ledger_entries', (SELECT coalesce(json_agg(json_build_object(
        'key', l.key, 'ledger', l.ledger, 'entry_id', l.entry_id,
        'title', l.title, 'status', l.status, 'date', l.date)
        ORDER BY l.key), '[]')
      FROM bos.ledger_entries l WHERE l.module_id = {x}),
  'artifacts', json_build_object(
      'count', (SELECT count(*) FROM bos.artifacts a WHERE a.module_id = {x}),
      'sample', (SELECT coalesce(json_agg(y), '[]') FROM (
          SELECT a.id, a.path, a.kind, a.sha256
          FROM bos.artifacts a WHERE a.module_id = {x}
          ORDER BY a.path LIMIT 24) y)),
  'freshness', (SELECT row_to_json(f) FROM (
      SELECT f.source, f.as_of, f.source_digest, f.counts, f.ok
      FROM bos.projection_state f
      WHERE f.source = (SELECT source FROM bos.modules WHERE id = {x})) f)
);
""")
    if not r or r.get("module") is None:
        return 404, {"ok": False, "error": f"no module {mid!r}"}
    return _ok(r)


def threads(module=None, status=None, q=None):
    where = []
    if module:
        where.append(f"t.module_id = {lit(module)}")
    if status:
        where.append(f"t.status = {lit(status)}")
    if q:
        pat = lit(_like(q))
        where.append(f"(t.id ILIKE {pat} OR t.title ILIKE {pat} OR coalesce(t.next_action, '') ILIKE {pat} "
                     f"OR coalesce(t.state, '') ILIKE {pat})")
    w = ("WHERE " + " AND ".join(where)) if where else ""
    rows = json_query(f"""
SELECT coalesce(json_agg(json_build_object(
    'id', t.id, 'module_id', t.module_id, 'project', t.project, 'title', t.title,
    'status', t.status, 'goal', t.goal, 'next_action', t.next_action, 'resume', t.resume,
    'opened', t.opened, 'updated', t.updated, 'closed', t.closed,
    'log_count', (SELECT count(*) FROM bos.thread_log l WHERE l.thread_id = t.id)
) ORDER BY t.id), '[]')
FROM bos.threads t {w};
""") or []
    return _ok({"count": len(rows), "threads": rows})


def thread(tid: str):
    tid = unquote(tid)
    x = lit(tid)
    r = json_query(f"""
SELECT json_build_object(
  'thread', (SELECT row_to_json(t) FROM (
      SELECT id, source, module_id, project, title, status, goal, state, next_action,
             resume, blockers, refs, opened, updated, closed, synced_at
      FROM bos.threads WHERE id = {x}) t),
  'log', (SELECT coalesce(json_agg(json_build_object('at', l.at, 'text', l.text)
        ORDER BY l.at, l.text), '[]')
      FROM bos.thread_log l WHERE l.thread_id = {x})
);
""")
    if not r or r.get("thread") is None:
        return 404, {"ok": False, "error": f"no thread {tid!r}"}
    return _ok(r)


def risks(status=None, module=None):
    where = []
    if status:
        where.append(f"r.status = {lit(status)}")
    if module:
        where.append(f"r.module_id = {lit(module)}")
    w = ("WHERE " + " AND ".join(where)) if where else ""
    rows = json_query(f"""
SELECT coalesce(json_agg(json_build_object(
    'id', r.id, 'title', r.title, 'category', r.category, 'status', r.status,
    'severity', r.severity, 'owner', r.owner, 'evidence', r.evidence,
    'mitigation', r.mitigation, 'review_on', r.review_on, 'module_id', r.module_id)
    ORDER BY r.id), '[]')
FROM bos.risks r {w};
""") or []
    return _ok({"count": len(rows), "risks": rows})


def decisions(limit=None):
    lim = _int(limit, 100)
    rows = json_query(f"""
SELECT coalesce(json_agg(x), '[]') FROM (
  SELECT id, date, decision, rationale, status, superseded_by, supersedes, reversal, note
  FROM bos.decisions ORDER BY date DESC, id LIMIT {lim}) x;
""") or []
    return _ok({"count": len(rows), "decisions": rows})


def ledger(module=None, ledger=None, q=None, limit=None):
    where = []
    if module:
        where.append(f"l.module_id = {lit(module)}")
    if ledger:
        where.append(f"l.ledger = {lit(ledger)}")
    if q:
        pat = lit(_like(q))
        where.append(f"(l.title ILIKE {pat} OR coalesce(l.summary, '') ILIKE {pat} OR l.entry_id ILIKE {pat})")
    w = ("WHERE " + " AND ".join(where)) if where else ""
    lim = _int(limit, 100)
    rows = json_query(f"""
SELECT coalesce(json_agg(x), '[]') FROM (
  SELECT l.key, l.source, l.project, l.module_id, l.ledger, l.entry_id, l.title,
         l.status, l.date, l.summary, l.refs
  FROM bos.ledger_entries l {w}
  ORDER BY l.date DESC NULLS LAST, l.key
  LIMIT {lim}) x;
""") or []
    return _ok({"count": len(rows), "entries": rows})


def events(since=None, kind=None, limit=None):
    where = []
    if since is not None and str(since).strip().isdigit():
        where.append(f"id > {int(since)}")
    if kind:
        where.append(f"kind = {lit(kind)}")
    w = ("WHERE " + " AND ".join(where)) if where else ""
    lim = _int(limit, 100)
    rows = json_query(f"""
SELECT coalesce(json_agg(x), '[]') FROM (
  SELECT id, at, actor, kind, object, payload
  FROM bos.events {w} ORDER BY id DESC LIMIT {lim}) x;
""") or []
    return _ok({"count": len(rows), "events": rows})


def search(q=None, limit=None):
    q = (q or "").strip()
    if not q:
        return 400, {"ok": False, "error": "search needs q"}
    pat = lit(_like(q))
    n = _int(limit, 20, 1, 100)
    r = json_query(f"""
SELECT json_build_object(
  'q', {lit(q)},
  'modules', (SELECT coalesce(json_agg(x), '[]') FROM (
      SELECT m.id, m.kind, m.status, m.title, left(coalesce(m.summary, ''), 200) AS summary
      FROM bos.modules m
      WHERE m.id ILIKE {pat} OR m.title ILIKE {pat} OR coalesce(m.summary, '') ILIKE {pat}
      ORDER BY m.id LIMIT {n}) x),
  'threads', (SELECT coalesce(json_agg(x), '[]') FROM (
      SELECT t.id, t.status, t.title, left(coalesce(t.next_action, ''), 200) AS next_action
      FROM bos.threads t
      WHERE t.id ILIKE {pat} OR t.title ILIKE {pat} OR coalesce(t.next_action, '') ILIKE {pat}
      ORDER BY t.id LIMIT {n}) x),
  'risks', (SELECT coalesce(json_agg(x), '[]') FROM (
      SELECT r.id, r.severity, r.status, r.title
      FROM bos.risks r
      WHERE r.id ILIKE {pat} OR r.title ILIKE {pat} OR coalesce(r.mitigation, '') ILIKE {pat}
      ORDER BY r.id LIMIT {n}) x),
  'ledger_entries', (SELECT coalesce(json_agg(x), '[]') FROM (
      SELECT l.key, l.ledger, l.title, l.status
      FROM bos.ledger_entries l
      WHERE l.key ILIKE {pat} OR coalesce(l.title, '') ILIKE {pat} OR coalesce(l.summary, '') ILIKE {pat}
      ORDER BY l.key LIMIT {n}) x),
  'artifacts', (SELECT coalesce(json_agg(x), '[]') FROM (
      SELECT a.id, a.path, a.kind, a.module_id
      FROM bos.artifacts a
      WHERE a.path ILIKE {pat} OR a.id ILIKE {pat}
      ORDER BY a.path LIMIT {n}) x)
);
""")
    return _ok(r or {"q": q})


def _load_apps() -> list:
    try:
        doc = yaml.safe_load(APPS_FILE.read_text()) or {}
    except FileNotFoundError:
        return []
    return doc.get("apps") or []


def apps():
    """The app registry (bos/apps.yaml) — the icons the OS shell shows."""
    rows = _load_apps()
    out = [{k: a.get(k) for k in ("id", "title", "icon", "kind", "status", "summary",
                                   "route", "tools", "auth")} for a in rows]
    return 200, {"ok": True, "count": len(out), "apps": out}


def app(app_id: str):
    app_id = unquote(app_id)
    for a in _load_apps():
        if a.get("id") == app_id:
            return 200, {"ok": True, "app": a}
    return 404, {"ok": False, "error": f"no app {app_id!r}"}


def app_context(app_id: str):
    """The system-context block for the app's assistant: the description, the
    verbs (tools) and the state summary — the API boundary as a context message."""
    code, obj = app(app_id)
    if code != 200:
        return code, obj
    a = obj["app"]
    ctx = {
        "app": a.get("id"), "title": a.get("title"), "kind": a.get("kind"),
        "status": a.get("status"), "context": a.get("context") or a.get("summary") or "",
        "tools": a.get("tools") or [], "route": a.get("route"),
    }
    return 200, {"ok": True, **ctx}


def freshness():
    rows = json_query("""
SELECT coalesce(json_agg(json_build_object(
    'source', source, 'as_of', as_of, 'source_digest', source_digest,
    'counts', counts, 'ok', ok, 'note', note) ORDER BY source), '[]')
FROM bos.v_freshness;
""") or []
    return _ok({"count": len(rows), "sources": rows})


# ── dispatcher ───────────────────────────────────────────────────────────────

def _one(qs: dict, name: str, default=None):
    v = qs.get(name)
    return v[0] if v else default


def get(path: str, qs: dict):
    """Route one GET /api/v1/... path. Returns (http_status, json_body)."""
    p = path[len("/api/v1"):] if path.startswith("/api/v1") else path
    try:
        if p in ("/health", "/health/"):
            return health()
        if p == "/modules":
            return modules(_one(qs, "kind"), _one(qs, "status"),
                           _one(qs, "namespace") or _one(qs, "ns"), _one(qs, "q"), _one(qs, "limit"))
        if p.startswith("/modules/"):
            return module(p[len("/modules/"):])
        if p == "/threads":
            return threads(_one(qs, "module"), _one(qs, "status"), _one(qs, "q"))
        if p.startswith("/threads/"):
            return thread(p[len("/threads/"):])
        if p == "/risks":
            return risks(_one(qs, "status"), _one(qs, "module"))
        if p == "/decisions":
            return decisions(_one(qs, "limit"))
        if p == "/ledger":
            return ledger(_one(qs, "module"), _one(qs, "ledger"), _one(qs, "q"), _one(qs, "limit"))
        if p == "/events":
            return events(_one(qs, "since"), _one(qs, "kind"), _one(qs, "limit"))
        if p == "/search":
            return search(_one(qs, "q"), _one(qs, "limit"))
        if p == "/freshness":
            return freshness()
        if p == "/apps":
            return apps()
        if p.startswith("/apps/") and p.endswith("/context"):
            return app_context(p[len("/apps/"):-len("/context")])
        if p.startswith("/apps/"):
            return app(p[len("/apps/"):])
        if p == "/money" or p.startswith("/money/"):
            try:
                import money_api
            except Exception:
                return 503, {"ok": False, "error": "the money app needs the business data layer (books/…) — not in this distribution"}
            return money_api.get(p, qs)
        if p == "/docs" or p.startswith("/docs/"):
            import docs_api
            return docs_api.get(p, qs)
        return 404, {"ok": False, "error": f"no v1 route {path}"}
    except Exception as exc:  # no silent failure — surface the error
        return 500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
