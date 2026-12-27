#!/usr/bin/env python3
"""docs_index.py — the project-management documentation index (LanceDB sidecar).

    python3 tools/docs_index.py                 index every docs source (incremental)
    python3 tools/docs_index.py --source ops    one source
    python3 tools/docs_index.py --dry-run       chunk and count; no embed, no write
    python3 tools/docs_index.py --check         index vs sources; exit 1 if stale
    python3 tools/docs_index.py --search "q"    top-k vector search
    python3 tools/docs_index.py --rebuild       drop the index and rebuild

Reads bos/docs-sources.yaml. Writes the LanceDB directory
~/.local/share/hearthandcode/bos/lance/ (BOS_LANCE_DIR): table bos_docs (chunks
+ a 1024-d vector) and bos_docs_state (one row per source). Embeddings come from
the loopback gateway POST /v1/embeddings, model documents/embed
(qwen3-embedding:0.6b, 1024-d). The Postgres RAG (document_engine) is never
touched.

lancedb + pyarrow + PyYAML live in the venv ~/.local/share/hearthandcode/bos/venv:
    ~/.local/share/hearthandcode/bos/venv/bin/python tools/docs_index.py
(--dry-run needs only PyYAML — system python3 works; --check and --search read the LanceDB index and need the venv.)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import yaml

import bos_config

ROOT = Path(__file__).resolve().parent.parent
SOURCES = ROOT / "bos" / "docs-sources.yaml"
LANCE_DIR = Path(bos_config.lance_dir()).expanduser()
GATEWAY = bos_config.gateway_url()
EMBED_MODEL = bos_config.embed_model()
EMBED_DIM = bos_config.embed_dim()
KEY_FILE = Path(bos_config.key_file()).expanduser()
MAX_CHUNK = 1200
BATCH = 16
DOCS_TABLE = "bos_docs"
STATE_TABLE = "bos_docs_state"

HEAD_RE = re.compile(r"^(#{1,3})\s+(.*\S)\s*$")
FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})\s*([A-Za-z0-9_+-]*)\s*$")


# ── small utilities ──────────────────────────────────────────────────────────

def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def sha256_text(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8", "replace")).hexdigest()


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def collapse(s, n=None) -> str:
    out = " ".join(str(s or "").split())
    if n and len(out) > n:
        out = out[: n - 1] + "…"
    return out


def emit(obj, as_json: bool = False):
    if as_json:
        print(json.dumps(obj, indent=2, ensure_ascii=False, default=str))
    return obj


# ── the doc sources ──────────────────────────────────────────────────────────

def load_sources() -> list[dict]:
    doc = yaml.safe_load(SOURCES.read_text()) or {}
    root = Path(os.environ.get("BOS_ROOT") or doc.get("root") or bos_config.sources_root()).expanduser().resolve()
    out = []
    for s in doc.get("sources") or []:
        path = s.get("path") or ""
        base = ROOT if path == "." else (root / path).resolve()
        out.append(dict(s, base=str(base)))
    return out


def doc_kind_for(rel: str) -> str:
    low = rel.lower()
    base = Path(low).name
    if base == "readme.md" or base in ("agents.md", "reorientation.md"):
        return "readme"
    if base in ("modules.yaml", "module.yaml"):
        return "manifest"
    if base == "features.yaml":
        return "feature"
    if base == "implementation-plan.yaml":
        return "plan"
    if base == "threads.yaml":
        return "thread"
    if "risk-register" in base:
        return "risk"
    if base == "log.md":
        return "log"
    if "design" in low.split("/"):
        return "design"
    if low.startswith("vault/"):
        return "note"
    if low.endswith((".yaml", ".yml")):
        return "ledger"
    return "doc"


def collect_documents(sources: list[dict]) -> list[dict]:
    docs: dict[str, dict] = {}
    for src in sources:
        base = Path(src["base"])
        if not base.exists():
            continue
        for pat in src.get("include") or []:
            for p in sorted(base.glob(pat)):
                if not p.is_file():
                    continue
                rel = str(p.relative_to(base))
                if any(part.startswith(".") for part in rel.split("/")):
                    continue
                doc_id = f"{src['repo']}:{rel}"
                if doc_id in docs:
                    continue
                raw = p.read_bytes()
                docs[doc_id] = {
                    "doc_id": doc_id, "repo": src["repo"], "namespace": src["namespace"],
                    "path": rel, "abs": str(p), "sha": sha256_bytes(raw),
                    "doc_kind": doc_kind_for(rel), "size": len(raw),
                }
    return list(docs.values())


def source_digest(docs: list[dict]) -> str:
    h = hashlib.sha256()
    for d in sorted(docs, key=lambda x: x["doc_id"]):
        h.update(f"{d['doc_id']}:{d['sha']}\n".encode())
    return h.hexdigest()


# ── chunking ─────────────────────────────────────────────────────────────────

def _split_long(text: str, max_len: int = MAX_CHUNK) -> list[str]:
    if len(text) <= max_len:
        return [text] if text.strip() else []
    paras = re.split(r"\n\s*\n", text)
    out, cur = [], ""
    for para in paras:
        para = para.strip("\n")
        if not para:
            continue
        if not cur:
            cur = para
        elif len(cur) + len(para) + 2 <= max_len:
            cur = cur + "\n\n" + para
        else:
            out.append(cur)
            cur = para
    if cur:
        out.append(cur)
    final = []
    for c in out:
        while len(c) > max_len * 2:
            final.append(c[:max_len])
            c = c[max_len:]
        if c.strip():
            final.append(c)
    return final


def chunk_markdown(text: str) -> list[dict]:
    """One chunk per heading section (H1–H3) + one chunk per mermaid diagram."""
    lines = text.splitlines()
    sections, stack = [], []
    cur = {"heading": "", "lines": []}
    fence = None
    for line in lines:
        if fence:
            cur["lines"].append(line)
            if line.strip().startswith(fence):
                fence = None
            continue
        fm = FENCE_RE.match(line)
        if fm:
            fence = fm.group(1)[:3]
            cur["lines"].append(line)
            continue
        hm = HEAD_RE.match(line)
        if hm:
            sections.append(cur)
            level = len(hm.group(1))
            while stack and stack[-1][0] >= level:
                stack.pop()
            stack.append((level, hm.group(2).strip()))
            cur = {"heading": " › ".join(t for _, t in stack), "lines": []}
            continue
        cur["lines"].append(line)
    sections.append(cur)

    chunks = []
    for sec in sections:
        heading = sec["heading"]
        sl = sec["lines"]
        out_lines, mermaid = [], []
        i = 0
        while i < len(sl):
            ln = sl[i]
            if re.match(r"^\s*(`{3,}|~{3,})\s*mermaid\b", ln):
                block = [ln]
                i += 1
                while i < len(sl):
                    block.append(sl[i])
                    done = sl[i].strip().startswith("```") or sl[i].strip().startswith("~~~")
                    i += 1
                    if done:
                        break
                mermaid.append("\n".join(block))
                continue
            out_lines.append(ln)
            i += 1
        body = "\n".join(out_lines).strip("\n")
        if body.strip():
            for piece in _split_long(body.strip()):
                chunks.append({"heading": heading, "text": piece, "source_kind": "md"})
        for m in mermaid:
            inner = m.strip().splitlines()
            first = inner[1].strip() if len(inner) > 1 else ""
            dt = first.split()[0] if first else "diagram"
            chunks.append({
                "heading": heading, "source_kind": "mermaid",
                "text": f"mermaid diagram ({dt}): {first}\nheading: {heading}\n{m}",
            })
    return chunks


def flatten_yaml(obj, prefix: str = "", out: list | None = None) -> list[str]:
    if out is None:
        out = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            key = f"{prefix}.{k}" if prefix else str(k)
            if isinstance(v, (dict, list)):
                flatten_yaml(v, key, out)
            elif v is None:
                continue
            else:
                out.append(f"{key}: {collapse(v)}")
    elif isinstance(obj, list):
        scalars = [x for x in obj if not isinstance(x, (dict, list))]
        dicts = [x for x in obj if isinstance(x, (dict, list))]
        if scalars:
            out.append(f"{prefix}: " + ", ".join(collapse(x) for x in scalars))
        for i, x in enumerate(dicts):
            flatten_yaml(x, f"{prefix}[{i}]", out)
    elif obj is not None:
        out.append(f"{prefix}: {collapse(obj)}")
    return out


def _record_text(kind: str, item: dict) -> str:
    rid = str(item.get("id") or item.get("key") or "")
    title = str(item.get("title") or item.get("name") or item.get("question") or "")
    head = f"{kind} {rid} — {title}".strip(" —")
    lines = [head]
    for k, v in item.items():
        if k in ("id",):
            continue
        if isinstance(v, (dict, list)):
            s = json.dumps(v, ensure_ascii=False)
        elif v is None:
            continue
        else:
            s = str(v)
        lines.append(f"  {k}: {collapse(s)}")
    return "\n".join(lines)[:2000]


def chunk_yaml(text: str) -> list[dict]:
    """Record chunks (one per list-of-dicts item) + flattened structured chunks."""
    try:
        doc = yaml.safe_load(text)
    except Exception:
        return [{"heading": "", "text": text[:2000], "source_kind": "yaml"}] if text.strip() else []
    if doc is None:
        return []
    chunks = []

    def walk(obj):
        if isinstance(obj, dict):
            for k, v in obj.items():
                if isinstance(v, list) and v and all(isinstance(x, dict) for x in v):
                    kind = str(k)[:-1] if str(k).endswith("s") else str(k)
                    for it in v:
                        rid = str(it.get("id") or it.get("key") or "")
                        chunks.append({"heading": kind, "record_id": rid,
                                       "text": _record_text(kind, it), "source_kind": "yaml"})
                elif isinstance(v, dict):
                    walk(v)
                elif isinstance(v, list):
                    for x in v:
                        if isinstance(x, dict):
                            walk(x)
        elif isinstance(obj, list):
            for x in obj:
                if isinstance(x, dict):
                    walk(x)

    walk(doc)
    flat = "\n".join(flatten_yaml(doc))
    if flat.strip():
        for i, piece in enumerate(_split_long(flat, 2000)):
            chunks.append({"heading": "structured", "text": piece, "source_kind": "yaml"})
    return chunks


def chunks_for(doc: dict) -> list[dict]:
    p = Path(doc["abs"])
    try:
        text = p.read_text(errors="replace")
    except Exception:
        return []
    if p.suffix.lower() in (".yaml", ".yml"):
        raw = chunk_yaml(text)
    else:
        raw = chunk_markdown(text)
    out = []
    for seq, c in enumerate(raw):
        out.append({
            "id": sha256_text(f"{doc['doc_id']}|{c.get('heading', '')}|{seq}")[:32],
            "doc_id": doc["doc_id"], "repo": doc["repo"], "path": doc["path"],
            "namespace": doc["namespace"], "module_id": "",
            "doc_kind": "diagram" if c.get("source_kind") == "mermaid" else doc["doc_kind"],
            "record_id": c.get("record_id") or "", "source_kind": c.get("source_kind") or "md",
            "heading": c.get("heading") or "", "seq": seq, "text": c["text"],
            "sha256": sha256_text(c["text"]), "doc_sha256": doc["sha"],
        })
    return out


def embed_input(chunk: dict) -> str:
    h = chunk.get("heading") or ""
    return (f"{h}\n{chunk['text']}" if h else chunk["text"])[:3000]


# ── embedding (the loopback gateway) ─────────────────────────────────────────

def read_key() -> str:
    return KEY_FILE.read_text().strip()


def embed_texts(texts: list[str]) -> list[list[float]]:
    key = read_key()
    url = GATEWAY.rstrip("/") + "/v1/embeddings"
    out: list[list[float]] = []
    for i in range(0, len(texts), BATCH):
        batch = [t[:3000] for t in texts[i:i + BATCH]]
        body = json.dumps({"model": EMBED_MODEL, "input": batch}).encode()
        req = urllib.request.Request(url, data=body, headers={
            "Content-Type": "application/json", "Authorization": "Bearer " + key})
        with urllib.request.urlopen(req, timeout=300) as r:
            d = json.load(r)
        data = sorted(d.get("data") or [], key=lambda x: x.get("index", 0))
        if len(data) != len(batch):
            raise RuntimeError(f"embedding response has {len(data)} vectors for {len(batch)} inputs")
        for x in data:
            v = x.get("embedding") or []
            if len(v) != EMBED_DIM:
                raise RuntimeError(f"embedding dim {len(v)} != {EMBED_DIM}")
            out.append(v)
    return out


# ── LanceDB ──────────────────────────────────────────────────────────────────

def docs_schema():
    import pyarrow as pa
    return pa.schema([
        ("id", pa.string()), ("doc_id", pa.string()), ("repo", pa.string()),
        ("path", pa.string()), ("namespace", pa.string()), ("module_id", pa.string()),
        ("doc_kind", pa.string()), ("record_id", pa.string()), ("source_kind", pa.string()),
        ("heading", pa.string()), ("seq", pa.int32()), ("text", pa.string()),
        ("sha256", pa.string()), ("doc_sha256", pa.string()), ("updated_at", pa.string()),
        ("vector", pa.list_(pa.float32(), EMBED_DIM)),
    ])


def state_schema():
    import pyarrow as pa
    return pa.schema([
        ("source", pa.string()), ("as_of", pa.string()), ("documents", pa.int32()),
        ("chunks", pa.int32()), ("model", pa.string()), ("dim", pa.int32()),
        ("digest", pa.string()),
    ])


def open_db(create: bool = True):
    import lancedb
    if create:
        LANCE_DIR.mkdir(parents=True, exist_ok=True)
    return lancedb.connect(str(LANCE_DIR))


def table_names(db) -> list[str]:
    try:
        r = db.list_tables()
        return list(getattr(r, "tables", r))
    except Exception:
        try:
            return list(db.table_names())
        except Exception:
            return []


def open_docs_table(db):
    if DOCS_TABLE in table_names(db):
        return db.open_table(DOCS_TABLE)
    return db.create_table(DOCS_TABLE, schema=docs_schema())


def table_rows(tbl) -> list[dict]:
    try:
        return tbl.to_arrow().to_pylist()
    except Exception:
        return tbl.to_list()


def indexed_doc_shas(tbl) -> dict[str, str]:
    out = {}
    try:
        t = tbl.to_arrow().select(["doc_id", "doc_sha256"])
        for r in t.to_pylist():
            out[r["doc_id"]] = r["doc_sha256"]
    except Exception:
        pass
    return out


def delete_doc(tbl, doc_id: str):
    esc = doc_id.replace("'", "''")
    tbl.delete(f"doc_id = '{esc}'")


def state_rows(db) -> list[dict]:
    if STATE_TABLE not in table_names(db):
        return []
    try:
        return table_rows(db.open_table(STATE_TABLE))
    except Exception:
        return []


def write_state(db, rows: list[dict]):
    import pyarrow as pa
    t = pa.Table.from_pylist(rows, schema=state_schema())
    if STATE_TABLE in table_names(db):
        db.drop_table(STATE_TABLE)
    db.create_table(STATE_TABLE, data=t)


# ── commands ─────────────────────────────────────────────────────────────────

def cmd_dry(docs: list[dict], as_json: bool) -> dict:
    by_src: dict[str, dict] = {}
    for d in docs:
        cs = chunks_for(d)
        s = by_src.setdefault(d["namespace"], {"documents": 0, "chunks": 0,
                                                 "by_kind": {}, "mermaid": 0, "records": 0})
        s["documents"] += 1
        s["chunks"] += len(cs)
        s["by_kind"][d["doc_kind"]] = s["by_kind"].get(d["doc_kind"], 0) + 1
        s["mermaid"] += sum(1 for c in cs if c["source_kind"] == "mermaid")
        s["records"] += sum(1 for c in cs if c.get("record_id"))
    total = {"documents": sum(s["documents"] for s in by_src.values()),
             "chunks": sum(s["chunks"] for s in by_src.values()),
             "mermaid": sum(s["mermaid"] for s in by_src.values()),
             "records": sum(s["records"] for s in by_src.values())}
    r = {"ok": True, "sources": by_src, "total": total}
    if as_json:
        print(json.dumps(r, indent=2))
    else:
        for k, s in by_src.items():
            print(f"{k:10s} docs={s['documents']:4d} chunks={s['chunks']:5d} mermaid={s['mermaid']:3d} records={s['records']:4d}")
        print(f"{'TOTAL':10s} docs={total['documents']:4d} chunks={total['chunks']:5d} mermaid={total['mermaid']:3d} records={total['records']:4d}")
    return r


def cmd_index(docs: list[dict], as_json: bool, rebuild: bool = False) -> dict:
    if rebuild and LANCE_DIR.exists():
        import shutil
        shutil.rmtree(LANCE_DIR)
    db = open_db()
    tbl = open_docs_table(db)
    existing = indexed_doc_shas(tbl)
    fresh_ids = {d["doc_id"] for d in docs}
    # docs removed from the sources → delete their chunks
    removed = [d for d in existing if d not in fresh_ids]
    for did in removed:
        delete_doc(tbl, did)
    changed = [d for d in docs if existing.get(d["doc_id"]) != d["sha"]]
    chunks_added = 0
    docs_updated = 0
    for n, d in enumerate(changed, 1):
        cs = chunks_for(d)
        if not cs:
            continue
        vecs = embed_texts([embed_input(c) for c in cs])
        now = now_iso()
        rows = []
        for c, v in zip(cs, vecs):
            rows.append({**c, "updated_at": now, "vector": v})
        if d["doc_id"] in existing:
            delete_doc(tbl, d["doc_id"])
        tbl.add(rows)
        chunks_added += len(rows)
        docs_updated += 1
        if n % 25 == 0:
            print(f"  embedded {n}/{len(changed)} docs, {chunks_added} chunks…", file=sys.stderr, flush=True)

    try:
        tbl.optimize()
    except Exception:
        pass
    # state rows per source
    per: dict[str, list[dict]] = {}
    for d in docs:
        per.setdefault(d["namespace"], []).append(d)
    rows = []
    for ns, ds in per.items():
        rows.append({"source": ns, "as_of": now_iso(), "documents": len(ds), "chunks": 0,
                     "model": EMBED_MODEL, "dim": EMBED_DIM, "digest": source_digest(ds)})
    # chunk counts from the table
    counts: dict[str, int] = {}
    try:
        t = tbl.to_arrow().select(["namespace"])
        for r in t.to_pylist():
            counts[r["namespace"]] = counts.get(r["namespace"], 0) + 1
    except Exception:
        pass
    for r in rows:
        r["chunks"] = counts.get(r["source"], 0)
    write_state(db, rows)
    out = {"ok": True, "documents": len(docs), "updated_docs": docs_updated, "removed_docs": len(removed),
           "chunks_added": chunks_added, "chunks_total": sum(counts.values()),
           "state": rows}
    if as_json:
        print(json.dumps(out, indent=2))
    else:
        print(f"docs={len(docs)} updated={docs_updated} removed={len(removed)} "
              f"chunks_added={chunks_added} chunks_total={sum(counts.values())}")
    return out


def cmd_check(docs: list[dict], as_json: bool) -> tuple[int, dict]:
    db = open_db(create=False) if LANCE_DIR.exists() else None
    stored = {r["source"]: r for r in (state_rows(db) if db else [])}
    per: dict[str, list[dict]] = {}
    for d in docs:
        per.setdefault(d["namespace"], []).append(d)
    out, stale = {}, 0
    for ns, ds in per.items():
        st = stored.get(ns)
        fresh_digest = source_digest(ds)
        if not st:
            out[ns] = {"state": "missing", "documents": len(ds), "digest": fresh_digest[:12]}
            stale += 1
            continue
        ok = st.get("digest") == fresh_digest and st.get("documents") == len(ds)
        out[ns] = {"state": "fresh" if ok else "stale", "documents": len(ds),
                   "indexed": st.get("documents"), "chunks": st.get("chunks"),
                   "digest": fresh_digest[:12], "as_of": st.get("as_of")}
        if not ok:
            stale += 1
    res = {"ok": stale == 0, "sources": out}
    if as_json:
        print(json.dumps(res, indent=2))
    else:
        for ns, s in out.items():
            print(f"{ns:10s} {s['state']:8s} docs={s['documents']} indexed={s.get('indexed')} chunks={s.get('chunks')} digest={s['digest']}")
    return (0 if stale == 0 else 1), res


def cmd_search(q: str, k: int, doc_kind: str | None, namespace: str | None, as_json: bool):
    db = open_db(create=False)
    tbl = db.open_table(DOCS_TABLE)
    v = embed_texts([q])[0]
    s = tbl.search(v)
    if doc_kind:
        s = s.where(f"doc_kind = '{doc_kind}'")
    if namespace:
        s = s.where(f"namespace = '{namespace}'")
    rows = s.limit(k).to_list()
    out = []
    for r in rows:
        out.append({"score": round(float(r.get("_distance", 0)), 4), "doc_id": r.get("doc_id"),
                    "path": r.get("path"), "doc_kind": r.get("doc_kind"),
                    "heading": r.get("heading"), "record_id": r.get("record_id"),
                    "text": collapse(r.get("text"), 240)})
    if as_json:
        print(json.dumps(out, indent=2, ensure_ascii=False))
    else:
        for r in out:
            print(f"{r['score']:.3f}  {r['doc_id']}  [{r['doc_kind']}] {r['heading'][:60]}")
            print(f"         {r['text'][:180]}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="docs_index.py", description="the project-management documentation index (LanceDB sidecar)")
    ap.add_argument("--source", help="one source namespace (business, harness, caw, sacred, ops)")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--search", metavar="Q")
    ap.add_argument("-k", "--top", type=int, default=8)
    ap.add_argument("--doc-kind", dest="doc_kind")
    ap.add_argument("--namespace")
    ap.add_argument("--rebuild", action="store_true")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    sources = load_sources()
    if args.source:
        sources = [s for s in sources if s["namespace"] == args.source]
        if not sources:
            print(f"docs_index: unknown source {args.source!r}", file=sys.stderr)
            return 2

    if args.search:
        return cmd_search(args.search, args.top, args.doc_kind, args.namespace, args.json)

    docs = collect_documents(sources)
    if args.dry_run:
        cmd_dry(docs, args.json)
        return 0
    if args.check:
        code, _ = cmd_check(docs, args.json)
        return code
    cmd_index(docs, args.json, rebuild=args.rebuild)
    return 0


if __name__ == "__main__":
    sys.exit(main())
