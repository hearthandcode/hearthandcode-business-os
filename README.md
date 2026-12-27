# Hearth & Code — Business OS

A personal operating system for a one-person research studio: one registry for
every module, seam and project across the repositories; a documentation index
beside it; a desk you read and work through; and a feature ledger that says
what the system is for and how each piece gets built.

This is the **public distribution** — the kernel, the desk, the design notes,
the ledgers. The author's living instance (the real business, the real
projects) stays private; what is here is the method.

## What is in here

| part | path | what |
|---|---|---|
| kernel | `bos/migrations/0001-bos.sql`, `bos/config.example.yaml`, `tools/bos_*.py`, `tools/docs_*.py` | Postgres schema `bos`; the registry sync; the `/api/v1` read API; the LanceDB docs index |
| desk | `surface/` | the React shell over `/api/v1` — Modules, Docs, Embeddings, Features and more |
| design | `design/` | how it works — `BOS-v1`, `MODULE-CONTRACT`, `POSTGRES-CMS`, `AGENT-API`, `DESIGN-SYSTEM`, `FEATURE-LEDGER`, `DOCS-EMBEDDING`, `OPEN-SOURCE` |
| ledgers | `bos/FEATURES.yaml`, `bos/IMPLEMENTATION-PLAN.yaml` | the feature ledger and the implementation plan ledger — what the system is for, how it is built |
| lineage | `LINEAGE.md`, `LINEAGE.sha256` | the scrubbed record of how it was built by using itself |

## The shape, in one breath

```
repositories (the canon)  →  bos_sync.py  →  Postgres schema bos  →  /api/v1  →  the desk
                                                 ↓
                                           docs_index.py → LanceDB (project docs)
```

Everything in the registry is a **projection**: the repositories are the ground;
the registry is rebuilt from them in seconds. The two syncs (`bos_sync.py` for
the registry, `docs_index.py` for the docs index) are idempotent and checkable
(`--check` exits 1 on drift).

## Getting started

**`INSTALL.md`** is the runbook (config → Postgres → first source → `/api/v1` →
optional docs index + surface); **`QUICKSTART.md`** is the five-minute path.

## Getting oriented

1. `design/BOS-v1.md` — what the BOS is and the four planes (canon · registry · surface · agents).
2. `design/POSTGRES-CMS.md` — the schema.
3. `design/MODULE-CONTRACT.md` — `bos/module.yaml` and how a module is added.
4. `bos/FEATURES.yaml` + `bos/IMPLEMENTATION-PLAN.yaml` — what has been built and what is next.
5. `LINEAGE.md` — how this was built by using itself.

## Status and licence

Early: the kernel and the design are here; the install/quickstart and a starter
instance are the next slice.

**Licence:** code is **Apache-2.0** (`LICENSE`); the written material is
**CC-BY-4.0** (`LICENSE-CC-BY-4.0`) — see `LICENSING.md`.
