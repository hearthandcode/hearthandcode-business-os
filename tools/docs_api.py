#!/usr/bin/env python3
"""docs_api.py — the /api/v1/docs read surface for the documentation index.

Called by tools/bos_api.py for GET /api/v1/docs... paths. Reads the LanceDB
sidecar written by tools/docs_index.py (never writes it); search embeds the
query through the loopback gateway.

    GET /api/v1/docs/state                                   index state + per-source rows
    GET /api/v1/docs/list?namespace=&doc_kind=&q=&limit=     the indexed documents (browse)
    GET /api/v1/docs/search?q=&namespace=&doc_kind=&limit=   vector search (q embedded)
    GET /api/v1/docs/doc?id=<doc_id>                         one document: its chunks, in order

Needs lancedb — the desk unit runs the venv python
(~/.local/share/hearthandcode/bos/venv/bin/python). Without it every docs
route answers 503 with the reason.
"""

from __future__ import annotations

import threading
from datetime import datetime, timezone
from urllib.parse import unquote

import docs_index as di

MAX_LIST = 2000
MAX_RESULTS = 50


def _int(v, default, lo=1, hi=MAX_LIST):
    try:
        return max(lo, min(hi, int(v)))
    except (TypeError, ValueError):
        return default


def _esc(v: str) -> str:
    return str(v).replace("'", "''")


def _db():
    return di.open_db(create=False)


def _table():
    return _db().open_table(di.DOCS_TABLE)


def _one(qs: dict, name: str, default=None):
    v = qs.get(name)
    return v[0] if v else default


def docs_state():
    db = _db()
    try:
        rows = db.open_table(di.STATE_TABLE).to_arrow().to_pylist()
    except Exception:
        rows = []
    documents = sum(int(r.get("documents") or 0) for r in rows)
    chunks = sum(int(r.get("chunks") or 0) for r in rows)
    sources = [{"source": r.get("source"), "as_of": r.get("as_of"), "documents": r.get("documents"),
                "chunks": r.get("chunks"), "model": r.get("model"), "dim": r.get("dim"),
                "digest": r.get("digest")} for r in rows]
    return 200, {"ok": True, "documents": documents, "chunks": chunks,
                 "model": rows[0].get("model") if rows else None,
                 "dim": rows[0].get("dim") if rows else None,
                 "sources": sources}


def docs_list(namespace=None, doc_kind=None, q=None, limit=None):
    tbl = _table()
    t = tbl.to_arrow().select(["doc_id", "repo", "path", "namespace", "doc_kind"])
    docs: dict[str, dict] = {}
    kinds: dict[str, dict[str, int]] = {}
    for r in t.to_pylist():
        did = r["doc_id"]
        d = docs.get(did)
        if d is None:
            d = {"doc_id": did, "repo": r.get("repo"), "path": r.get("path"),
                 "namespace": r.get("namespace"), "doc_kind": r.get("doc_kind"), "chunks": 0}
            docs[did] = d
            kinds[did] = {}
        d["chunks"] += 1
        kinds[did][r.get("doc_kind") or ""] = kinds[did].get(r.get("doc_kind") or "", 0) + 1
    rows = list(docs.values())
    # the document's kind = its majority chunk kind (a design doc with one diagram chunk stays design)
    for d in rows:
        kc = kinds.get(d["doc_id"]) or {}
        if kc:
            d["doc_kind"] = max(kc, key=kc.get)
    if namespace:
        rows = [d for d in rows if d["namespace"] == namespace]
    if doc_kind:
        rows = [d for d in rows if d["doc_kind"] == doc_kind]
    if q:
        ql = q.lower()
        rows = [d for d in rows if ql in d["doc_id"].lower() or ql in (d["path"] or "").lower()]
    rows.sort(key=lambda d: (d["namespace"] or "", d["path"] or ""))
    total = len(rows)
    rows = rows[:_int(limit, 500)]
    return 200, {"ok": True, "count": total, "docs": rows}


def docs_search(q=None, namespace=None, doc_kind=None, limit=None):
    q = (q or "").strip()
    if not q:
        return 400, {"ok": False, "error": "search needs q"}
    tbl = _table()
    vec = di.embed_texts([q])[0]
    s = tbl.search(vec)
    if doc_kind:
        s = s.where(f"doc_kind = '{_esc(doc_kind)}'")
    if namespace:
        s = s.where(f"namespace = '{_esc(namespace)}'")
    rows = s.limit(_int(limit, 8, 1, MAX_RESULTS)).to_list()
    out = []
    for r in rows:
        out.append({"score": round(float(r.get("_distance", 0.0)), 4), "doc_id": r.get("doc_id"),
                    "path": r.get("path"), "namespace": r.get("namespace"),
                    "doc_kind": r.get("doc_kind"), "record_id": r.get("record_id"),
                    "heading": r.get("heading"), "seq": r.get("seq"),
                    "text": r.get("text")})
    return 200, {"ok": True, "q": q, "count": len(out), "results": out}


