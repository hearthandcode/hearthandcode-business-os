# Hearth & Code Business Operating System — design v0.1

*Draft for the owner's review — 2026-12-25. Design only; not yet implemented.*

## 1 · What the BOS is

The Business Operating System (BOS) is the single place where every Hearth & Code
workstream — project, seam, service, domain, thread, agent — is **registered,
seen and steered**.

It is a **control plane over the canon, not a fourth canon**:

- The repositories remain the Single Ground for authored content and digests
  (the corpus Spandala, harness coordination, the CAW loci, the sacred corpus,
  the business books/threads/security register, cloud-ops).
- The BOS indexes that canon, links the pieces, and records the **operating
  decisions** — threads, proposals, accepts, events.
- Invariant: **every BOS object names its canonical locator and its digest.**
  A BOS row without a locator is a bug, not a fact.

Goals: one module per project and seam; new modules added as data, not as
code; threads that a new or compacted session can resume; one register of
docs, ledgers, risks and decisions; an agent-friendly API (agents propose, a
human accepts); one design system shared by the surface and every module page.

Non-goals: not a SaaS project tracker; not a replacement for the repos' own
validators; no secret storage; no automatic effect; no second source of truth.

## 2 · The four planes

| plane | where | owns | written by |
|---|---|---|---|
| **canon** | the repos — YAML / MD / JSONL / SQLite | content, digests, vocabularies | each repo's own tools |
| **registry — the CMS** | Postgres schema `bos` (127.0.0.1:55432, db `exocore_rag`) | modules, edges, threads, proposals, runs, risks, decisions, artifacts, metrics, events | `bos_sync.py` (import) and the desk API (writes) |
| **surface** | React desk — http://127.0.0.1:5290/business (API 127.0.0.1:5292) | the operator's view and forms | the owner |
| **agents** | the roster (`agents/ROSTER.yaml`) | proposals only | the agent runner |

The flow, one direction at a time:

```text
canon  ──(bos_sync: read-only)──▶  bos (Postgres CMS)  ──(API)──▶  surface · agents
                                                                     │
   canon  ◀──(store validation; one writer per object)──  owner accepts a proposal
```

## 3 · The module model

A **module** is the atom. Everything the BOS knows is a module or points at one.

| kind | example | what it is |
|---|---|---|
| `project` | `corpus/LCC-028`, `business/P0001` | a managed work |
| `seam` | `harness/c-ir`, `caw/effect-seam`, `harness/spandala` | an interface between modules |
| `service` | `harness/services/gateway`, `ops/vigil` | something that runs |
| `domain` | `sacred/thealogy` | a body of knowledge / research programme |
| `agent` | `agent/steward` | a roster member |
| `ledger` | `business/thread-ledger` | a canonical ledger file |

**Id convention:** `<namespace>/<slug>`, lower-kebab — e.g. `harness/c-ir`,
`caw/workflow-paas`, `sacred/design-system`, `ops/vigil`, `business/P0001`,
`bos/desk`. Stable; never reused after retirement.

**Manifest** — `bos/module.yaml` in the repo (or `bos/modules.yaml` for many):
see `MODULE-CONTRACT.md` for the schema and a template. The registry reads it;
a module with no manifest is absent from the BOS (not invented).

### What exists today (snapshot, 2026-12-25)

