-- bos/migrations/0001-bos.sql — the BOS registry schema (schema bos).
--
-- Phase P1 of the BOS design (design/POSTGRES-CMS.md). Idempotent: safe to re-run.
-- Applied as the postgres superuser (the role that owns the schema):
--   docker exec -i exocore-pg18-postgres-1 psql -U postgres -d exocore_rag -v ON_ERROR_STOP=1 < bos/migrations/0001-bos.sql
-- The application role pi_exocore_dev gets USAGE + CREATE on the schema and
-- default privileges on the tables and sequences created here.
-- Projection, not canon: everything in bos is rebuildable by tools/bos_sync.py
-- except bos.events (append-only, written by the API).
--
-- 2026-12-26.

BEGIN;

CREATE SCHEMA IF NOT EXISTS bos;

GRANT USAGE, CREATE ON SCHEMA bos TO pi_exocore_dev;
ALTER DEFAULT PRIVILEGES IN SCHEMA bos GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO pi_exocore_dev;
ALTER DEFAULT PRIVILEGES IN SCHEMA bos GRANT USAGE, SELECT ON SEQUENCES TO pi_exocore_dev;

-- ── meta ────────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS bos.schema_meta (
  version    int PRIMARY KEY,
  name       text NOT NULL,
  applied_at timestamptz NOT NULL DEFAULT now(),
  note       text
);

-- ── modules — the atom ──────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS bos.modules (
  id              text PRIMARY KEY,
  source          text NOT NULL,            -- the bos.sources.yaml source name
  namespace       text NOT NULL,            -- first id segment
  kind            text NOT NULL CHECK (kind IN ('project','seam','service','domain','agent','ledger')),
  title           text NOT NULL,
  status          text NOT NULL CHECK (status IN ('proposed','active','paused','blocked','complete','retired')),
  source_status   text,                     -- the source catalog's own status word
  owner           text,
  repo            text,
  path            text,
  canonical_ref   text,
  summary         text,
  provides        text[] NOT NULL DEFAULT '{}',
  docs            text[] NOT NULL DEFAULT '{}',
  threads         text[] NOT NULL DEFAULT '{}',
  tags            text[] NOT NULL DEFAULT '{}',
  data_class      text NOT NULL DEFAULT 'internal',
  manifest_sha256 text,                     -- sha256 of bos/module*.yaml when hand-authored
  content_sha256  text NOT NULL,            -- sha256 of the semantic fields; unchanged => no update
  synced_at       timestamptz NOT NULL DEFAULT now(),
  created_at      timestamptz NOT NULL DEFAULT now(),
  updated_at      timestamptz NOT NULL DEFAULT now()
);
ALTER TABLE bos.modules ADD COLUMN IF NOT EXISTS docs    text[] NOT NULL DEFAULT '{}';
ALTER TABLE bos.modules ADD COLUMN IF NOT EXISTS threads text[] NOT NULL DEFAULT '{}';
CREATE INDEX IF NOT EXISTS modules_kind_idx    ON bos.modules (kind);
CREATE INDEX IF NOT EXISTS modules_status_idx  ON bos.modules (status);
CREATE INDEX IF NOT EXISTS modules_source_idx  ON bos.modules (source);
CREATE INDEX IF NOT EXISTS modules_ns_idx      ON bos.modules (namespace);
CREATE INDEX IF NOT EXISTS modules_search_idx  ON bos.modules
  USING gin (to_tsvector('simple', coalesce(id,'') || ' ' || coalesce(title,'') || ' ' || coalesce(summary,'')));

CREATE TABLE IF NOT EXISTS bos.module_edges (
  src        text NOT NULL REFERENCES bos.modules(id) ON DELETE CASCADE,
  dst        text NOT NULL REFERENCES bos.modules(id) ON DELETE CASCADE,
  relation   text NOT NULL CHECK (relation IN ('depends_on','provides','consumes','implements','extends','documents','governs','same_as','supersedes','blocked_by')),
  weight     real,
  provenance text,
  falsifier  text,
  status     text NOT NULL DEFAULT 'active',
  source     text,
  PRIMARY KEY (src, dst, relation)
);
ALTER TABLE bos.module_edges DROP CONSTRAINT IF EXISTS module_edges_relation_check;
ALTER TABLE bos.module_edges ADD CONSTRAINT module_edges_relation_check CHECK (relation IN ('depends_on','provides','consumes','implements','extends','documents','governs','same_as','supersedes','blocked_by'));

