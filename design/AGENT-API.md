# The agent API — `http://127.0.0.1:5292/api/v1` (design)

One HTTP JSON API for the owner's desk and for every agent in the roster. The
current desk API (v0) is the first slice of it; v1 names the contract.

**Status 2026-12-27 (P2, landed):** the read side is live — `GET /api/v1/health`,
`/state`, `/modules`, `/modules/<id>`, `/threads`, `/threads/<id>`, `/risks`,
`/decisions`, `/ledger`, `/events`, `/search`, `/freshness` (`tools/bos_api.py`,
served by `tools/biz_surface.py`). Every desk write (the v0 POST routes) appends
a row to `bos.events` with the `X-BOS-Actor` header (default `owner`), and
`bos_sync.py` appends `sync.<source>`. The actor/capability split, idempotency,
the v1 write routes, run polling and the MCP wrapper are P3.

## Conventions

- JSON in, JSON out. Errors: `{"ok": false, "error": "…", "code": "validation|not_found|forbidden"}`.
- **Actor**: header `X-BOS-Actor: owner` or `X-BOS-Actor: agent:<id>`. The
  server records the actor on every write in `bos.events`; an unknown actor is
  `403`.
- **Capability split** (enforced server-side):
  - *agent* — read everything; open and update **threads**; append log lines;
    submit **proposals**; start runs. Agents may not accept a proposal, change
    a decision, change a risk status, touch canon, or spend.
  - *owner* — everything, including `POST /proposals/<id>/decision`.
- **Idempotency**: `Idempotency-Key` on creating POSTs; a repeat returns the
  existing object with `"deduplicated": true`.
- **Long runs**: `POST /api/v1/agents/run` returns a run object immediately
  (`status: "running"`); poll `GET /api/v1/runs/<id>`. The v0 API blocks until
  the model answers (seconds to ~3 min) — v1 moves to the poll.
- Loopback only, no TLS, no auth header: the host boundary is the security
  boundary (as for the daemon socket).

## Routes

| method | path | actor | returns |
|---|---|---|---|
| GET | `/api/v1/health` | any | service, root, schema version |
| GET | `/api/v1/state?month=YYYY-MM` | any | the overview (same shape as v0 `/api/state`) |
| GET | `/api/v1/modules?kind=&status=&q=` | any | `[{id, kind, title, status, open_threads, open_high_risks, updated}]` |
| GET | `/api/v1/modules/{id}` | any | module + edges + threads + risks + docs + artifacts |
| GET | `/api/v1/threads?module=&status=` | any | thread list |
| GET | `/api/v1/threads/{id}` | any | one thread with its log |
| POST | `/api/v1/threads` | agent, owner | create a thread |
| POST | `/api/v1/threads/{id}/update` | agent, owner | update status / state / next_action / resume |
| POST | `/api/v1/threads/{id}/log` | agent, owner | append a log line |
| POST | `/api/v1/threads/{id}/close` | agent, owner | close with an outcome |
| GET | `/api/v1/proposals?status=` | any | proposal list |
| POST | `/api/v1/proposals` | agent, owner | submit a proposal (pending) |
| POST | `/api/v1/proposals/{id}/decision` | **owner only** | accept / reject; accepted applies through `store` |
| POST | `/api/v1/agents/run` | agent, owner | start a run `{agent, model?}` |
| GET | `/api/v1/runs/{id}` | any | run status + its proposals |
| GET | `/api/v1/risks?status=` | any | risk register |
| GET | `/api/v1/events?since=&kind=` | any | the append-only event log |
| GET | `/api/v1/search?q=` | any | full-text over modules, threads, ledger entries, artifacts |

`POST` bodies are JSON objects; every accepted write returns
`{"ok": true, "object": {…}, "event": <event id>}`.

## What an agent sends

```http
GET /api/v1/modules?status=active HTTP/1.1
Host: 127.0.0.1:5292
X-BOS-Actor: agent:steward
```

```http
POST /api/v1/proposals HTTP/1.1
Host: 127.0.0.1:5292
X-BOS-Actor: agent:steward
Content-Type: application/json
Idempotency-Key: run-0002-0

{"kind": "project_next_action", "project": "P0001",
 "text": "…", "rationale": "…"}
```

The owner accepts in the desk (or `tools/agents.py decide PROP-0001 accepted`).

## The agent loop (the BOS as the convergence point)

```text
1  GET  /api/v1/state                      read the state
2  GET  /api/v1/modules?status=active      what exists, per module
3  GET  /api/v1/threads?status=open        the resume queue; pick a thread
4  POST /api/v1/threads/<id>/log           a line of progress
5  POST /api/v1/proposals                  a drafted next action or log line
6  owner: POST /api/v1/proposals/<id>/decision   accept → applied → event
7  GET  /api/v1/events?since=…             what changed
```

Every agent converges on the same four objects: **module · thread · proposal ·
event**. No agent writes canon directly; the accepted proposal is applied by
the API through the same validators as the CLI.

## MCP wrapper (`tools/bos_mcp.py`, planned)

The same calls exposed as agent tools: `bos_state`, `bos_modules`,
`bos_module`, `bos_threads`, `bos_thread_update`, `bos_thread_log`,
`bos_submit_proposal`, `bos_proposals`, `bos_agents_run`. Tool names mirror the
routes one-to-one; the actor header becomes a fixed `agent:<roster id>`.

## v0 → v1 delta

- v0 (now): `/api/state`, `/api/threads`, `/api/proposals`, `/api/runs`,
  `/api/agents`, `/api/signals`, `/api/tx`, `/api/hours`, `/api/projects/*`,
  `/api/threads/*`, `/api/agents/run`, `/api/proposals/<id>/decision`.
- v1 adds: `/api/v1` prefix, modules (from Postgres), search, events, actor +
  capability check, idempotency, run polling.
- The v0 routes stay while the desk is on them; they are aliases of v1.

## Boundaries

- No secret ever crosses the API. The model key is read by the server from its
  file at call time (never in a body, never in a log).
- An agent cannot widen its own capability by naming itself `owner`: the owner
  channel is the desk in the owner's browser session (`X-BOS-Actor: owner` is
  accepted only from the loopback owner origin — a convention, not a crypto
  proof; the real boundary is the single-user host).
- Every write is an event; events are never edited or deleted.
