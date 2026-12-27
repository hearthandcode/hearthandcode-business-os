# The Postgres CMS — schema `bos` (design)

The BOS content model in Postgres: the query, join and roll-up layer behind
the desk and the agent API. **Projection, not canon** — rebuildable from the
repos at any time.

## Target

- server `127.0.0.1:55432`, role `pi_exocore_dev`, password from `~/.pgpass`
  (never in a file here);
- database **`exocore_rag`** — already the home of `document_engine` and the
  `spandala_*` instance projections (29 `spandala_*` schemas and counting);
- new schema **`bos`**, beside them; text-id joins only, no cross-schema FK;
- migration files live in the repo: `bos/migrations/0001-bos.sql` — applied by
  `psql -f`, the version recorded in `bos.schema_meta`.

## Tables (sketch — the migration file is the authority when it exists)

```sql
CREATE SCHEMA IF NOT EXISTS bos;

CREATE TABLE bos.schema_meta (
  version int PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now());

CREATE TABLE bos.modules (
  id            text PRIMARY KEY,
  kind          text NOT NULL CHECK (kind IN ('project','seam','service','domain','agent','ledger')),
  title         text NOT NULL,
  status        text NOT NULL DEFAULT 'active',
  owner         text,
  namespace     text,
  repo          text,
  path          text,
  canonical_ref text,
  summary       text,
  tags          text[] NOT NULL DEFAULT '{}',
  data_class    text NOT NULL DEFAULT 'internal',
  manifest_sha256 text,
  synced_at     timestamptz NOT NULL DEFAULT now(),
  created_at    timestamptz NOT NULL DEFAULT now(),
  updated_at    timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE bos.module_edges (
  src text NOT NULL REFERENCES bos.modules(id),
  dst text NOT NULL REFERENCES bos.modules(id),
  relation text NOT NULL,
  weight real,
  provenance text,
  falsifier text,
  status text NOT NULL DEFAULT 'active',
  PRIMARY KEY (src, dst, relation)
);

CREATE TABLE bos.threads (
  id          text PRIMARY KEY,
  module_id   text REFERENCES bos.modules(id),
  title       text NOT NULL,
  status      text NOT NULL CHECK (status IN ('open','active','paused','closed')),
  goal text, state text, next_action text, resume text,
  blockers    jsonb NOT NULL DEFAULT '[]',
  refs        jsonb NOT NULL DEFAULT '[]',
  opened date, updated date, closed date,
  source      text NOT NULL DEFAULT 'threads/THREADS.yaml'
);

CREATE TABLE bos.thread_log (
  thread_id text NOT NULL REFERENCES bos.threads(id),
  at date NOT NULL, text text NOT NULL,
  PRIMARY KEY (thread_id, at, text));

CREATE TABLE bos.work_items (
  id text PRIMARY KEY, thread_id text REFERENCES bos.threads(id),
  title text NOT NULL, status text NOT NULL DEFAULT 'todo',
  ord int, due date, note text);

CREATE TABLE bos.agents (
  id text PRIMARY KEY, name text NOT NULL, lens text, role text,
  enabled boolean NOT NULL DEFAULT true);

CREATE TABLE bos.proposals (
  id text PRIMARY KEY, at timestamptz NOT NULL, run text, agent text NOT NULL,
  kind text NOT NULL, project text, text text NOT NULL, rationale text,
  status text NOT NULL CHECK (status IN ('pending','accepted','rejected')),
  decided_at timestamptz, decision_note text, applied text);

CREATE TABLE bos.runs (
  id text PRIMARY KEY, at timestamptz NOT NULL, agent text NOT NULL,
  model text, prompt_sha256 text, duration_ms int,
  status text NOT NULL, note text, proposals jsonb NOT NULL DEFAULT '[]');

CREATE TABLE bos.risks (
  id text PRIMARY KEY, module_id text REFERENCES bos.modules(id),
  title text NOT NULL, category text, status text NOT NULL DEFAULT 'open',
  severity text NOT NULL, owner text, evidence text, mitigation text,
  review_on date);

CREATE TABLE bos.decisions (
  id text PRIMARY KEY, module_id text REFERENCES bos.modules(id),
  date date NOT NULL, decision text NOT NULL, rationale text,
  authority text, status text DEFAULT 'active', supersedes text);

CREATE TABLE bos.ledger_entries (
  key text PRIMARY KEY,            -- <source>:<project>:<ledger>:<id>
  source text NOT NULL, project text, module_id text,
  ledger text NOT NULL, entry_id text NOT NULL, title text, status text,
  date date, summary text, body jsonb, refs jsonb);

CREATE TABLE bos.artifacts (
  id text PRIMARY KEY,             -- node id, or repo path
  module_id text REFERENCES bos.modules(id),
  path text, kind text, sha256 text, title text, bytes bigint,
  source text);

CREATE TABLE bos.metrics (
  at date NOT NULL, module_id text, name text NOT NULL,
  value numeric NOT NULL, unit text, source text,
  PRIMARY KEY (at, name, module_id, source));

CREATE TABLE bos.events (           -- APPEND-ONLY audit
  id bigserial PRIMARY KEY, at timestamptz NOT NULL DEFAULT now(),
  actor text NOT NULL, kind text NOT NULL, object text,
  payload jsonb NOT NULL DEFAULT '{}');

CREATE TABLE bos.projection_state (
  source text PRIMARY KEY, as_of timestamptz NOT NULL,
  source_digest text, counts jsonb NOT NULL DEFAULT '{}', ok boolean);

CREATE TABLE bos.sync_errors (
  at timestamptz NOT NULL DEFAULT now(), source text, item text, error text);
```