-- ── threads — the resume contract ───────────────────────────────────────────
CREATE TABLE IF NOT EXISTS bos.threads (
  id             text PRIMARY KEY,
  source         text NOT NULL DEFAULT 'threads/THREADS.yaml',
  module_id      text REFERENCES bos.modules(id) ON DELETE SET NULL,
  project        text,
  title          text NOT NULL,
  status         text NOT NULL CHECK (status IN ('open','active','paused','closed')),
  goal           text,
  state          text,
  next_action    text,
  resume         text,
  blockers       jsonb NOT NULL DEFAULT '[]',
  refs           jsonb NOT NULL DEFAULT '[]',
  opened         date,
  updated        date,
  closed         date,
  content_sha256 text NOT NULL,
  synced_at      timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS threads_module_idx ON bos.threads (module_id);
CREATE INDEX IF NOT EXISTS threads_status_idx ON bos.threads (status);

CREATE TABLE IF NOT EXISTS bos.thread_log (
  thread_id text NOT NULL REFERENCES bos.threads(id) ON DELETE CASCADE,
  at        date NOT NULL,
  text      text NOT NULL,
  PRIMARY KEY (thread_id, at, text)
);

CREATE TABLE IF NOT EXISTS bos.work_items (
  id         text PRIMARY KEY,
  thread_id  text REFERENCES bos.threads(id) ON DELETE SET NULL,
  title      text NOT NULL,
  status     text NOT NULL DEFAULT 'todo',
  ord        int,
  due        date,
  note       text
);

-- ── the agent layer (proposals only) ────────────────────────────────────────
CREATE TABLE IF NOT EXISTS bos.agents (
  id     text PRIMARY KEY,
  name   text NOT NULL,
  lens   text,
  role   text,
  enabled boolean NOT NULL DEFAULT true,
  source text
);

CREATE TABLE IF NOT EXISTS bos.proposals (
  id            text PRIMARY KEY,
  at            timestamptz,
  run           text,
  agent         text NOT NULL,
  kind          text NOT NULL,
  project       text,
  text          text NOT NULL,
  rationale     text,
  status        text NOT NULL CHECK (status IN ('pending','accepted','rejected')),
  decided_at    timestamptz,
  decision_note text,
  applied       text,
  status_value  text,
  source        text
);

CREATE TABLE IF NOT EXISTS bos.runs (
  id            text PRIMARY KEY,
  at            timestamptz,
  agent         text NOT NULL,
  model         text,
  prompt_sha256 text,
  duration_ms   int,
  status        text NOT NULL,
  note          text,
  proposals     jsonb NOT NULL DEFAULT '[]',
  skipped       jsonb NOT NULL DEFAULT '[]',
  source        text
);

-- ── risks, decisions, ledger entries ────────────────────────────────────────
CREATE TABLE IF NOT EXISTS bos.risks (
  id             text PRIMARY KEY,
  source         text NOT NULL,
  module_id      text REFERENCES bos.modules(id) ON DELETE SET NULL,
  title          text NOT NULL,
  category       text,
  status         text NOT NULL,
  severity       text NOT NULL,
  owner          text,
  evidence       text,
  mitigation     text,
  review_on      date,
  content_sha256 text NOT NULL,
  synced_at      timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS bos.decisions (
  id             text PRIMARY KEY,
  source         text NOT NULL,
  module_id      text REFERENCES bos.modules(id) ON DELETE SET NULL,
  date           date,
  decision       text NOT NULL,
  rationale      text,
  authority      text,
  status         text,
  supersedes     text,
  superseded_by  text,
  reversal       text,
  note           text,
  content_sha256 text NOT NULL,
  synced_at      timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS bos.ledger_entries (
  key            text PRIMARY KEY,           -- <source>:<project>:<ledger>:<entry id>
  source         text NOT NULL,
  project        text,
  module_id      text REFERENCES bos.modules(id) ON DELETE SET NULL,
  ledger         text NOT NULL,
  entry_id       text NOT NULL,
  title          text,
  status         text,
  date           date,
  summary        text,
  body           jsonb NOT NULL DEFAULT '{}',
  refs           jsonb NOT NULL DEFAULT '[]',
  content_sha256 text NOT NULL,
  synced_at      timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ledger_entries_module_idx ON bos.ledger_entries (module_id);
CREATE INDEX IF NOT EXISTS ledger_entries_source_idx ON bos.ledger_entries (source);

-- ── artifacts — the index only (content stays in the repos) ─────────────────
CREATE TABLE IF NOT EXISTS bos.artifacts (
  id        text PRIMARY KEY,
  source    text NOT NULL,
  module_id text REFERENCES bos.modules(id) ON DELETE SET NULL,
  path      text,
  kind      text,
  sha256    text,
  title     text,
  bytes     bigint,
  synced_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS artifacts_module_idx ON bos.artifacts (module_id);
CREATE INDEX IF NOT EXISTS artifacts_source_idx ON bos.artifacts (source);

-- ── metrics ─────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS bos.metrics (
  at        date NOT NULL,
  name      text NOT NULL,
  module_id text NOT NULL DEFAULT '',
  source    text NOT NULL DEFAULT '',
  value     numeric NOT NULL,
  unit      text,
  PRIMARY KEY (at, name, module_id, source)
);

-- ── the append-only audit log ───────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS bos.events (
  id      bigserial PRIMARY KEY,
  at      timestamptz NOT NULL DEFAULT now(),
  actor   text NOT NULL,
  kind    text NOT NULL,
  object  text,
  payload jsonb NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS events_at_idx ON bos.events (at);

CREATE OR REPLACE FUNCTION bos.events_append_only() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION 'bos.events is append-only';
END $$;
DROP TRIGGER IF EXISTS events_append_only ON bos.events;
CREATE TRIGGER events_append_only
  BEFORE UPDATE OR DELETE ON bos.events
  FOR EACH ROW EXECUTE FUNCTION bos.events_append_only();

-- ── sync state ──────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS bos.projection_state (
  source        text PRIMARY KEY,
  as_of         timestamptz NOT NULL,
  source_digest text NOT NULL,
  counts        jsonb NOT NULL DEFAULT '{}',
  ok            boolean NOT NULL DEFAULT true,
  note          text
);

CREATE TABLE IF NOT EXISTS bos.sync_errors (
  at     timestamptz NOT NULL DEFAULT now(),
  source text,
  item   text,
  error  text
);

-- ── views ───────────────────────────────────────────────────────────────────
CREATE OR REPLACE VIEW bos.v_module_status AS
SELECT m.id, m.namespace, m.kind, m.status, m.title, m.repo,
       count(DISTINCT t.id) FILTER (WHERE t.status IN ('open','active')) AS open_threads,
       count(DISTINCT r.id) FILTER (WHERE r.status = 'open' AND r.severity IN ('high','critical')) AS open_high_risks,
       max(t.updated) AS last_thread_update
FROM bos.modules m
LEFT JOIN bos.threads t ON t.module_id = m.id
LEFT JOIN bos.risks r ON r.module_id = m.id
GROUP BY m.id, m.namespace, m.kind, m.status, m.title, m.repo;

CREATE OR REPLACE VIEW bos.v_work_queue AS
SELECT t.id, t.module_id, t.title, t.status, t.next_action, t.updated
FROM bos.threads t
WHERE t.status IN ('open','active')
ORDER BY t.updated DESC NULLS LAST;

CREATE OR REPLACE VIEW bos.v_freshness AS
SELECT source, as_of, source_digest, counts, ok, note
FROM bos.projection_state
ORDER BY source;

-- ── meta row + privileges ───────────────────────────────────────────────────
INSERT INTO bos.schema_meta (version, name, note)
VALUES (1, 'bos-registry-v1',
        'P1: modules, module_edges, threads, thread_log, work_items, agents, proposals, runs, risks, decisions, ledger_entries, artifacts, metrics, events, projection_state, sync_errors')
ON CONFLICT (version) DO NOTHING;

GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA bos TO pi_exocore_dev;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA bos TO pi_exocore_dev;

COMMIT;
