# Apps, integrations, credentials, and the in-app assistant

*Design note, 2026-12-27. First slice built: `bos/apps.yaml` + `/api/v1/apps` +
the OS shell reading the registry.*

## 1 · The app model

An **app** is a manifest in `bos/apps.yaml`:

| field | meaning |
|---|---|
| `id` · `title` · `icon` | identity and the glyph the shell shows |
| `kind` | `builtin` (Modules, Docs, Embeddings) · `app` (Money, Projects, Kanban, Contacts) · `integration` (Gmail, Notion) |
| `status` | `active` · `planned` · `proposed` · `paused` |
| `summary` | one plain sentence |
| `route` | its API base under `/api/v1` |
| `tools` | the verbs its API exposes (the tool schema for the assistant) |
| `context` | the system-context block its assistant receives |
| `auth` · `scopes` | for integrations: `oauth2` / `api_key` and the scopes requested |

The shell gets the list from `GET /api/v1/apps`; `GET /api/v1/apps/<id>` returns
the manifest; `GET /api/v1/apps/<id>/context` returns the context block + tools.

The suite of 16 `kind: app` entries — the business management apps — is
planned in `design/APP-SUITE.md` (FEAT-019). The first one built is **Money**
(A2): `tools/money_api.py` serves `GET/POST /api/v1/money/transactions` over
`books/TRANSACTIONS.jsonl` and `surface/src/MoneyApp.jsx` renders its window.

## 2 · The API adapter layer — external services as apps

One **adapter** per provider, a data file + a thin Python module:

- provider: `id`, `title`, base URL, auth (`oauth2` or `api_key`), `scopes`;
- actions: `name → {params json-schema, http method+path, map}` — the verbs the
  assistant may call (e.g. `gmail_search`, `gmail_get`, `gmail_draft`);
- a connection: `{provider, account_label, scopes, status, credential_ref}` —
  never the secret itself, only a reference into the key vault;
- every call is recorded: `bos.events` kind `integration.<provider>.<action>`,
  payload = inputs hash + status + summary (never tokens or message bodies).

## 3 · The key service and the OAuth service

**Key vault** (`bos.credentials`): `name` (e.g. `gmail.default`), `provider`,
`kind` (`api_key` | `oauth2`), `ciphertext`, `nonce`, `meta` (jsonb: label, scopes,
expiry), `created`, `updated`, `last_used`. Encrypted at rest with a local master
key (`~/.config/bos/master.key`, mode 0600) — AEAD; the plaintext exists only in
memory during a call. CLI: `bos keys set <name>`, `bos keys list`, `bos keys rm`.
Never printed, never logged, never in a shell argument.

**OAuth** (authorization code + PKCE, loopback redirect):
`GET /api/v1/oauth/<provider>/start` → consent URL → the provider redirects to
`http://127.0.0.1:5292/oauth/callback` → code exchanged → tokens into the vault
(`oauth2` kind: access + refresh + expiry) → refresh on use → revoke on remove.
Scopes echoed in the connect screen; a status route lists connections.

## 4 · The agent provider and the in-app assistant

**Agent provider**: one runtime call to an OpenAI-compatible chat endpoint
(the loopback gateway `POST /v1/chat/completions`; or any provider with the same
shape), given messages + a `tools` array. Provider-neutral — swap the base URL
and model in config.

**The app assistant** — the app's API boundary is its context:

```
system = app.context
       + "tools: <name, description, JSON-schema params>"  (from the manifest)
       + a small state summary of the app (counts, recent)
user   = the owner's message
→ the model answers with tool calls → the server calls the app's /api/v1 route
   → result appended → loop → a final sentence
```

Every tool call is an `event`; reads run freely; state changes and external
effects become a proposal / need the owner's explicit acceptance (the
capability split of `design/AGENT-API.md`).

Worked example — the Money app:

> "I subscribed to a month of Minimax at $200 for my agentic workflows"

→ `tx_add({direction: "expense", amount: 200, category: "subscriptions",
note: "Minimax — one month (agentic workflows)"})`
→ the money API validates (amount > 0, category exists) and appends the
transaction → the assistant answers with the new transaction id.

## 5 · The app catalogue (target)

| app | kind | tools | status |
|---|---|---|---|
| Money & Expense Tracker | app | `tx_list`, `tx_add` | planned |
| Project Manager | app | `projects_list`, `project_get`, `project_update`, `project_log` | planned |
| Kanban Board | app | `board_list`, `card_add`, `card_move` | planned |
| Contact Ledger | app | `contact_list`, `contact_add`, `contact_update` | planned |
| Gmail | integration | `gmail_search`, `gmail_get`, `gmail_draft` | planned |
| Notion | integration | `notion_search`, `notion_get`, `notion_create`, `notion_update` | planned |

## 6 · Phases

- **A1** (this slice) — `bos/apps.yaml`, `/api/v1/apps` (+ `/context`), the OS
  shell reads the registry (icons from data).
- **A2** — the **Money** app: `/api/v1/money/transactions` (read
  `books/TRANSACTIONS.jsonl`, write validated through the store) + its window UI.
- **A3** — the app assistant: `POST /api/v1/apps/<id>/assistant` (context +
  tools → model → tool call → app API → event).
- **A4** — the key vault (`bos.credentials` + `bos keys`) + the adapter runtime +
  one integration (Notion first — a plain token is simpler than OAuth).
- **A5** — the OAuth service (PKCE, loopback callback) + Gmail.
- **A6** — Kanban, Contacts, Project Manager apps.
- **A7** — the agent management surface (roster, runs, proposals in the OS).

## 7 · Boundaries and safety

- secrets never printed or logged; the vault is local and encrypted; loopback only.
- external effects need the owner's acceptance; the agent proposes, the owner
  decides; everything lands in `bos.events`.
- the public distribution ships the registry and this design; the owner's
  credentials never leave the machine.
