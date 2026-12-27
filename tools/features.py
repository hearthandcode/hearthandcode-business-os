#!/usr/bin/env python3
"""features.py — the BOS feature ledger and implementation plan ledger.

    bos/FEATURES.yaml             the feature ledger: one entry per BOS feature
    bos/IMPLEMENTATION-PLAN.yaml  the implementation plan ledger: one plan per feature

    features.py list [--status S] [--phase P]
    features.py show FEAT-001
    features.py add --title T --summary S [--status proposed] [--phase P3a] [--done-when "..."]
    features.py set FEAT-001 status=in-progress evidence="PR #10" done_when="..."
    features.py step FEAT-001 STEP-01 status=done evidence="..."
    features.py step-add FEAT-011 --title "..."   (after add: a plan is created)
    features.py check

Canonical YAML, the Single Ground; writes go through this CLI under the store
lock and are validated before commit (the same store the other tools use).
"""

from __future__ import annotations

import argparse
import json
import re
import sys

import store

FEATURES = "bos/FEATURES.yaml"
PLANS = "bos/IMPLEMENTATION-PLAN.yaml"
STATUSES = ["proposed", "planned", "in-progress", "implemented", "declined"]
PLAN_STATUSES = ["planned", "active", "done", "abandoned"]
STEP_STATUSES = ["todo", "doing", "done", "blocked"]
FEAT_RE = re.compile(r"^FEAT-\d{3}$")
STEP_RE = re.compile(r"^STEP-\d{2}$")
UPDATABLE = ["title", "status", "phase", "summary", "done_when", "evidence", "refs", "thread"]
LIST_FIELDS = {"refs"}


def emit(obj) -> int:
    print(json.dumps(obj, indent=2, ensure_ascii=False))
    return 0


def fdoc() -> dict:
    doc = store.load_yaml(FEATURES, {}) or {}
    doc.setdefault("features", [])
    return doc


def pdoc() -> dict:
    doc = store.load_yaml(PLANS, {}) or {}
    doc.setdefault("plans", [])
    return doc


def features() -> list[dict]:
    return fdoc().get("features") or []


def plans() -> list[dict]:
    return pdoc().get("plans") or []


def find(fid: str) -> dict | None:
    for f in features():
        if f.get("id") == fid:
            return f
    return None


def plan_for(fid: str) -> dict | None:
    for p in plans():
        if p.get("feature") == fid:
            return p
    return None


def _next_id(items: list[dict], prefix: str, pad: int) -> str:
    nums = []
    for it in items:
        m = re.match(rf"^{prefix}-(\d+)$", str(it.get("id", "")))
        if m:
            nums.append(int(m.group(1)))
    return f"{prefix}-{(max(nums) + 1) if nums else 1:0{pad}d}"


def _parse_value(raw: str):
    s = (raw or "").strip()
    if s.startswith("["):
        try:
            return [str(x).strip() for x in json.loads(s) if str(x).strip()]
        except Exception:
            pass
    return s


def check() -> dict:
    problems: list[str] = []
    fs = features()
    ps = plans()
    seen: set[str] = set()
    for f in fs:
        fid = str(f.get("id") or "")
        if not FEAT_RE.match(fid):
            problems.append(f"bad feature id {fid!r}")
        if fid in seen:
            problems.append(f"duplicate feature id {fid}")
        seen.add(fid)
        if f.get("status") not in STATUSES:
            problems.append(f"{fid}: bad status {f.get('status')!r}")
        if not str(f.get("title") or "").strip():
            problems.append(f"{fid}: missing title")
        if not str(f.get("summary") or "").strip():
            problems.append(f"{fid}: missing summary")
    pseen: set[str] = set()
    for p in ps:
        pid = str(p.get("id") or "")
        if not re.match(r"^PLAN-\d{3}$", pid):
            problems.append(f"bad plan id {pid!r}")
        if pid in pseen:
            problems.append(f"duplicate plan id {pid}")
        pseen.add(pid)
        if p.get("feature") not in seen:
            problems.append(f"{pid}: feature {p.get('feature')!r} is not in bos/FEATURES.yaml")
        if p.get("status") not in PLAN_STATUSES:
            problems.append(f"{pid}: bad status {p.get('status')!r}")
        steps = p.get("steps") or []
        sseen: set[str] = set()
        for s in steps:
            sid = str(s.get("id") or "")
            if not STEP_RE.match(sid):
                problems.append(f"{pid}: bad step id {sid!r}")
            if sid in sseen:
                problems.append(f"{pid}: duplicate step {sid}")
            sseen.add(sid)
            if s.get("status") not in STEP_STATUSES:
                problems.append(f"{pid}:{sid}: bad status {s.get('status')!r}")
            if not str(s.get("title") or "").strip():
                problems.append(f"{pid}:{sid}: missing title")
    planned = {p.get("feature") for p in ps}
    missing_plan = [f["id"] for f in fs if f.get("status") in ("planned", "in-progress") and f["id"] not in planned]
    return {"ok": not problems, "problems": problems, "features": len(fs), "plans": len(ps),
            "steps": sum(len(p.get("steps") or []) for p in ps), "unplanned": missing_plan}


def _save(doc: dict, path: str):
    with store.write_lock():
        store.save_yaml(path, doc)


def cmd_list(args) -> int:
    rows = features()
    if args.status:
        rows = [f for f in rows if f.get("status") == args.status]
    if args.phase:
        rows = [f for f in rows if f.get("phase") == args.phase]
    return emit([{k: f.get(k) for k in ("id", "title", "status", "phase")} for f in rows])


