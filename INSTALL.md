# Install — Hearth & Code Business OS

The runbook for a fresh install of the public distribution: a Postgres schema
`bos` filled from your source repositories, the `/api/v1` read API, and
(optional) the LanceDB docs index and the surface.

Every step is idempotent and ends with a check. Steps 1–5 are the quickstart;
6–7 are optional extras.

## What you need

| tool | why | check |
|---|---|---|
| `python3` ≥ 3.10 + PyYAML | the kernel | `python3 -c "import yaml"` |
| Postgres ≥ 15 | schema `bos` | `psql --version` |
| `lancedb` + `pyarrow` (optional) | the docs index | `python3 -c "import lancedb"` |
| an OpenAI-compatible `/v1/embeddings` endpoint (optional) | the docs index | see §6 |
| `bun` (optional) | build the surface | `bun --version` |

If PyYAML is missing: `python3 -m pip install pyyaml` (or use a venv).
`uv` works too: `uv venv && uv pip install pyyaml` then use `.venv/bin/python`.

## 1 · Clone

```bash
git clone https://github.com/hearthandcode/hearthandcode-business-os
cd hearthandcode-business-os
```

## 2 · Config

```bash
cp bos/config.example.yaml bos/config.yaml
$EDITOR bos/config.yaml
```

Set at least:

- `postgres.host/port/user/db` — your Postgres;
- `root` — the directory where your source repositories will live
  (default `~/devel/bos`).

Every field can be overridden by an environment variable: `BOS_ROOT`,
`BOS_PG_HOST`, `BOS_PG_PORT`, `BOS_PG_USER`, `BOS_PG_DB`, `BOS_GATEWAY`,
`BOS_EMBED_MODEL`, `BOS_EMBED_DIM`, `BOS_GATEWAY_KEY`, `BOS_LANCE_DIR`,
`BOS_DESK_PORT`. Without `bos/config.yaml` the defaults are the author's dev
settings — always copy the example.

Check: `python3 tools/bos_config.py` prints the merged config.

## 3 · The database

```bash
createdb bos            # if it does not exist
psql -d bos -f bos/migrations/0001-bos.sql
```

The migration grants schema privileges to a role named `pi_exocore_dev` (the
author's dev role). Use your own role name instead:

```bash
createuser bos          # once, if you do not have a login role yet
sed 's/pi_exocore_dev/bos/g' bos/migrations/0001-bos.sql | psql -d bos -f -
```

Check:

```bash
psql -d bos -c "select version, name from bos.schema_meta"
psql -d bos -c "\dn"            # shows the schema bos
```

## 4 · A first source — the starter

`examples/starter/` is a tiny source repository: one module (`starter/hello`)
and one document.

```bash
mkdir -p ~/devel/bos
cp -R examples/starter ~/devel/bos/starter
cp bos/sources.example.yaml bos/sources.yaml     # root: ~/devel/bos, source: starter
python3 tools/bos_sync.py
python3 tools/bos_sync.py --check
```

Expect: `starter ok=True changed=True modules=1 …` and then `starter fresh …`.
(`bos/sources.example.yaml` → `bos/sources.yaml` is the source map: namespace,
repo, path, `derive: manifest`.)

## 5 · Query it

```bash
psql -d bos -c "select id, kind, status, title from bos.modules"
```

or over the API:

```bash
python3 tools/bos_serve.py --port 5292 &          # loopback only
curl -s http://127.0.0.1:5292/api/v1/health
curl -s http://127.0.0.1:5292/api/v1/modules | python3 -m json.tool
```

The read routes: `/api/v1/health`, `/modules`, `/modules/<id>`, `/threads`,
`/risks`, `/decisions`, `/ledger`, `/events`, `/search`, `/freshness`, and the
docs routes in §6. A module id may contain slashes — encode it
(`starter%2Fhello`).

## 6 · Optional — the docs index (LanceDB)

```bash
python3 -m pip install lancedb pyarrow            # or into your venv
cp bos/docs-sources.example.yaml bos/docs-sources.yaml
python3 tools/docs_index.py --dry-run             # chunk counts, no writes
python3 tools/docs_index.py                       # chunk + embed + write
python3 tools/docs_index.py --check               # exit 1 when stale
curl -s 'http://127.0.0.1:5292/api/v1/docs/search?q=hello&limit=3'
```

The index writes a LanceDB directory at `docs.lance_dir` (default
`~/.local/share/bos/lance`). Embeddings come from `gateway.url`:
`POST /v1/embeddings` with `{"model": embed_model, "input": [...]}` — set
`embed_model` / `embed_dim` in `bos/config.yaml` for your endpoint
(default: 1024 dimensions). The key is read from `gateway.key_file`.

## 7 · Optional — the surface

```bash
cd surface
bun install
bun build ./src/main.jsx --outdir ./dist --minify --target browser
cp index.html ./dist/index.html
cd ..
python3 tools/bos_serve.py --port 5292            # serves surface/dist at /
```

Note for v0: `surface/` is the author's full instance UI — its Overview tab
reads the business data layer (`/api/state`), which is not part of this
distribution yet. The Modules and Docs views call `/api/v1` and work.

## Verify everything

```bash
python3 tools/bos_sync.py --check
python3 tools/docs_index.py --check      # if you set up §6
python3 tools/features.py check          # the ledgers validate
```

## Troubleshooting

| symptom | fix |
|---|---|
| `psql: error: connection to server …` | check `postgres` in `bos/config.yaml` (or the `BOS_PG_*` environment variables); `psql -d bos -c 'select 1'` first |
| `relation "bos.modules" does not exist` | run §3 — the migration |
| `bos_sync: source root missing` | `root` in `bos/config.yaml` (or `BOS_ROOT`) must point at the directory that holds `starter/` |
| `bos_sync --check` → `stale` | a source changed since the last sync — re-run `python3 tools/bos_sync.py` |
| `ModuleNotFoundError: lancedb` | only the docs index needs it (§6) |
| embedding error from `docs_index.py` | the gateway is unreachable — check `gateway.url` / `key_file` |
| `bos_serve.py`: `/api/v1/docs/*` → 503 | the docs index is not built yet (or its deps are missing) |

## Rollback / uninstall

- drop the database: `dropdb bos`
- remove the local state: `bos/config.yaml`, `bos/sources.yaml`,
  `bos/docs-sources.yaml`, the LanceDB directory (`docs.lance_dir`), and
  `~/devel/bos` (your sources).
- nothing else is written outside the checkout.