| namespace | repo | what is there | first modules |
|---|---|---|---|
| `corpus` | liber-cognitecti-corpus | 10 loci (C01–C10), 15,672 nodes, 114 edges, 26 projects (LCC-001…LCC-029), 26 ledger books, 22 ledger entries | `corpus/<slug>` for each LCC project; `corpus/spandala` |
| `harness` | liber-cognitecti-harness | topology.v1: 224 entries (152 crates, 1 app, 10 services, 3 roots); coordination/ (thread lane, workrooms, experiments, slices); 239 files under docs/design; 98 receipts | `harness/c-ir`, `harness/sigil`, `harness/defform`, `harness/gateway`, `harness/spandala`, `harness/services/<name>`, `harness/kernel` |
| `caw` | cognitecti-agentic-workflows | 9 loci CAW01–09, 1 project, paas/ (effects + engines), packs/caw, web/, corpus.yaml | `caw/workflow-paas`, `caw/effect-seam`, `caw/cir-backend` |
| `sacred` | hearthandcode-science-of-the-sacred | the apex app; packages/corpus (goddess-core 46, canon 34, blog 28, goddessology, hymns, epistemic-grammar); Ember Circuit II; site-spandala | `sacred/apex`, `sacred/corpus`, `sacred/design-system`, `sacred/projection`, `sacred/thealogy` |
| `ops` | hearthandcode-cloud-ops | Hetzner/k3s/Argo CD, apps/, infrastructure/, opentofu, SOPS | `ops/vigil`, `ops/gateway`, `ops/document-engine` |
| `business` | hearth-and-code-business | 10 projects (P0001–P0010), 10 threads, 5 agents, 14 risks, the books, the ledger | `business/P0001…P0010`; `bos/desk` |

More repos register the same way (`palimpsest`, `pi-ember-exocore`,
`hearthandcode-workshop`, `hcc-vscode`, …).

### Adding a module

1. write `bos/module.yaml` in its repo (or append to `bos/modules.yaml`);
2. `python3 tools/bos_sync.py` — the row appears in `bos.modules`;
3. optionally name `depends_on`, `provides`, `docs`, `threads`;
4. no code changes — a collector is needed only when a module brings a **new
   source type**.

That is the "add modules easily" property: **a module is data; the registry is
generic.**

## 4 · The object model

| object | canonical home | postgres table | note |
|---|---|---|---|
| module | `<repo>/bos/module.yaml` | `bos.modules` | the atom |
| module edge | same | `bos.module_edges` | depends_on · provides · implements · … |
| thread | `threads/THREADS.yaml` (business) | `bos.threads` | the continuity unit |
| thread log | same | `bos.thread_log` | append-only |
| work item | optional under a thread | `bos.work_items` | a step, not a new thread |
| proposal | `agents/PROPOSALS.yaml` | `bos.proposals` | agent-drafted, owner-decided |
| run | `agents/RUNS.yaml` | `bos.runs` | model, prompt digest, duration |
| risk | `security/RISK-REGISTER.yaml` | `bos.risks` | severity, owner, review date |
| decision | business ledger `decisions` | `bos.decisions` | date, rationale, authority |
| ledger entry | corpus ledger books / harness / caw | `bos.ledger_entries` | imported, read-only |
| artifact | a repo file or corpus node + sha256 | `bos.artifacts` | index only — content stays in the repo |
| metric | `books/HOURS.jsonl`, `TRANSACTIONS.jsonl` | `bos.metrics` | hours, money, counts |
| agent | `agents/ROSTER.yaml` | `bos.agents` | the roster |
| event | the API's event log | `bos.events` | append-only, every write |

## 5 · Threads — the resume contract

A thread is one line of work that outlives a session. Its fields are the resume
contract:

- `goal` — what done looks like;
- `state` — one paragraph: where it stands **now**;
- `next_action` — the single next concrete move;
- `resume` — how a cold session opens it (a file, a command, a node);
- `blockers`, `refs`, `log`, dates.

Discipline: open a thread when work starts that outlives the session; update it
**before you stop** (a stale `next_action` is a trap for the next session); close
with the outcome, never delete.

Scope: `threads/THREADS.yaml` is canonical for **BOS-level threads**. Each
repo's own ledgers (corpus ledger books, harness thread lane, CAW logs) are
imported read-only as `ledger_entry` records; a repo that wants its threads in
the BOS links them (`refs`) or migrates them.

## 6 · The Postgres CMS

Server `127.0.0.1:55432`, database `exocore_rag` (already home to `document_engine`
and the `spandala_*` projections) — new schema **`bos`** beside them.

- **Projection, not canon.** Everything in `bos` is rebuildable by `bos_sync.py`
  (idempotent upsert + `bos.projection_state`), except `bos.events`, which is an
  append-only audit log written by the API.
