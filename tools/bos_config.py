#!/usr/bin/env python3
"""bos_config.py — the BOS host configuration (bos/config.yaml + environment overrides).

Every BOS tool reads its paths and connection settings here; no tool hard-codes
a host path. Precedence: environment variable > bos/config.yaml > built-in default.

    BOS_ROOT                       the directory the source repositories live under
    BOS_OWNER                      the default owner written on module manifests
    BOS_PG_HOST / PORT / USER / DB Postgres (schema bos)
    BOS_GATEWAY                    the gateway base URL (embeddings)
    BOS_EMBED_MODEL / BOS_EMBED_DIM / BOS_GATEWAY_KEY
    BOS_LANCE_DIR                  the LanceDB docs index directory
    BOS_DESK_PORT                  the desk API port
"""

from __future__ import annotations

import os
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
FILE = ROOT / "bos" / "config.yaml"

_DEFAULTS = {
    "root": "~/devel/hearthandcode/internal",
    "owner": "",
    "postgres": {"host": "127.0.0.1", "port": 55432, "user": "pi_exocore_dev", "db": "exocore_rag"},
    "gateway": {"url": "http://127.0.0.1:7813", "embed_model": "documents/embed", "embed_dim": 1024,
                "key_file": "~/.config/hearthandcode/providers/gateway.key"},
    "docs": {"lance_dir": "~/.local/share/hearthandcode/bos/lance",
             "venv": "~/.local/share/hearthandcode/bos/venv"},
    "desk": {"host": "127.0.0.1", "port": 5292, "static_dir": "surface/dist"},
}


def _merge(a: dict, b: dict) -> dict:
    out = dict(a)
    for k, v in (b or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def load() -> dict:
    """The merged config: defaults <- bos/config.yaml <- environment (per accessor)."""
    doc = {}
    if FILE.exists():
        doc = yaml.safe_load(FILE.read_text()) or {}
    return _merge(_DEFAULTS, doc)


_CFG: dict | None = None


def cfg() -> dict:
    global _CFG
    if _CFG is None:
        _CFG = load()
    return _CFG


def reset() -> None:
    """Drop the cached config (tests, or after editing bos/config.yaml)."""
    global _CFG
    _CFG = None


# ── the accessors the tools call ─────────────────────────────────────────────

def sources_root() -> str:
    return os.environ.get("BOS_ROOT") or cfg()["root"]


def owner() -> str:
    return os.environ.get("BOS_OWNER") or str(cfg().get("owner") or "")


def pg() -> dict:
    c = cfg()["postgres"]
    return {
        "host": os.environ.get("BOS_PG_HOST", c.get("host")),
        "port": int(os.environ.get("BOS_PG_PORT", c.get("port"))),
        "user": os.environ.get("BOS_PG_USER", c.get("user")),
        "db": os.environ.get("BOS_PG_DB", c.get("db")),
    }


def gateway_url() -> str:
    return os.environ.get("BOS_GATEWAY") or cfg()["gateway"]["url"]


def embed_model() -> str:
    return os.environ.get("BOS_EMBED_MODEL") or cfg()["gateway"]["embed_model"]


def embed_dim() -> int:
    return int(os.environ.get("BOS_EMBED_DIM") or cfg()["gateway"]["embed_dim"])


def key_file() -> str:
    return os.environ.get("BOS_GATEWAY_KEY") or cfg()["gateway"]["key_file"]


def lance_dir() -> str:
    return os.environ.get("BOS_LANCE_DIR") or cfg()["docs"]["lance_dir"]


def venv_dir() -> str:
    return os.environ.get("BOS_VENV") or cfg()["docs"]["venv"]


def desk_port() -> int:
    return int(os.environ.get("BOS_DESK_PORT") or cfg()["desk"]["port"])


def desk_host() -> str:
    return os.environ.get("BOS_DESK_HOST") or cfg()["desk"]["host"]


if __name__ == "__main__":
    import json
    import sys
    data = cfg()
    if len(sys.argv) > 1 and sys.argv[1] == "--json":
        print(json.dumps(data, indent=2))
    else:
        for k in ("root", "owner"):
            print(f"{k}: {data.get(k)}")
        print("postgres:", pg())
        print("gateway:", gateway_url(), embed_model(), embed_dim())
        print("lance_dir:", lance_dir())
        print("desk:", desk_host(), desk_port())
