# Module contract — `bos/module.yaml` (schema `hcc.bos.module.v1`)

A module is the unit the BOS registers. It is **data**, not code: a manifest
beside the thing it describes, read by `tools/bos_sync.py` into `bos.modules`.

## Where the manifest lives

- one module: `<repo>/bos/module.yaml`
- several from one repo: `<repo>/bos/modules.yaml`, a list under `modules:`
- a repo with no `bos/` directory contributes no modules except what a
  collector derives (the corpus project catalog, for example — see below).

## Fields

| field | required | type | meaning |
|---|---|---|---|
| `id` | yes | text | `<namespace>/<slug>`, lower-kebab; stable; never reused |
| `kind` | yes | enum | `project` · `seam` · `service` · `domain` · `agent` · `ledger` |
| `title` | yes | text | one line |
| `status` | yes | enum | `proposed` · `active` · `paused` · `blocked` · `complete` · `retired` |
| `summary` | yes | text | 1–3 sentences: what it is and why it exists |
| `owner` | no | text | default `the author` |
| `repo` | no | text | repository name (e.g. `liber-cognitecti-harness`) |
| `path` | no | text | repo-relative path of the thing (a file or a directory) |
| `canonical_ref` | no | text | the canonical locator: corpus node id, or repo path, or URL |
| `provides` | no | list | the seams / capabilities it exposes |
| `depends_on` | no | list | module ids it needs |
| `docs` | no | list | repo-relative paths of its design documents |
| `threads` | no | list | thread ids in `threads/THREADS.yaml` (e.g. `TH-003`) |
| `tags` | no | list | free labels |
| `data_class` | no | enum | `public` · `internal` · `confidential` · `restricted` (default `internal`) |
| `manifest_version` | no | int | schema revision; default 1 |

The sync derives `manifest_sha256` and `synced_at`; those are never authored.

## Template

```yaml
---
schema: hcc.bos.module.v1
id: harness/c-ir
kind: seam
title: C-IR — the Cognitecti Intermediate Representation
status: active
owner: the author
repo: liber-cognitecti-harness
path: docs/design/C-IR.v0.2.md
canonical_ref: C04_IMPLEMENTATION/liber-cognitecti-harness/...
summary: >-
  The typed intermediate representation with the epistemic label lattice, fuel
  class, provenance manifest and dialect lock — the language seam under the
  harness and the workflow PaaS.
provides: [label-lattice, fuel-class, provenance-manifest, dialect-lock]
depends_on: [harness/sigil, harness/defform]
docs: [docs/design/C-IR.v0.2.md, crates/cognitecti-cir/src/label.rs]
threads: []
tags: [language, cir, epistemic]
data_class: internal
---
```

## Relation vocabulary (`bos.module_edges`)

`depends_on` · `provides` · `consumes` · `implements` · `extends` · `documents`
· `governs` · `same_as` (an alias of an existing project/catalog record) ·
`supersedes` · `blocked_by` (derived from `projects/REGISTRY.yaml` `blocked_by`).

Every edge carries `provenance` and `falsifier` — the Spandala rule: an edge is a
claim and the claim names how it would be retired.

## Manifest → registry (as implemented in P1)

- `depends_on: [id, ...]` → a `depends_on` edge in `bos.module_edges`;
- `edges: [{to, relation, falsifier}]` → an edge with that relation;
- `provides`, `docs`, `threads`, `tags` → text[] columns on `bos.modules`;
- `manifest_sha256` = sha256 of the manifest file bytes;
- a manifest row overrides a derived row with the same id.

## Collector-derived modules

Some sources already have a project catalog, so no hand manifest is needed:

| source | derived from | id |
|---|---|---|
| liber-cognitecti-corpus | `projects/PROJECTS.yaml` + `projects/<slug>/project.yaml` | `corpus/<slug>` (e.g. `corpus/cognitecti-agentic-workflows` for LCC-028) |
| cognitecti-agentic-workflows | `projects/PROJECTS.yaml` | `caw/<slug>` |
| hearth-and-code-business | `projects/REGISTRY.yaml` | `business/P0001` … |
| liber-cognitecti-harness | `coordination/topology.v1.yaml` top-level entries + hand manifests for the named seams | `harness/<name>` |
| hearthandcode-cloud-ops | `apps/` and `infrastructure/` overlays | `ops/<name>` |
| hearthandcode-science-of-the-sacred | `apps/`, `packages/` | `sacred/<name>` |

A derived module is a **projection** of the catalog record — the catalog stays
canonical. A hand manifest adds what the catalog does not carry (seams,
`provides`, `docs`).

## Reconciliation rules of `bos_sync.py`

1. read every manifest; validate against the fields above; a bad manifest is a
   `bos.sync_error` row and the rest of the sync continues;
2. upsert by `id`; compare the stored `manifest_sha256` — unchanged rows are
   skipped;
3. a module previously synced and now absent is marked `status: retired` — never
   deleted (deprecation over deletion);
4. derived modules are upserted from their catalogs, namespaced by source;
5. write one `bos.projection_state` row per source with `as_of` and the source
   digest;
6. report: `{ok, added, updated, retired, unchanged, errors}`.

## Adding a module — the five-minute recipe

```bash
# in the module's repo
$EDITOR bos/module.yaml          # copy the template, change id/title/summary
cd ../hearth-and-code-business
python3 tools/bos_sync.py        # the row appears in bos.modules
python3 tools/bos_sync.py --check
```

No code, no schema change, no PR to this repository — the module is registered
the moment its manifest is read.
