# Documentation surface and embedding surface — LanceDB for project-management docs

Two new surfaces for the BOS, plus the index behind them:

- **the documentation surface** — browse and search the project documentation:
  design docs, decisions, architecture diagrams, READMEs, specs (mostly
  markdown) and the structured YAML ledgers.
- **the embedding surface** — a **LanceDB** index beside the Postgres RAG layer,
  **strictly for project management**: a small, fast, rebuildable store with
  structured filters.
- the **index** (`tools/docs_index.py`) that chunks, embeds and writes it.

**Status 2026-12-27 (D1, landed):** `bos/docs-sources.yaml` + `tools/docs_index.py` + the
LanceDB index at `~/.local/share/hearthandcode/bos/lance/` — 394 documents → 6,016
chunks (business 65/465, harness 263/4,922, caw 27/305, sacred 29/273, ops 10/51),
1 mermaid diagram chunk, 66 YAML record chunks. `--check` fresh; `--search` works.
The indexer needs the venv `~/.local/share/hearthandcode/bos/venv` (lancedb 0.42.1,
pyarrow 27.0.0, pyyaml).

## Why a sidecar, not the Postgres RAG layer

The document engine's RAG (`document_engine` schema, ~1M chunks, 1024-d) is the
scholarly / corpus store: large, general, slow-moving. Project-management docs
are the opposite: small (hundreds of files), fast-changing, and they want
metadata filters (`module_id`, `doc_kind`, `record_id`).

**LanceDB** is embedded and columnar (Lance/Arrow on disk — no server to
run), supports vector search with SQL-style filters, and full-text (FTS) on the
same table. It is rebuildable from the repositories; the Postgres RAG schema is
never written. The directory is a sidecar: `~/.local/share/hearthandcode/bos/lance/`.

## What gets indexed (strictly project management)

| source | what |
|---|---|
| `hearth-and-code-business` | `design/*.md`, `bos/*.yaml`, `bos/README.md`, `REORIENTATION.md`, `AGENTS.md`, `threads/THREADS.yaml`, `security/*.md` + `RISK-REGISTER.yaml`, `vault/**/*.md`, `projects/*/LOG.md` |
| `liber-cognitecti-harness` | `docs/design/*.md` (239 files), `docs/*.md` |
| `cognitecti-agentic-workflows` | `docs/`, `vault/`, `paas/README.md`, `python/README.md` |
| `liber-cognitecti-corpus` | `projects/*/project.yaml` + the C04 architecture/design docs (start small) |
| `hearthandcode-science-of-the-sacred` | `docs/`, package READMEs |
| `hearthandcode-cloud-ops` | `docs/`, `apps/*/README.md` |

`sources` lives in `bos/docs-sources.yaml` (globs per repo). Only paths listed
there are indexed.

## The chunk model — one table `bos_docs`

| column | type | |
|---|---|---|
| `id` | string | chunk id = sha256(doc_id + heading + seq) |
| `doc_id` | string | repo-relative path (or corpus node id) |
| `module_id` | string | `bos/registry`, `harness/c-ir`, `business/P0001` … (from the module map) |
| `namespace` | string | corpus · business · harness · caw · sacred · ops |
| `doc_kind` | string | `design` · `readme` · `decision` · `thread` · `feature` · `plan` · `risk` · `manifest` · `diagram` · `spec` · `note` · `research` |
| `record_id` | string | for YAML record chunks: `FEAT-012`, `TH-011`, `R-001` … |
| `source_kind` | string | `md` · `yaml` · `mermaid` |
| `heading` | string | the heading path (`2 · The four planes`) |
| `seq` | int | chunk index in the document |
| `text` | string | the chunk text |
| `sha256` | string | sha256 of the chunk text |
| `updated_at` | timestamp | |
| `vector` | fixed_size_list<float32>[1024] | the embedding |

### Chunking rules

- **markdown** → one chunk per heading section (H1–H3). A section over ~1,200
  characters splits at paragraph boundaries with a small overlap. `heading` is
  the section path.
- **mermaid / diagram blocks** (` ```mermaid … ``` `) → one chunk each:
  `doc_kind = diagram`, `source_kind = mermaid`, text = the diagram type, its
  first line (title) and the source; the section heading is prefixed for
  context. (Architecture diagrams are in `harness/docs/design/architecture-guide.md`
  and the design docs.)