def docs_doc(doc_id=None):
    if not doc_id:
        return 400, {"ok": False, "error": "doc needs id"}
    doc_id = unquote(doc_id)
    tbl = _table()
    rows = tbl.search().where(f"doc_id = '{_esc(doc_id)}'").limit(2000).to_list()
    if not rows:
        return 404, {"ok": False, "error": f"no indexed document {doc_id!r}"}
    rows.sort(key=lambda r: (int(r.get("seq") or 0), r.get("heading") or ""))
    chunks = [{"seq": r.get("seq"), "heading": r.get("heading"), "source_kind": r.get("source_kind"),
               "record_id": r.get("record_id"), "text": r.get("text")} for r in rows]
    first = rows[0]
    doc = {"doc_id": doc_id, "repo": first.get("repo"), "path": first.get("path"),
           "namespace": first.get("namespace"), "doc_kind": first.get("doc_kind"),
           "chunks": len(chunks)}
    kc: dict[str, int] = {}
    for r in rows:
        kc[r.get("doc_kind") or ""] = kc.get(r.get("doc_kind") or "", 0) + 1
    if kc:
        doc["doc_kind"] = max(kc, key=kc.get)
    return 200, {"ok": True, "doc": doc, "chunks": chunks}


_REINDEX = {"running": False, "started_at": None, "finished_at": None, "result": None, "error": None}


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def docs_check():
    """Index vs sources: per source fresh / stale / missing (digest + document count)."""
    docs = di.collect_documents(di.load_sources())
    db = _db()
    try:
        stored = {r["source"]: r for r in db.open_table(di.STATE_TABLE).to_arrow().to_pylist()}
    except Exception:
        stored = {}
    per: dict[str, list[dict]] = {}
    for d in docs:
        per.setdefault(d["namespace"], []).append(d)
    out, stale = [], 0
    for ns, ds in per.items():
        st = stored.get(ns) or {}
        fresh_digest = di.source_digest(ds)
        if not st:
            state = "missing"
            stale += 1
        else:
            ok = st.get("digest") == fresh_digest and st.get("documents") == len(ds)
            state = "fresh" if ok else "stale"
            if not ok:
                stale += 1
        out.append({"source": ns, "state": state, "documents": len(ds),
                    "indexed": st.get("documents"), "chunks": st.get("chunks"),
                    "digest": fresh_digest[:12], "as_of": st.get("as_of")})
    return 200, {"ok": stale == 0, "stale": stale, "sources": out}


def _reindex_worker():
    try:
        docs = di.collect_documents(di.load_sources())
        res = di.cmd_index(docs, as_json=False)
        _REINDEX["result"] = {"documents": res.get("documents"), "updated_docs": res.get("updated_docs"),
                              "chunks_added": res.get("chunks_added"), "chunks_total": res.get("chunks_total")}
    except Exception as exc:
        _REINDEX["error"] = f"{type(exc).__name__}: {exc}"
    finally:
        _REINDEX["running"] = False
        _REINDEX["finished_at"] = _now()


def docs_reindex():
    """Start the indexer in a background thread (one at a time) and report its state."""
    if _REINDEX.get("running"):
        return 200, {"ok": True, "started": False, **_REINDEX}
    _REINDEX.update(running=True, started_at=_now(), finished_at=None, result=None, error=None)
    threading.Thread(target=_reindex_worker, daemon=True, name="docs-reindex").start()
    return 200, {"ok": True, "started": True, **_REINDEX}


def docs_reindex_status():
    return 200, {"ok": True, **_REINDEX}


def get(path: str, qs: dict):
    """Route one GET /api/v1/docs... path (path is already stripped of /api/v1)."""
    try:
        if path in ("/docs", "/docs/"):
            return docs_list(_one(qs, "namespace"), _one(qs, "doc_kind"), _one(qs, "q"), _one(qs, "limit"))
        if path == "/docs/state":
            return docs_state()
        if path == "/docs/list":
            return docs_list(_one(qs, "namespace"), _one(qs, "doc_kind"), _one(qs, "q"), _one(qs, "limit"))
        if path == "/docs/search":
            return docs_search(_one(qs, "q"), _one(qs, "namespace"), _one(qs, "doc_kind"), _one(qs, "limit"))
        if path == "/docs/doc":
            return docs_doc(_one(qs, "id"))
        if path == "/docs/check":
            return docs_check()
        if path == "/docs/reindex":
            return docs_reindex_status()
        return 404, {"ok": False, "error": f"no docs route {path}"}
    except ModuleNotFoundError as exc:
        return 503, {"ok": False, "error": f"docs index unavailable: {exc} — run the desk with the venv python"}
    except FileNotFoundError as exc:
        return 503, {"ok": False, "error": f"docs index missing: {exc} — run tools/docs_index.py"}
    except Exception as exc:
        return 500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
