#!/usr/bin/env python3
"""bos_sync.py — import the canonical repos into the BOS registry (Postgres schema `bos`).

    bos_sync.py                  sync every source into schema bos
    bos_sync.py --source corpus  sync one source
    bos_sync.py --check          compare the registry to the sources; exit 1 if stale
    bos_sync.py --dry-run        derive and print counts; write nothing
    bos_sync.py --json           machine-readable output

Reads bos/sources.yaml (source roots, namespace, derivation) and any
bos/module.yaml / bos/modules.yaml in a source repository, then upserts into
bos.modules and its satellites: module_edges, threads, thread_log, agents,
proposals, runs, risks, decisions, ledger_entries, artifacts, projection_state.

The connection is psql on PATH (BOS_PG_HOST / BOS_PG_PORT / BOS_PG_USER /
BOS_PG_DB, or the defaults below); the password comes from ~/.pgpass and is
never read or printed here. The schema is created by bos/migrations/0001-bos.sql
(see bos/README.md) — projected, not canonical; the repositories are the ground.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from pathlib import Path

import yaml

import bos_config
from bos_db import PG, psql_exec, psql_query, lit, lit_arr, lit_jsonb, event as append_event

ROOT = Path(__file__).resolve().parent.parent
BOS_DIR = ROOT / "bos"
SOURCES_FILE = BOS_DIR / "sources.yaml"

KINDS = ("project", "seam", "service", "domain", "agent", "ledger")
STATUSES = ("proposed", "active", "paused", "blocked", "complete", "retired")
RELATIONS = ("depends_on", "provides", "consumes", "implements", "extends", "documents", "governs", "same_as", "supersedes", "blocked_by")
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]*(/[a-z0-9][a-z0-9-]*)+$")

CORPUS_STATUS = {"proposed": "proposed", "planned": "proposed", "active": "active",
                 "paused": "paused", "complete": "complete", "retired": "retired"}
BUSINESS_STATUS = {"candidate": "proposed", "ready": "proposed", "active": "active",
                   "blocked": "blocked", "done": "complete", "parked": "paused"}


# ── small utilities ──────────────────────────────────────────────────────────

def collapse(value, n: int | None = None) -> str:
    s = " ".join(str(value or "").split())
    if n and len(s) > n:
        s = s[: n - 1].rstrip() + "…"
    return s


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _jsonable(obj):
    if isinstance(obj, dict):
        return {str(k): _jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_jsonable(v) for v in obj]
    if isinstance(obj, (str, int, float, bool)) or obj is None:
        return obj
    return str(obj)


def canon_hash(obj) -> str:
    return hashlib.sha256(json.dumps(_jsonable(obj), sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def read_yaml(path: Path):
    path = Path(path)
    if not path.exists():
        return None
    with path.open("r", encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def digest_map(files) -> str:
    """Stable digest over an ordered list of (label, path); missing files hash as empty."""
    h = hashlib.sha256()
    for label, p in files:
        p = Path(p)
        b = p.read_bytes() if p.exists() else b""
        h.update(f"{label}:{len(b)}\n".encode())
        h.update(b)
    return h.hexdigest()


def readme_summary(d: Path) -> str:
    for name in ("README.md", "readme.md"):
        p = d / name
        if p.exists():
            for line in p.read_text(errors="replace").splitlines():
                s = line.strip()
                if not s or s.startswith("```") or s.startswith("<!--") or s.startswith("|---"):
                    continue
                s = s.lstrip("#").replace("**", "").replace("`", "").strip()
                if s:
                    return collapse(s, 240)
    return ""


def package_desc(d: Path) -> str:
    pj = d / "package.json"
    if pj.exists():
        try:
            doc = json.loads(pj.read_text())
            if doc.get("description"):
                return collapse(doc["description"], 240)
        except Exception:
            pass
    return ""


def describe_dir(d: Path) -> str:
    return package_desc(d) or readme_summary(d) or ""


def new_bucket(source: str) -> dict:
    return {"source": source, "modules": [], "edges": [], "threads": [], "thread_log": [],
            "agents": [], "proposals": [], "runs": [], "risks": [], "decisions": [],
            "ledger_entries": [], "artifacts": [], "metrics": [], "errors": [], "digest": ""}


def module_row(**kw) -> dict:
    """A bos.modules row (content_sha256 over the semantic fields)."""
    rec = {k: kw.get(k) for k in ("id", "source", "namespace", "kind", "title", "status",
                                  "source_status", "owner", "repo", "path", "canonical_ref",
                                  "summary", "provides", "docs", "threads", "tags", "data_class",
                                  "manifest_sha256")}
    rec["provides"] = list(rec.get("provides") or [])
    rec["docs"] = list(rec.get("docs") or [])
    rec["threads"] = list(rec.get("threads") or [])
    rec["tags"] = list(rec.get("tags") or [])
    rec["data_class"] = rec.get("data_class") or "internal"
    rec["summary"] = collapse(rec.get("summary") or "")
    rec["title"] = collapse(rec.get("title") or rec.get("id"))
    semantic = {k: rec[k] for k in ("kind", "title", "status", "source_status", "owner", "repo",
                                    "path", "canonical_ref", "summary", "provides", "docs", "threads",
                                    "tags", "data_class")}
    rec["content_sha256"] = canon_hash(semantic)
    return rec


# ── derivations (one per `derive:` kind in bos/sources.yaml) ─────────────────

def derive_corpus(base: Path, src: dict) -> dict:
    out = new_bucket(src["namespace"])
    doc = read_yaml(base / "projects/PROJECTS.yaml") or {}
    projects = doc.get("projects") or []
    ids = set()
    files = [("projects/PROJECTS.yaml", base / "projects/PROJECTS.yaml")]
    for p in projects:
        slug = p.get("slug") or p.get("id")
        rec_rel = p.get("record") or f"projects/{slug}/project.yaml"
        rec = base / rec_rel
        recdoc = read_yaml(rec) or {}
        mid = f"corpus/{slug}"
        ids.add(mid)
        out["modules"].append(module_row(
            id=mid, source=src["namespace"], namespace="corpus", kind="project",
            title=p.get("title") or slug,
            status=CORPUS_STATUS.get(str(p.get("status")), "active"),
            source_status=p.get("status"),
            repo=src["repo"],
            path=str(Path(rec_rel).parent),
            canonical_ref=rec_rel,
            summary=recdoc.get("summary") or recdoc.get("subtitle") or p.get("title") or "",
            tags=[t for t in (p.get("kind"), p.get("phase")) if t],
            data_class="internal",
        ))
        files.append((rec_rel, rec))
        lb = (base / rec_rel).parent / "ledgers.yaml"
        files.append((str(lb.relative_to(base)), lb))
        book = read_yaml(lb) or {}
        for lname, entries in (book.get("ledgers") or {}).items():
            for e in (entries or []):
                eid = e.get("id")
                out["ledger_entries"].append(dict(
                    key=f"corpus:{slug}:{lname}:{eid}", source=src["namespace"], project=slug,
                    module_id=mid, ledger=lname, entry_id=str(eid),
                    title=e.get("title"), status=e.get("status"),
                    date=str(e.get("date")) if e.get("date") else None,
                    summary=collapse(e.get("summary") or e.get("body") or e.get("title") or "", 600),
                    body=e, refs=e.get("refs") or [],
                ))
    for lf in sorted((base / "spandala").glob("locus-C*.yaml")):
        files.append((str(lf.relative_to(base)), lf))
        ldoc = read_yaml(lf) or {}
        for n in (ldoc.get("nodes") or []):
            nid = str(n.get("id") or "")
            parts = nid.split("/")
            mid = f"corpus/{parts[1]}" if len(parts) > 1 and f"corpus/{parts[1]}" in ids else None
            out["artifacts"].append(dict(
                id=nid, source=src["namespace"], module_id=mid, path=n.get("path"),
                kind=n.get("kind"), sha256=n.get("sha256"), title=None, bytes=None,
            ))
    out["digest"] = digest_map(files)
    return out


def derive_caw(base: Path, src: dict) -> dict:
    out = new_bucket(src["namespace"])
    doc = read_yaml(base / "projects/PROJECTS.yaml") or {}
    projects = doc.get("projects") or []
    files = [("projects/PROJECTS.yaml", base / "projects/PROJECTS.yaml")]
    for p in projects:
        slug = p.get("slug") or p.get("id")
        rec_rel = p.get("record") or f"projects/{slug}/project.yaml"
        recdoc = read_yaml(base / rec_rel) or {}
        files.append((rec_rel, base / rec_rel))
        out["modules"].append(module_row(
            id=f"caw/{slug}", source=src["namespace"], namespace="caw", kind="project",
            title=p.get("title") or slug,
            status=CORPUS_STATUS.get(str(p.get("status")), "active"),
            source_status=p.get("status"),
            repo=src["repo"], path=str(Path(rec_rel).parent), canonical_ref=rec_rel,
            summary=recdoc.get("summary") or recdoc.get("subtitle") or "",
            tags=[t for t in (p.get("kind"), p.get("phase")) if t], data_class="internal",
        ))
    out["digest"] = digest_map(files)
    return out


def derive_harness(base: Path, src: dict) -> dict:
    out = new_bucket(src["namespace"])
    topo_path = base / "coordination/topology.v1.yaml"
    topo = read_yaml(topo_path) or {}
    for e in topo.get("entries") or []:
        kind = e.get("kind")
        eid = str(e.get("id") or "")
        if kind == "service" and eid != "services":
            name = eid.split("/")[-1]
            out["modules"].append(module_row(
                id=f"harness/services/{name}", source=src["namespace"], namespace="harness",
                kind="service", title=name, status="active", source_status=e.get("status"),
                repo=src["repo"], path=e.get("path"),
                canonical_ref=f"coordination/topology.v1.yaml#entries/{eid}",
                summary=collapse(e.get("what") or "", 400),
                tags=[t for t in (e.get("family"), e.get("zone")) if t], data_class="internal",
            ))
        elif kind == "app" and eid != "apps":
            name = eid.split("/")[-1]
            out["modules"].append(module_row(
                id=f"harness/apps/{name}", source=src["namespace"], namespace="harness",
                kind="service", title=name, status="active", source_status=e.get("status"),
                repo=src["repo"], path=e.get("path"),
                canonical_ref=f"coordination/topology.v1.yaml#entries/{eid}",
                summary=collapse(e.get("what") or "", 400),
                tags=[t for t in (e.get("family"), e.get("zone")) if t], data_class="internal",
            ))
    out["digest"] = digest_map([("coordination/topology.v1.yaml", topo_path)])
    return out


def derive_sacred(base: Path, src: dict) -> dict:
    out = new_bucket(src["namespace"])
    files = []
    for sub, kind in (("packages", "seam"), ("apps", "service")):
        d = base / sub
        if not d.is_dir():
            continue
        for p in sorted(d.iterdir()):
            if not p.is_dir() or p.name.startswith("."):
                continue
            name = p.name
            mid = f"sacred/{name}" if sub == "packages" else f"sacred/apps/{name}"
            k = "domain" if (sub == "packages" and name == "corpus") else kind
            for f in ("README.md", "package.json"):
                fp = p / f
                files.append((f"{sub}/{name}/{f}", fp))
            out["modules"].append(module_row(
                id=mid, source=src["namespace"], namespace="sacred", kind=k,
                title=name, status="active", source_status=None, repo=src["repo"],
                path=f"{sub}/{name}", canonical_ref=f"{sub}/{name}",
                summary=describe_dir(p), tags=[sub], data_class="internal",
            ))
    out["digest"] = digest_map(files)
    return out


def derive_ops(base: Path, src: dict) -> dict:
    out = new_bucket(src["namespace"])
    files = []
    for sub in ("apps", "infrastructure"):
        d = base / sub
        if not d.is_dir():
            continue
        for p in sorted(d.iterdir()):
            if not p.is_dir() or p.name.startswith("."):
                continue
            name = p.name
            mid = f"ops/{name}" if sub == "apps" else f"ops/infra/{name}"
            for f in ("README.md", "kustomization.yaml"):
                files.append((f"{sub}/{name}/{f}", p / f))
            out["modules"].append(module_row(
                id=mid, source=src["namespace"], namespace="ops", kind="service",
                title=name, status="active", source_status=None, repo=src["repo"],
                path=f"{sub}/{name}", canonical_ref=f"{sub}/{name}",
                summary=readme_summary(p), tags=[sub], data_class="internal",
            ))
    out["digest"] = digest_map(files)
    return out


def derive_business(base: Path, src: dict) -> dict:
    out = new_bucket(src["namespace"])
    files = []
    reg_path = base / "projects/REGISTRY.yaml"
    reg = read_yaml(reg_path) or {}
    files.append(("projects/REGISTRY.yaml", reg_path))
    ids = set()
    for p in reg.get("projects") or []:
        pid = p.get("id")
        slug = p.get("slug") or pid
        mid = f"business/{pid}"
        ids.add(mid)
        d = base / f"projects/{pid}-{slug}"
        out["modules"].append(module_row(
            id=mid, source=src["namespace"], namespace="business", kind="project",
            title=p.get("title") or pid,
            status=BUSINESS_STATUS.get(str(p.get("status")), "active"),
            source_status=p.get("status"), repo=src["repo"],
            path=str(d.relative_to(base)) if d.exists() else None,
            canonical_ref=f"projects/REGISTRY.yaml#{pid}",
            summary=p.get("goal") or "", tags=[t for t in (p.get("stage"),) if t],
            data_class="internal",
        ))
        for b in (p.get("blocked_by") or []):
            out["edges"].append(dict(src=mid, dst=f"business/{b}", relation="blocked_by",
                                     provenance="projects/REGISTRY.yaml blocked_by",
                                     falsifier=None, status="active", source=src["namespace"]))
    # threads + their logs
    tp = base / "threads/THREADS.yaml"
    files.append(("threads/THREADS.yaml", tp))
    tdoc = read_yaml(tp) or {}
    for t in tdoc.get("threads") or []:
        tid = t.get("id")
        proj = t.get("project")
        out["threads"].append(dict(
            id=tid, source=src["namespace"],
            module_id=f"business/{proj}" if proj and f"business/{proj}" in ids else None,
            project=proj, title=t.get("title") or tid, status=t.get("status") or "open",
            goal=t.get("goal"), state=t.get("state"), next_action=t.get("next_action"),
            resume=t.get("resume"), blockers=t.get("blockers") or [], refs=t.get("refs") or [],
            opened=t.get("opened"), updated=t.get("updated"), closed=t.get("closed"),
        ))
        for lg in (t.get("log") or []):
            at = lg.get("date") or t.get("opened") or t.get("updated")
            if at:
                out["thread_log"].append(dict(thread_id=tid, at=at, text=lg.get("text") or ""))
    # agents
    rp = base / "agents/ROSTER.yaml"
    files.append(("agents/ROSTER.yaml", rp))
    rdoc = read_yaml(rp) or {}
    for a in rdoc.get("agents") or []:
        out["agents"].append(dict(id=a.get("id"), name=a.get("name") or a.get("id"),
                                  lens=a.get("lens"), role=a.get("role"),
                                  enabled=bool(a.get("enabled", True)), source=src["namespace"]))
    # proposals
    pp = base / "agents/PROPOSALS.yaml"
    files.append(("agents/PROPOSALS.yaml", pp))
    pdoc = read_yaml(pp) or {}
    for p in pdoc.get("proposals") or []:
        out["proposals"].append(dict(
            id=p.get("id"), at=p.get("at"), run=p.get("run"), agent=p.get("agent") or "",
            kind=p.get("kind") or "memo", project=p.get("project"), text=p.get("text") or "",
            rationale=p.get("rationale"), status=p.get("status") or "pending",
            decided_at=p.get("decided_at"), decision_note=p.get("decision_note"),
            applied=p.get("applied"), status_value=p.get("status_value"),
            source=src["namespace"],
        ))
    # runs
    rn = base / "agents/RUNS.yaml"
    files.append(("agents/RUNS.yaml", rn))
    rndoc = read_yaml(rn) or {}
    for r in rndoc.get("runs") or []:
        out["runs"].append(dict(
            id=r.get("id"), at=r.get("at"), agent=r.get("agent") or "", model=r.get("model"),
            prompt_sha256=r.get("prompt_sha256"), duration_ms=r.get("duration_ms"),
            status=r.get("status") or "ok", note=r.get("note"),
            proposals=r.get("proposals") or [], skipped=r.get("skipped") or [],
            source=src["namespace"],
        ))
    # risks
    rk = base / "security/RISK-REGISTER.yaml"
    files.append(("security/RISK-REGISTER.yaml", rk))
    rkdoc = read_yaml(rk) or {}
    for r in rkdoc.get("risks") or []:
        out["risks"].append(dict(
            id=r.get("id"), source=src["namespace"], module_id=None,
            title=r.get("title") or r.get("id"), category=r.get("category"),
            status=r.get("status") or "open", severity=r.get("severity") or "medium",
            owner=r.get("owner"), evidence=r.get("evidence"), mitigation=r.get("mitigation"),
            review_on=r.get("review_on"),
        ))
    # the business ledger: decisions + questions + next actions
    lp = base / "vault/revenue/business-ledger.v1.yaml"
    files.append(("vault/revenue/business-ledger.v1.yaml", lp))
    ldoc = read_yaml(lp) or {}
    for d in ldoc.get("decisions") or []:
        did = "BL-" + canon_hash({"date": d.get("date"), "decision": d.get("decision")})[:10]
        out["decisions"].append(dict(
            id=did, source=src["namespace"], module_id=None, date=d.get("date"),
            decision=collapse(d.get("decision") or ""), rationale=d.get("rationale"),
            authority="owner — the business ledger", status=d.get("status") or "active",
            supersedes=d.get("supersedes"), superseded_by=d.get("superseded_by"),
            reversal=d.get("reversal"), note=d.get("note"),
        ))
    for q in ldoc.get("open_questions") or []:
        out["ledger_entries"].append(dict(
            key=f"business::questions:{q.get('id')}", source=src["namespace"], project=None,
            module_id=None, ledger="questions", entry_id=str(q.get("id")),
            title=collapse(q.get("question") or q.get("id") or "", 400),
            status=q.get("status"), date=q.get("intake_date"),
            summary=collapse(q.get("note") or q.get("blocks") or "", 600),
            body=q, refs=[],
        ))
    for na in ldoc.get("next_actions") or []:
        out["ledger_entries"].append(dict(
            key=f"business::next_actions:{na.get('id')}", source=src["namespace"], project=None,
            module_id=None, ledger="next_actions", entry_id=str(na.get("id")),
            title=collapse(na.get("action") or na.get("id") or "", 400),
            status=na.get("status"), date=na.get("true"),
            summary=collapse(na.get("note") or "", 600), body=na, refs=[],
        ))
    out["digest"] = digest_map(files)
    return out


def derive_manifest(base: Path, src: dict) -> dict:
    """A generic source: the modules are whatever its bos/module.yaml (or modules.yaml) declares."""
    out = new_bucket(src["namespace"])
    files = []
    for f in ("module.yaml", "modules.yaml"):
        p = base / "bos" / f
        if p.exists():
            files.append((f"bos/{f}", p))
    out["digest"] = digest_map(files) if files else canon_hash({"source": src["namespace"]})
    return out


DERIVERS = {"corpus": derive_corpus, "business": derive_business, "harness": derive_harness,
            "caw": derive_caw, "sacred": derive_sacred, "ops": derive_ops,
            "manifest": derive_manifest}


# ── manifests: bos/module.yaml, bos/modules.yaml ─────────────────────────────

def load_manifests(base: Path, source: str, repo: str, errors: list) -> tuple[list, list, list]:
    mods, edges, shas = [], [], []
    for fname in ("module.yaml", "modules.yaml"):
        p = base / "bos" / fname
        if not p.exists():
            continue
        raw = p.read_bytes()
        sha = sha256_bytes(raw)
        shas.append({"file": f"bos/{fname}", "sha256": sha})
        try:
            doc = yaml.safe_load(raw)
        except Exception as exc:
            errors.append({"item": str(p), "error": f"yaml: {exc}"})
            continue
        if fname == "module.yaml":
            items = [doc] if isinstance(doc, dict) else []
        elif isinstance(doc, dict):
            items = doc.get("modules") or []
        else:
            items = doc or []
        for m in items:
            if not isinstance(m, dict):
                errors.append({"item": str(p), "error": "manifest entry is not a mapping"})
                continue
            mid = str(m.get("id") or "")
            if not ID_RE.match(mid):
                errors.append({"item": f"{p}:{mid}", "error": "bad module id"})
                continue
            if m.get("kind") not in KINDS:
                errors.append({"item": mid, "error": f"bad kind {m.get('kind')!r}"})
                continue
            status = m.get("status") or "active"
            if status not in STATUSES:
                errors.append({"item": mid, "error": f"bad status {status!r}"})
                continue
            mods.append(module_row(
                id=mid, source=source, namespace=mid.split("/")[0], kind=m.get("kind"),
                title=m.get("title") or mid, status=status, source_status=None,
                owner=m.get("owner") or bos_config.owner(), repo=m.get("repo") or repo,
                path=m.get("path"), canonical_ref=m.get("canonical_ref"),
                summary=m.get("summary") or m.get("title") or "",
                provides=m.get("provides") or [], docs=m.get("docs") or [],
                threads=m.get("threads") or [], tags=m.get("tags") or [],
                data_class=m.get("data_class") or "internal", manifest_sha256=sha,
            ))
            for dep in m.get("depends_on") or []:
                edges.append(dict(src=mid, dst=str(dep), relation="depends_on",
                                  provenance=f"manifest bos/{fname} depends_on", falsifier=None,
                                  status="active", source=source))
            for e in m.get("edges") or []:
                rel = e.get("relation") or "depends_on"
                if rel not in RELATIONS:
                    errors.append({"item": mid, "error": f"bad relation {rel!r}"})
                    continue
                edges.append(dict(src=mid, dst=str(e.get("to")), relation=rel,
                                  provenance=f"manifest bos/{fname} edges",
                                  falsifier=e.get("falsifier"), status="active", source=source))
    return mods, edges, shas


def derive_source(src: dict) -> dict:
    base = Path(src["base"])
    if not base.exists():
        b = new_bucket(src["namespace"])
        b["errors"].append({"item": str(base), "error": "source root missing"})
        return b
    fn = DERIVERS[src["derive"]]
    b = fn(base, src)
    mods, edges, mshas = load_manifests(base, src["namespace"], src["repo"], b["errors"])
    b["modules"].extend(mods)
    b["edges"].extend(edges)
    if mshas:
        # the manifest files are part of the source: a manifest edit must move the digest
        b["digest"] = canon_hash({"source": b["digest"], "manifests": mshas})
    # a manifest row overrides a derived row with the same id
    seen, uniq = set(), []
    for m in reversed(b["modules"]):
        if m["id"] in seen:
            continue
        seen.add(m["id"])
        uniq.append(m)
    b["modules"] = list(reversed(uniq))
    return b


# ── SQL ──────────────────────────────────────────────────────────────────────

def chunks(seq, n: int):
    for i in range(0, len(seq), n):
        yield seq[i:i + n]


def module_upsert(rows: list) -> list[str]:
    stmts = []
    cols = ("id", "source", "namespace", "kind", "title", "status", "source_status", "owner",
            "repo", "path", "canonical_ref", "summary", "provides", "docs", "threads", "tags",
            "data_class", "manifest_sha256", "content_sha256")
    for grp in chunks(rows, 200):
        vals = []
        for r in grp:
            vals.append("(" + ", ".join([
                lit(r["id"]), lit(r["source"]), lit(r["namespace"]), lit(r["kind"]),
                lit(r["title"]), lit(r["status"]), lit(r.get("source_status")), lit(r.get("owner")),
                lit(r.get("repo")), lit(r.get("path")), lit(r.get("canonical_ref")),
                lit(r.get("summary")), lit_arr(r.get("provides")), lit_arr(r.get("docs")),
                lit_arr(r.get("threads")), lit_arr(r.get("tags")),
                lit(r.get("data_class")), lit(r.get("manifest_sha256")), lit(r["content_sha256"]),
            ]) + ")")
        stmts.append(
            "INSERT INTO bos.modules (" + ", ".join(cols) + ") VALUES " + ", ".join(vals) + "\n"
            "ON CONFLICT (id) DO UPDATE SET\n"
            "  source = EXCLUDED.source, namespace = EXCLUDED.namespace, kind = EXCLUDED.kind,\n"
            "  title = EXCLUDED.title, status = EXCLUDED.status, source_status = EXCLUDED.source_status,\n"
            "  owner = EXCLUDED.owner, repo = EXCLUDED.repo, path = EXCLUDED.path,\n"
            "  canonical_ref = EXCLUDED.canonical_ref, summary = EXCLUDED.summary,\n"
            "  provides = EXCLUDED.provides, docs = EXCLUDED.docs, threads = EXCLUDED.threads,\n"
            "  tags = EXCLUDED.tags, data_class = EXCLUDED.data_class,\n"
            "  manifest_sha256 = EXCLUDED.manifest_sha256, content_sha256 = EXCLUDED.content_sha256,\n"
            "  synced_at = now(),\n"
            "  updated_at = CASE WHEN bos.modules.content_sha256 IS DISTINCT FROM EXCLUDED.content_sha256\n"
            "                    THEN now() ELSE bos.modules.updated_at END;")
    return stmts


def edge_upsert(edges: list) -> list[str]:
    if not edges:
        return []
    vals = []
    for e in edges:
        vals.append("(" + ", ".join([
            lit(e["src"]), lit(e["dst"]), lit(e["relation"]), lit(e.get("provenance")),
            lit(e.get("falsifier")), lit(e.get("status") or "active"), lit(e.get("source")),
        ]) + ")")
    return [
        "INSERT INTO bos.module_edges (src, dst, relation, provenance, falsifier, status, source) VALUES "
        + ", ".join(vals) +
        "\nON CONFLICT (src, dst, relation) DO UPDATE SET provenance = EXCLUDED.provenance,"
        " falsifier = EXCLUDED.falsifier, status = EXCLUDED.status, source = EXCLUDED.source;"
    ]


def thread_upsert(rows: list) -> list[str]:
    if not rows:
        return []
    stmts = []
    for r in rows:
        sem = {k: r.get(k) for k in ("module_id", "project", "title", "status", "goal", "state",
                                     "next_action", "resume", "blockers", "refs", "opened",
                                     "updated", "closed")}
        ch = canon_hash(sem)
        stmts.append(
            "INSERT INTO bos.threads (id, source, module_id, project, title, status, goal, state,"
            " next_action, resume, blockers, refs, opened, updated, closed, content_sha256)"
            " VALUES (" + ", ".join([
                lit(r["id"]), lit(r["source"]), lit(r.get("module_id")), lit(r.get("project")),
                lit(r["title"]), lit(r["status"]), lit(r.get("goal")), lit(r.get("state")),
                lit(r.get("next_action")), lit(r.get("resume")), lit_jsonb(r.get("blockers")),
                lit_jsonb(r.get("refs")), lit(r.get("opened")), lit(r.get("updated")),
                lit(r.get("closed")), lit(ch),
            ]) + ")\n"
            "ON CONFLICT (id) DO UPDATE SET source = EXCLUDED.source, module_id = EXCLUDED.module_id,"
            " project = EXCLUDED.project, title = EXCLUDED.title, status = EXCLUDED.status,"
            " goal = EXCLUDED.goal, state = EXCLUDED.state, next_action = EXCLUDED.next_action,"
            " resume = EXCLUDED.resume, blockers = EXCLUDED.blockers, refs = EXCLUDED.refs,"
            " opened = EXCLUDED.opened, updated = EXCLUDED.updated, closed = EXCLUDED.closed,"
            " content_sha256 = EXCLUDED.content_sha256, synced_at = now();")
    return stmts


def thread_log_insert(rows: list) -> list[str]:
    if not rows:
        return []
    stmts = []
    for grp in chunks(rows, 200):
        vals = ["(" + ", ".join([lit(r["thread_id"]), lit(r.get("at")), lit(r.get("text"))]) + ")" for r in grp]
        stmts.append("INSERT INTO bos.thread_log (thread_id, at, text) VALUES " + ", ".join(vals)
                     + " ON CONFLICT DO NOTHING;")
    return stmts


def agent_upsert(rows: list) -> list[str]:
    stmts = []
    for r in rows:
        stmts.append("INSERT INTO bos.agents (id, name, lens, role, enabled, source) VALUES ("
                     + ", ".join([lit(r["id"]), lit(r["name"]), lit(r.get("lens")), lit(r.get("role")),
                                  lit(r.get("enabled", True)), lit(r.get("source"))]) +
                     ") ON CONFLICT (id) DO UPDATE SET name = EXCLUDED.name, lens = EXCLUDED.lens,"
                     " role = EXCLUDED.role, enabled = EXCLUDED.enabled, source = EXCLUDED.source;")
    return stmts


def proposal_upsert(rows: list) -> list[str]:
    stmts = []
    for r in rows:
        stmts.append("INSERT INTO bos.proposals (id, at, run, agent, kind, project, text, rationale,"
                     " status, decided_at, decision_note, applied, status_value, source) VALUES ("
                     + ", ".join([lit(r["id"]), lit(r.get("at")), lit(r.get("run")), lit(r["agent"]),
                                  lit(r["kind"]), lit(r.get("project")), lit(r["text"]),
                                  lit(r.get("rationale")), lit(r["status"]), lit(r.get("decided_at")),
                                  lit(r.get("decision_note")), lit(r.get("applied")),
                                  lit(r.get("status_value")), lit(r.get("source"))]) +
                     ") ON CONFLICT (id) DO UPDATE SET at = EXCLUDED.at, run = EXCLUDED.run,"
                     " agent = EXCLUDED.agent, kind = EXCLUDED.kind, project = EXCLUDED.project,"
                     " text = EXCLUDED.text, rationale = EXCLUDED.rationale, status = EXCLUDED.status,"
                     " decided_at = EXCLUDED.decided_at, decision_note = EXCLUDED.decision_note,"
                     " applied = EXCLUDED.applied, status_value = EXCLUDED.status_value,"
                     " source = EXCLUDED.source;")
    return stmts


def run_upsert(rows: list) -> list[str]:
    stmts = []
    for r in rows:
        stmts.append("INSERT INTO bos.runs (id, at, agent, model, prompt_sha256, duration_ms, status,"
                     " note, proposals, skipped, source) VALUES ("
                     + ", ".join([lit(r["id"]), lit(r.get("at")), lit(r["agent"]), lit(r.get("model")),
                                  lit(r.get("prompt_sha256")), lit(r.get("duration_ms")),
                                  lit(r["status"]), lit(r.get("note")), lit_jsonb(r.get("proposals")),
                                  lit_jsonb(r.get("skipped")), lit(r.get("source"))]) +
                     ") ON CONFLICT (id) DO UPDATE SET at = EXCLUDED.at, agent = EXCLUDED.agent,"
                     " model = EXCLUDED.model, prompt_sha256 = EXCLUDED.prompt_sha256,"
                     " duration_ms = EXCLUDED.duration_ms, status = EXCLUDED.status, note = EXCLUDED.note,"
                     " proposals = EXCLUDED.proposals, skipped = EXCLUDED.skipped, source = EXCLUDED.source;")
    return stmts


def risk_upsert(rows: list) -> list[str]:
    stmts = []
    for r in rows:
        sem = {k: r.get(k) for k in ("title", "category", "status", "severity", "owner",
                                     "evidence", "mitigation", "review_on")}
        stmts.append("INSERT INTO bos.risks (id, source, module_id, title, category, status, severity,"
                     " owner, evidence, mitigation, review_on, content_sha256) VALUES ("
                     + ", ".join([lit(r["id"]), lit(r["source"]), lit(r.get("module_id")),
                                  lit(r["title"]), lit(r.get("category")), lit(r["status"]),
                                  lit(r["severity"]), lit(r.get("owner")), lit(r.get("evidence")),
                                  lit(r.get("mitigation")), lit(r.get("review_on")),
                                  lit(canon_hash(sem))]) +
                     ") ON CONFLICT (id) DO UPDATE SET source = EXCLUDED.source,"
                     " module_id = EXCLUDED.module_id, title = EXCLUDED.title, category = EXCLUDED.category,"
                     " status = EXCLUDED.status, severity = EXCLUDED.severity, owner = EXCLUDED.owner,"
                     " evidence = EXCLUDED.evidence, mitigation = EXCLUDED.mitigation,"
                     " review_on = EXCLUDED.review_on, content_sha256 = EXCLUDED.content_sha256,"
                     " synced_at = now();")
    return stmts


def decision_upsert(rows: list) -> list[str]:
    stmts = []
    for r in rows:
        sem = {k: r.get(k) for k in ("date", "decision", "rationale", "authority", "status",
                                     "supersedes", "superseded_by", "reversal", "note")}
        stmts.append("INSERT INTO bos.decisions (id, source, module_id, date, decision, rationale,"
                     " authority, status, supersedes, superseded_by, reversal, note, content_sha256)"
                     " VALUES (" + ", ".join([
                         lit(r["id"]), lit(r["source"]), lit(r.get("module_id")), lit(r.get("date")),
                         lit(r["decision"]), lit(r.get("rationale")), lit(r.get("authority")),
                         lit(r.get("status")), lit(r.get("supersedes")), lit(r.get("superseded_by")),
                         lit(r.get("reversal")), lit(r.get("note")), lit(canon_hash(sem)),
                     ]) + ") ON CONFLICT (id) DO UPDATE SET source = EXCLUDED.source,"
                     " module_id = EXCLUDED.module_id, date = EXCLUDED.date, decision = EXCLUDED.decision,"
                     " rationale = EXCLUDED.rationale, authority = EXCLUDED.authority,"
                     " status = EXCLUDED.status, supersedes = EXCLUDED.supersedes,"
                     " superseded_by = EXCLUDED.superseded_by, reversal = EXCLUDED.reversal,"
                     " note = EXCLUDED.note, content_sha256 = EXCLUDED.content_sha256,"
                     " synced_at = now();")
    return stmts


def ledger_upsert(rows: list) -> list[str]:
    stmts = []
    for grp in chunks(rows, 200):
        vals = []
        for r in grp:
            sem = {k: r.get(k) for k in ("project", "module_id", "ledger", "entry_id", "title",
                                         "status", "date", "summary", "body", "refs")}
            vals.append("(" + ", ".join([
                lit(r["key"]), lit(r["source"]), lit(r.get("project")), lit(r.get("module_id")),
                lit(r["ledger"]), lit(r["entry_id"]), lit(r.get("title")), lit(r.get("status")),
                lit(r.get("date")), lit(r.get("summary")), lit_jsonb(r.get("body")),
                lit_jsonb(r.get("refs")), lit(canon_hash(sem)),
            ]) + ")")
        stmts.append(
            "INSERT INTO bos.ledger_entries (key, source, project, module_id, ledger, entry_id, title,"
            " status, date, summary, body, refs, content_sha256) VALUES " + ", ".join(vals) +
            "\nON CONFLICT (key) DO UPDATE SET source = EXCLUDED.source, project = EXCLUDED.project,"
            " module_id = EXCLUDED.module_id, ledger = EXCLUDED.ledger, entry_id = EXCLUDED.entry_id,"
            " title = EXCLUDED.title, status = EXCLUDED.status, date = EXCLUDED.date,"
            " summary = EXCLUDED.summary, body = EXCLUDED.body, refs = EXCLUDED.refs,"
            " content_sha256 = EXCLUDED.content_sha256, synced_at = now();")
    return stmts


def artifact_upsert(rows: list) -> list[str]:
    stmts = []
    for grp in chunks(rows, 500):
        vals = []
        for r in grp:
            vals.append("(" + ", ".join([
                lit(r["id"]), lit(r["source"]), lit(r.get("module_id")), lit(r.get("path")),
                lit(r.get("kind")), lit(r.get("sha256")), lit(r.get("title")), lit(r.get("bytes")),
            ]) + ")")
        stmts.append(
            "INSERT INTO bos.artifacts (id, source, module_id, path, kind, sha256, title, bytes)"
            " VALUES " + ", ".join(vals) +
            "\nON CONFLICT (id) DO UPDATE SET source = EXCLUDED.source, module_id = EXCLUDED.module_id,"
            " path = EXCLUDED.path, kind = EXCLUDED.kind, sha256 = EXCLUDED.sha256,"
            " title = EXCLUDED.title, bytes = EXCLUDED.bytes, synced_at = now();")
    return stmts


def prune(schema_table: str, keycol: str, source: str, seen: list) -> str:
    if seen:
        return (f"DELETE FROM {schema_table} WHERE source = {lit(source)} AND "
                f"{keycol} <> ALL({lit_arr(seen)});")
    return f"DELETE FROM {schema_table} WHERE source = {lit(source)};"


def build_script(source: str, b: dict, known_ids: set) -> str:
    sql = ["BEGIN;"]
    sql += module_upsert(b["modules"])
    seen_mods = [m["id"] for m in b["modules"]]
    cond = f"source = {lit(source)}"
    if seen_mods:
        cond += f" AND id <> ALL({lit_arr(seen_mods)})"
    sql.append(f"UPDATE bos.modules SET status = 'retired', updated_at = now() WHERE {cond} AND status <> 'retired';")
    # edges: re-insert all for this source; only where both endpoints exist
    sql.append(f"DELETE FROM bos.module_edges WHERE source = {lit(source)};")
    ok_edges = []
    for e in b["edges"]:
        if e["src"] in known_ids and e["dst"] in known_ids:
            ok_edges.append(e)
        else:
            b["errors"].append({"item": f"{e['src']}->{e['dst']}", "error": "edge endpoint not a registered module"})
    sql += edge_upsert(ok_edges)
    # threads + log
    sql += thread_upsert(b["threads"])
    sql.append(f"DELETE FROM bos.thread_log WHERE thread_id IN (SELECT id FROM bos.threads WHERE source = {lit(source)});")
    sql += thread_log_insert(b["thread_log"])
    sql.append(prune("bos.threads", "id", source, [t["id"] for t in b["threads"]]))
    # agents, proposals, runs
    sql += agent_upsert(b["agents"])
    sql.append(prune("bos.agents", "id", source, [a["id"] for a in b["agents"]]))
    sql += proposal_upsert(b["proposals"])
    sql.append(prune("bos.proposals", "id", source, [p["id"] for p in b["proposals"]]))
    sql += run_upsert(b["runs"])
    sql.append(prune("bos.runs", "id", source, [r["id"] for r in b["runs"]]))
    # risks, decisions, ledger entries, artifacts
    sql += risk_upsert(b["risks"])
    sql.append(prune("bos.risks", "id", source, [r["id"] for r in b["risks"]]))
    sql += decision_upsert(b["decisions"])
    sql.append(prune("bos.decisions", "id", source, [d["id"] for d in b["decisions"]]))
    sql += ledger_upsert(b["ledger_entries"])
    sql.append(prune("bos.ledger_entries", "key", source, [e["key"] for e in b["ledger_entries"]]))
    sql += artifact_upsert(b["artifacts"])
    sql.append(prune("bos.artifacts", "id", source, [a["id"] for a in b["artifacts"]]))
    # sync errors
    sql.append(f"DELETE FROM bos.sync_errors WHERE source = {lit(source)};")
    for err in b["errors"]:
        sql.append("INSERT INTO bos.sync_errors (source, item, error) VALUES ("
                   + ", ".join([lit(source), lit(err.get("item")), lit(err.get("error"))]) + ");")
    # projection state
    counts = {k: len(b[k]) for k in ("modules", "edges", "threads", "thread_log", "agents",
                                      "proposals", "runs", "risks", "decisions",
                                      "ledger_entries", "artifacts")}
    sql.append(
        "INSERT INTO bos.projection_state (source, as_of, source_digest, counts, ok, note) VALUES ("
        + ", ".join([lit(source), "now()", lit(b["digest"]), lit_jsonb(counts),
                     lit(not b["errors"]), lit(None if not b["errors"] else f"{len(b['errors'])} sync error(s)")])
        + ") ON CONFLICT (source) DO UPDATE SET as_of = now(), source_digest = EXCLUDED.source_digest,"
          " counts = EXCLUDED.counts, ok = EXCLUDED.ok, note = EXCLUDED.note;")
    sql.append("COMMIT;")
    return "\n".join(sql)


# ── main ─────────────────────────────────────────────────────────────────────

def load_sources() -> list[dict]:
    doc = read_yaml(SOURCES_FILE) or {}
    root_raw = os.environ.get("BOS_ROOT") or doc.get("root") or bos_config.sources_root()
    root = Path(root_raw).expanduser().resolve()
    out = []
    for s in doc.get("sources") or []:
        path = s.get("path") or ""
        base = ROOT if path == "." else (root / path).resolve()
        out.append(dict(s, base=str(base)))
    return out


def registry_ids() -> set:
    rows = psql_query("SELECT id FROM bos.modules;")
    return {r[0] for r in rows if r}


def cmd_sync(sources: list[dict], args) -> tuple[int, dict]:
    known = set() if args.dry_run else registry_ids()
    prev = {}
    if not args.dry_run:
        try:
            for r in psql_query("SELECT source, source_digest, counts FROM bos.projection_state;"):
                try:
                    pc = json.loads(r[2]) if len(r) > 2 and r[2] else {}
                except Exception:
                    pc = {}
                prev[r[0]] = (r[1], pc)
        except Exception:
            prev = {}
    results = {}
    for src in sources:
        name = src["namespace"]
        b = derive_source(src)
        counts = {k: len(b[k]) for k in ("modules", "edges", "threads", "thread_log", "agents",
                                          "proposals", "runs", "risks", "decisions",
                                          "ledger_entries", "artifacts")}
        old = prev.get(name)
        changed = old is None or old[0] != b["digest"] or old[1] != counts
        if args.dry_run:
            results[name] = {"ok": not b["errors"], "digest": b["digest"][:12], "counts": counts,
                             "changed": changed, "errors": b["errors"]}
            continue
        # edges may point at modules of other sources: refresh the known set after module upsert
        script = build_script(name, b, known | {m["id"] for m in b["modules"]})
        # two-pass: modules first then edges referencing modules from other sources need
        # the registry to contain them; the single transaction handles same-source only.
        psql_exec(script)
        known = registry_ids()
        if changed:
            try:
                append_event("sync", f"sync.{name}", name,
                             {"digest": b["digest"][:12], "counts": counts})
            except Exception:
                pass  # the registry is written; the event is observability, not the record
        results[name] = {"ok": not b["errors"], "digest": b["digest"][:12], "counts": counts,
                         "changed": changed, "errors": b["errors"]}
    return (0 if all(r["ok"] for r in results.values()) else 1), results


def cmd_check(sources: list[dict], args) -> tuple[int, dict]:
    rows = psql_query("SELECT source, source_digest, counts, ok FROM bos.projection_state ORDER BY source;")
    stored = {r[0]: {"digest": r[1], "counts": json.loads(r[2]) if r[2] else {}, "ok": r[3] == "t"} for r in rows}
    out = {}
    stale = 0
    for src in sources:
        name = src["namespace"]
        b = derive_source(src)
        fresh = {k: len(b[k]) for k in ("modules", "edges", "threads", "thread_log", "agents",
                                        "proposals", "runs", "risks", "decisions",
                                        "ledger_entries", "artifacts")}
        st = stored.get(name)
        if not st:
            out[name] = {"state": "missing", "digest": b["digest"][:12], "fresh": fresh}
            stale += 1
            continue
        same_digest = st["digest"] == b["digest"]
        same_counts = st["counts"] == fresh
        if not st.get("ok", True):
            state = "errors"
        elif same_digest and same_counts:
            state = "fresh"
        else:
            state = "stale" if not same_digest else "counts-differ"
        if state != "fresh":
            stale += 1
        out[name] = {"state": state, "digest": b["digest"][:12], "fresh": fresh, "stored": st["counts"]}
    # informational: the catalogue spandala projection in postgres vs the corpus repo
    try:
        r = psql_query("SELECT (SELECT count(*) FROM spandala_liber_cognitecti_corpus.projects),"
                       " (SELECT count(*) FROM spandala_liber_cognitecti_corpus.nodes),"
                       " (SELECT count(*) FROM spandala_liber_cognitecti_corpus.edges);")
        if r:
            out["_spandala_projection"] = {"projects": int(r[0][0]), "nodes": int(r[0][1]), "edges": int(r[0][2])}
    except Exception:
        pass
    return (0 if stale == 0 else 1), out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="bos_sync.py", description="Sync the canonical repos into the BOS registry (schema bos).")
    ap.add_argument("--source", help="sync one source (namespace): corpus, business, harness, caw, sacred, ops")
    ap.add_argument("--check", action="store_true", help="compare the registry to the sources; exit 1 if stale")
    ap.add_argument("--dry-run", action="store_true", help="derive and print counts; write nothing")
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    args = ap.parse_args(argv)

    sources = load_sources()
    if args.source:
        sources = [s for s in sources if s["namespace"] == args.source]
        if not sources:
            print(f"bos_sync: unknown source {args.source!r}", file=sys.stderr)
            return 2

    if args.check:
        code, res = cmd_check(sources, args)
        if args.json:
            print(json.dumps({"ok": code == 0, "sources": res}, indent=2, ensure_ascii=False))
        else:
            for name, st in res.items():
                if name.startswith("_"):
                    continue
                print(f"{name:10s} {st['state']:12s} digest={st['digest']} counts={st['fresh']}")
            if "_spandala_projection" in res:
                sp = res["_spandala_projection"]
                print(f"spandala_liber_cognitecti_corpus (postgres): {sp['projects']} projects, {sp['nodes']} nodes, {sp['edges']} edges")
        return code

    code, res = cmd_sync(sources, args)
    if args.json:
        print(json.dumps({"ok": code == 0, "dry_run": args.dry_run, "sources": res}, indent=2, ensure_ascii=False))
    else:
        for name, r in res.items():
            c = r["counts"]
            print(f"{name:10s} ok={r['ok']} changed={r.get('changed')} modules={c.get('modules',0)} "
                  f"threads={c.get('threads',0)} risks={c.get('risks',0)} "
                  f"decisions={c.get('decisions',0)} ledger={c.get('ledger_entries',0)} "
                  f"artifacts={c.get('artifacts',0)} digest={r['digest']}")
            for e in r["errors"][:10]:
                print(f"  ! {e.get('item')}: {e.get('error')}")
    return code


if __name__ == "__main__":
    sys.exit(main())