## Views

- `bos.v_module_status` — module · kind · status · open threads · open high
  risks · last thread update (the Modules list in the desk).
- `bos.v_work_queue` — every open/active thread ordered by module, then
  `updated` — the resume queue.
- `bos.v_freshness` — every `projection_state` row with `as_of` and counts.

## Sync (`tools/bos_sync.py`)

`bos_sync.py [--check] [--source corpus|harness|caw|sacred|ops|business]`

| source | reads | writes |
|---|---|---|
| corpus | `projects/PROJECTS.yaml`, `projects/*/project.yaml`, `ledgers.yaml`, `spandala/locus-C*.yaml` counts | `bos.modules` (`corpus/*`), `bos.threads`? no — `bos.ledger_entries`, `bos.artifacts` (counts) |
| harness | `coordination/topology.v1.yaml`, `coordination/workrooms/registry.v1.yaml`, manifest `bos/module.yaml` | `bos.modules` (`harness/*`), `bos.module_edges` |
| caw | `projects/PROJECTS.yaml`, `bos/module.yaml` | `bos.modules` (`caw/*`) |
| sacred | `apps/`, `packages/`, `bos/module.yaml` | `bos.modules` (`sacred/*`) |
| ops | `apps/`, `infrastructure/` | `bos.modules` (`ops/*`) |
| business | `threads/THREADS.yaml`, `agents/*.yaml`, `security/RISK-REGISTER.yaml`, `projects/REGISTRY.yaml`, `books/*`, ledger `decisions` | `bos.threads`, `bos.thread_log`, `bos.agents`, `bos.proposals`, `bos.runs`, `bos.risks`, `bos.decisions`, `bos.metrics`, `bos.modules` (`business/*`) |

Every source reports `{ok, added, updated, retired, unchanged, errors}` and
one `projection_state` row. `--check` exits non-zero when any source is stale.

## Freshness — a real example

`spandala_liber_cognitecti_corpus` in Postgres (read 2026-12-25): 15,672 nodes,
114 edges, **23 projects, 0 ledger entries**. The repo has **26 projects, 22
ledger entries**. The postgres projection is stale. `bos_sync` records this per
source and `bos.v_freshness` shows it; the desk shows a signal. A stale
projection is never silently used as fact.

## Non-claims and boundaries

- No secrets; no personal data beyond what the ledgers already hold locally.
- `bos.events` is append-only — a trigger or a revoked UPDATE/DELETE grant.
- The schema is additive; a column added later is a new migration (`0002-…`).
- **Status 2026-12-26** — applied: `bos/migrations/0001-bos.sql` is the authority.
  The implemented schema adds `source`, `namespace`, `source_status`, `provides`,
  `docs`, `threads`, `content_sha256` on `bos.modules` (and `content_sha256` on
  threads, risks, decisions, ledger entries), `blocked_by` in the relation
  vocabulary, a trigger making `bos.events` append-only, and the three views.
  `tools/bos_sync.py` fills it; `bos/README.md` is the runbook. The DDL sketch
  above is the original design; the migration file wins where they differ.