- **The stale check exists**: today `spandala_liber_cognitecti_corpus` in
  Postgres holds 15,672 nodes / 114 edges / **23 projects / 0 ledger entries**,
  while the repo has **26 projects / 22 ledger entries**. The sync reports
  freshness (`projection_state.as_of`, source digest) and the desk shows it.
- **No secrets, no personal data** in `bos` — only references and digests.
- Cross-schema joins by text id only (no FK across `bos` → `spandala_*` /
  `document_engine`), so the schemas stay independent.

Schema sketch, tables, views and the migration path: `POSTGRES-CMS.md`.

## 7 · The agent API

`http://127.0.0.1:5292/api/v1` — JSON in, JSON out; the current desk API is the
v0 of the same surface.

- **Actor header**: `X-BOS-Actor: agent:<id>` or `owner`. Every write lands in
  `bos.events`.
- **Capability split**: agents read everything, open and update threads, log,
  and submit **proposals**; accepting a proposal or changing a decision is
  **owner-only** — the server refuses an agent at `/proposals/<id>/decision`.
- **Idempotency**: `Idempotency-Key` on creating POSTs (a repeat returns the
  existing object); long runs return a `run` to poll.
- **MCP wrapper** (`tools/bos_mcp.py`): the same calls as agent tools
  (`bos_state`, `bos_modules`, `bos_thread_update`, `bos_submit_proposal`).

Route table and the agent loop: `AGENT-API.md`.

## 8 · The design system — BOS-DS

The desk's visual language formalised as **BOS-DS v0.1**: the working sibling
of Ember Circuit II (same void/gold family; Inter instead of Cormorant; dense
tables instead of liturgy). Tokens, primitives, components, patterns:
`DESIGN-SYSTEM.md`. The goal is that every module page is composed from the
same parts — no page-level styling.

## 9 · Computational thealogy and the scholarly work

`sacred/thealogy` — a `domain` module for the Divine Feminine and Goddess
traditions: sources, claims (the 8-class epistemic label), works, a reading
list — linked to the existing corpus (goddess-core, goddessology, canon, hymns,
epistemic-grammar) and the document engine (701 `spirituality/theology` docs,
668 `spirituality/tantra` docs). Detail: `THEALOGY-MODULE.md`.

## 10 · Phases

| phase | what | where |
|---|---|---|
| **P0 — design** | these documents; thread TH-011 — landed 2026-12-25 (PR #5) | business repo `design/` |
| **P1 — registry** | `bos/migrations/0001-bos.sql`, `tools/bos_sync.py`, `bos/sources.yaml`, `bos/modules.yaml`, first rows (82 modules), freshness — landed 2026-12-26 (PR #6) | business repo `bos/` + `tools/` |
| **P2 — CMS API** | `/api/v1` read over Postgres; `bos.events`; Modules tab + module page in the desk; tokens split out of `styles.css` — landed 2026-12-27 (PR #7) | business repo |
| **P3 — agent API** | actor header, capability split, idempotency; MCP wrapper; the agents converge on the API | business repo |
| **P4 — thealogy** | register `sacred/thealogy`; `bos.claims` / `bos.sources`; the reading list; link the theology docs | business repo + sacred |
| **P5 — health** | freshness, open high risks, overdue reviews, stale projections — as signals in the desk; `bos doctor` | business repo |

Each phase is one or two PRs. Nothing in P1–P5 needs a change to an existing
validator: the canon stays where it is.

## 11 · Risks and non-claims

- **Two sources of truth** — the main failure mode. Mitigation: canon in repos;
  Postgres is a rebuildable projection; one writer per object; a digest and a
  freshness line on every row.
- **Coupling** — additive schema only; text-id joins; no FK across schemas.
- **Scope creep** — a module exists only when it has a consumer; the BOS does
  not become a second project tracker for its own sake.
- **Security** — loopback only; `X-BOS-Actor` is a convention, not
  authentication; the host boundary is the security boundary; no secrets in
  the bos tables.
- **Not implemented yet** — this is a design. Nothing above is claimed to run
  until its phase lands and its receipt is recorded.
