#!/usr/bin/env python3
"""bos_db.py — the Postgres helpers for the BOS registry (schema `bos`).

A thin wrapper over `psql` on PATH: the connection comes from BOS_PG_HOST /
BOS_PG_PORT / BOS_PG_USER / BOS_PG_DB (defaults below) and the password from
~/.pgpass — never read or printed here. Used by tools/bos_sync.py (the sync)
and tools/bos_api.py (the /api/v1 read surface of tools/biz_surface.py).
"""

from __future__ import annotations

import json
import os
import subprocess

import bos_config

PG = bos_config.pg()


def psql_exec(script: str) -> str:
    cmd = ["psql", "-X", "-q", "-v", "ON_ERROR_STOP=1", "-h", PG["host"], "-p", str(PG["port"]),
           "-U", PG["user"], "-d", PG["db"], "-At", "-F", "\x1f"]
    p = subprocess.run(cmd, input=script, text=True, capture_output=True)
    if p.returncode != 0:
        raise RuntimeError("psql failed: " + ((p.stderr or p.stdout).strip()[:3000]))
    return p.stdout


def psql_query(sql: str) -> list[list[str]]:
    out = psql_exec(sql)
    return [line.split("\x1f") for line in out.splitlines() if line]


def json_query(sql: str):
    """Run a query whose single cell is JSON (json_agg / json_build_object) and parse it."""
    out = psql_exec(sql).strip()
    if not out:
        return None
    return json.loads(out)


def lit(v) -> str:
    if v is None:
        return "NULL"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return repr(v)
    return "'" + str(v).replace("'", "''") + "'"


def lit_arr(values) -> str:
    vals = [str(x) for x in (values or [])]
    return "ARRAY[" + ",".join(lit(v) for v in vals) + "]::text[]"


def lit_jsonb(obj) -> str:
    return lit(json.dumps(obj, ensure_ascii=False, default=str)) + "::jsonb"


def event(actor: str, kind: str, object: str | None = None, payload: dict | None = None):
    """Append one row to bos.events (append-only). Returns the event id; raises on failure."""
    out = psql_exec(
        "INSERT INTO bos.events (actor, kind, object, payload) VALUES ("
        + ", ".join([lit(str(actor or "owner")), lit(str(kind)), lit(object), lit_jsonb(payload or {})])
        + ") RETURNING id;"
    ).strip()
    return int(out) if out else None