- **YAML** — two views, so the data is *structured*, not dumped:
  - **record chunks** — for the ledger files (features, plans, threads, risks,
    decisions, modules) one chunk per list item, rendered to a text template:
    `feature FEAT-012 — Embedding surface … status: proposed · phase: P4 ·
    summary: … · done_when: …`. `doc_kind = feature`, `record_id = FEAT-012`.
    This is what makes "who is working on the embedding surface?" a semantic
    query.
  - **structured chunks** — the file's nested maps flattened to `key: value`
    lines (no big blobs), so a query can hit a field name or value; plus a
    short file header chunk.
- Skip: JSON schemas, lock files, build output, anything not in `docs-sources`.

## Embedding

- `POST http://127.0.0.1:7813/v1/embeddings` with `{"model": "documents/embed",
  "input": [...]}` → **qwen3-embedding:0.6b**, 1024-d (same route the document
  engine uses; verified: dim 1024).
- Batch 32 chunks per call; record `embed_model`, `embed_dim`, `embed_rev` in
  the index-state row.
- The embedding call goes only to the loopback gateway. The LanceDB index is
  separate from Postgres — `document_engine` is never written.

## Incremental index and state

`bos_docs_state` (a second Lance table, one row per source): `source`,
`as_of`, `documents`, `chunks`, `model`, `digest`.

`tools/docs_index.py`: for each doc → sha256 → unchanged skip; changed → delete
its chunks (`table.delete("doc_id = '…'")`) and re-add; removed → delete.
`--check` compares the index state with the sources (the same pattern as
`bos_sync.py --check`).

## Query API and surfaces

```
GET /api/v1/docs/state                                 → index state (sources, documents, chunks, model, dim)
GET /api/v1/docs/list?namespace=&doc_kind=&q=&limit=   → the indexed documents (browse)
GET /api/v1/docs/search?q=&namespace=&doc_kind=&limit= → ranked chunks (embed q → vector search + filters)
GET /api/v1/docs/doc?id=<doc_id>                       → one document: its chunks in order
GET /api/v1/docs                                       → alias of /docs/list
```

**Status 2026-12-27 (D3, landed):** `/api/v1/docs/check` (index vs sources — per
source fresh/stale/missing) and `/api/v1/docs/reindex` (GET status, POST starts
the indexer in a background thread, one at a time) + the **Embeddings** tab
(state, per-source counts, staleness, reindex). The Modules and Docs tabs are
now tree navigation (namespace → module / namespace → doc kind → doc) with the
module page or the document's chunks in a pane to the right.

**Status 2026-12-27 (D2, landed):** the routes are live in `tools/docs_api.py`
(called by `bos_api.get`); the desk runs the venv python (it carries lancedb);
the **Docs** tab lists the 394 documents, filters by namespace/doc kind, runs a
semantic search and opens a document. The Embeddings tab is D3.

- **Docs tab** — browse by module / doc_kind, search, result snippets with the
  heading path, a document view.
- **Embeddings tab** — index state: documents, chunks, model, as_of, per-source
  counts, stale docs; a reindex trigger (runs the indexer).
- FTS on the same table (`create_index(..., config=FTS())` in LanceDB ≥ 0.25)
  for keyword and hybrid search — the spike proved it works.

## Spike evidence (2026-12-27)

- `lancedb 0.42.1` + `pyarrow 27.0.0` in a throwaway venv: table created, vector
  search returned the expected row, FTS index built and `query_type='fts'`
  matched the expected row.
- gateway `POST /v1/embeddings` → `qwen3-embedding:0.6b`, vector length 1024.

## Phases

| phase | what |
|---|---|
| **D1** | `bos/docs-sources.yaml`, `tools/docs_index.py` (chunk + embed + write), `bos_docs` + state — **landed 2026-12-27** |
| **D2** | `tools/bos_api.py` doc routes; the **Docs** tab (browse, search, doc view) — **landed 2026-12-27** |
| **D3** | the **Embeddings** tab (state, counts, stale, reindex); `/docs/check`, `/docs/reindex` — **landed 2026-12-27** |
| **D4** | the indexer on the 15-min timer, beside `bos_sync` |

## Boundaries / non-claims

- Strictly project-management docs — no scholarly/corpus RAG, no writes to
  `document_engine`.
- The LanceDB directory is derived and rebuildable: delete it and re-index.
- Loopback only; no secrets, no personal data beyond what the docs already hold.
- Not built yet: this is the D1–D4 design; the spike is the only run evidence.
