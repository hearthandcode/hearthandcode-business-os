# The business desk — the React surface over the business state

Two pieces, both loopback:

| piece | where | what |
|---|---|---|
| **static app** | `http://127.0.0.1:5290/business/` (the projections server serves `~/.cache/hearthandcode/projections/business/`) | React 19 + bun build; reads the API |
| **API + agent runner** | `python3 tools/biz_surface.py` → `http://127.0.0.1:5292` | `GET /api/state`, `POST /api/tx`, `/api/hours`, `/api/projects/...`, `/api/threads...`, `/api/agents/run`, `/api/proposals/<id>/decision` |

The page on 5290 talks to 5292 (CORS allowed for `http://127.0.0.1:5290`); the
same app is also served at `http://127.0.0.1:5292/`.

## Build and install

```bash
bash surface/build.sh          # bun install + bun build + copy to the projections root
python3 tools/biz_surface.py  # the API (default 127.0.0.1:5292)
```

## Tabs

- **Overview** — month KPIs, signals, next actions, active threads, spandala counts
- **Money** — transactions (add + list), categories from `books/BUDGET.yaml`
- **Projects** — the registry; edit next action / status; append a log line
- **Workload** — hours against the 80 h/month guard; add entries
- **Threads** — `threads/THREADS.yaml`: status, next action, state, log, close, open
- **Agents** — the roster; run an agent; accept/reject proposals; runs
- **Security** — `security/RISK-REGISTER.yaml` and the policy status
- **Ledger** — offers, funding routes, open questions, decisions (read-only)

## Boundaries

- Every write goes through `tools/store.py` (same validation as the CLI).
- An agent **proposes**; it never writes state. Acceptance is the owner's act.
- Loopback only, no auth: the host boundary is the security boundary.
- `surface/dist/` is derived — rebuild, never hand-edit.