def cmd_show(args) -> int:
    f = find(args.id)
    if not f:
        print(json.dumps({"error": f"no feature {args.id}"}))
        return 1
    return emit({"feature": f, "plan": plan_for(args.id)})


def cmd_add(args) -> int:
    doc = fdoc()
    fs = doc["features"]
    fid = _next_id(fs, "FEAT", 3)
    row = {"id": fid, "title": args.title, "status": args.status or "proposed",
           "phase": args.phase or "backlog", "summary": args.summary or "",
           "created": store.today(), "updated": store.today()}
    if args.done_when:
        row["done_when"] = args.done_when
    if row["status"] not in STATUSES:
        print(json.dumps({"error": f"bad status {row['status']!r} (one of {STATUSES})"}))
        return 1
    fs.append(row)
    doc["updated"] = store.today()
    pd = pdoc()
    plan_row = None
    if not any(p.get("feature") == fid for p in pd["plans"]):
        plan_row = {"id": _next_id(pd["plans"], "PLAN", 3), "feature": fid,
                    "status": "planned", "steps": []}
        pd["plans"].append(plan_row)
        pd["updated"] = store.today()
    with store.write_lock():
        store.save_yaml(FEATURES, doc)
        if plan_row:
            store.save_yaml(PLANS, pd)
    return emit({"ok": True, "feature": row, "plan": plan_row})


def cmd_step_add(args) -> int:
    doc = pdoc()
    plan = next((p for p in doc["plans"] if p.get("feature") == args.feature), None)
    if not plan:
        print(json.dumps({"error": f"no plan for {args.feature}"}))
        return 1
    steps = plan.setdefault("steps", [])
    step = {"id": _next_id(steps, "STEP", 2), "title": args.title, "status": args.status or "todo"}
    steps.append(step)
    doc["updated"] = store.today()
    _save(doc, PLANS)
    return emit({"ok": True, "plan": plan.get("id"), "step": step})


def cmd_set(args) -> int:
    doc = fdoc()
    target = next((f for f in doc["features"] if f.get("id") == args.id), None)
    if not target:
        print(json.dumps({"error": f"no feature {args.id}"}))
        return 1
    changes = {}
    for pair in args.changes:
        if "=" not in pair:
            print(json.dumps({"error": f"expected key=value, got {pair!r}"}))
            return 1
        k, v = pair.split("=", 1)
        if k not in UPDATABLE:
            print(json.dumps({"error": f"not updatable: {k} (allowed: {', '.join(UPDATABLE)})"}))
            return 1
        changes[k] = _parse_value(v) if k in LIST_FIELDS else v
    if changes.get("status") and changes["status"] not in STATUSES:
        print(json.dumps({"error": f"bad status {changes['status']!r} (one of {STATUSES})"}))
        return 1
    target.update(changes)
    target["updated"] = store.today()
    doc["updated"] = store.today()
    _save(doc, FEATURES)
    return emit({"ok": True, "feature": target, "updated": sorted(changes)})


def cmd_step(args) -> int:
    doc = pdoc()
    plan = next((p for p in doc["plans"] if p.get("feature") == args.feature), None)
    if not plan:
        print(json.dumps({"error": f"no plan for {args.feature}"}))
        return 1
    step = next((s for s in (plan.get("steps") or []) if s.get("id") == args.step), None)
    if not step:
        print(json.dumps({"error": f"no step {args.step} in {plan.get('id')}"}))
        return 1
    changes = {}
    for pair in args.changes:
        if "=" not in pair:
            print(json.dumps({"error": f"expected key=value, got {pair!r}"}))
            return 1
        k, v = pair.split("=", 1)
        if k not in ("status", "evidence", "title"):
            print(json.dumps({"error": f"not updatable: {k} (status, evidence, title)"}))
            return 1
        changes[k] = v
    if changes.get("status") and changes["status"] not in STEP_STATUSES:
        print(json.dumps({"error": f"bad step status {changes['status']!r} (one of {STEP_STATUSES})"}))
        return 1
    step.update(changes)
    doc["updated"] = store.today()
    _save(doc, PLANS)
    return emit({"ok": True, "plan": plan.get("id"), "step": step})


def cmd_check(args) -> int:
    r = check()
    print(json.dumps(r, indent=2, ensure_ascii=False))
    return 0 if r["ok"] else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="features.py", description="the BOS feature ledger and implementation plan ledger")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("list"); p.add_argument("--status"); p.add_argument("--phase")
    p = sub.add_parser("show"); p.add_argument("id")
    p = sub.add_parser("add"); p.add_argument("--title", required=True); p.add_argument("--summary", required=True)
    p.add_argument("--status", default="proposed"); p.add_argument("--phase", default="backlog")
    p.add_argument("--done-when", dest="done_when")
    p = sub.add_parser("set"); p.add_argument("id"); p.add_argument("changes", nargs="+")
    p = sub.add_parser("step"); p.add_argument("feature"); p.add_argument("step"); p.add_argument("changes", nargs="+")
    p = sub.add_parser("step-add"); p.add_argument("feature"); p.add_argument("--title", required=True); p.add_argument("--status", default="todo")
    p = sub.add_parser("check")
    args = ap.parse_args(argv)
    fn = {"list": cmd_list, "show": cmd_show, "add": cmd_add, "set": cmd_set,
          "step": cmd_step, "step-add": cmd_step_add, "check": cmd_check}[args.cmd]
    return fn(args)


if __name__ == "__main__":
    sys.exit(main())
