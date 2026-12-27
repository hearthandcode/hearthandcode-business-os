# The Business Management Suite — 16 apps

*Design note, 2026-12-27. Initial plan: the apps a solo founder running on
agentic AI actually needs, their canonical sources, and their first API verbs.
Recorded in the feature ledger as FEAT-019 / PLAN-019; registered as `planned`
in `bos/apps.yaml`.*

## 1 · The rule every app follows

An app is a **window over a canonical surface** plus the handful of **verbs**
that write it. Three rules, no exceptions:

1. **The canonical locator is named.** Each app's data already lives somewhere
   canonical — the repo's `books/` (JSONL + YAML), `projects/`, `threads/`,
   `agents/`, or the `bos.*` tables projected by `bos_sync.py`. The app reads
   that surface through a small API module (`/api/v1/<app>…`) — it is never a
   second ground.
2. **The API is the assistant's tool boundary.** The verbs in `tools:` are the
   same routes the in-app assistant may call. No hidden side doors.
3. **Every write is validated and recorded.** Writes go through the same
   validator as the CLI (`tools/store.py`) and emit a `bos.events` row.

Builtins (`launcher`, `modules`, `docs`, `embeddings`) and integrations
(`gmail`, `notion`) are outside the count of 16: the suite below is the
`kind: app` set.

## 2 · The sixteen

| # | id | app | icon | what it answers | canonical source | first verbs |
|---|---|---|---|---|---|---|
| 1 | `money` | Money & Expense Tracker | ¤ | what came in, what went out, against which ceiling | `books/TRANSACTIONS.jsonl`, `books/BUDGET.yaml` | `tx_list`, `tx_add` |
| 2 | `hours` | Time & Hours Tracker | ◷ | how many hours this month — against the 80h guard | `books/HOURS.jsonl`, `books/BUDGET.yaml` (hours_guard) | `hours_list`, `hours_add` |
| 3 | `projects` | Project Manager | ▣ | what each project is, its stage, its next action | `projects/REGISTRY.yaml` + `projects/P-…/LOG.md` | `projects_list`, `project_show`, `project_log` |
| 4 | `kanban` | Kanban Board | ▥ | the cards in motion, by status | `bos.work_items` (threads.yaml `next_actions` + `work_items`) | `items_list`, `item_move` |
| 5 | `contacts` | Contact Ledger | ◉ | who matters, the last touch, the next one | `vault/contacts/` (canonical contact ledger, to create) | `contact_list`, `contact_add`, `touch_add` |
| 6 | `pipeline` | Funding & Pipeline | ⇗ | the live routes: applications, deadlines, status | `vault/revenue/` (funding routes, applications) | `pipeline_list`, `application_add`, `application_set` |
| 7 | `inbox` | Inbox & Triage | ⌂ | what needs a decision now — proposals, requests, nudges | `bos.proposals`, `bos.work_items`, `bos.threads` (stale) | `inbox_list`, `triage_accept`, `triage_decline` |
| 8 | `calendar` | Calendar & Cadence | ◫ | what is due, what is overdue, the rhythm | `bos.threads.next_action_due`, `bos.threads.review_on`, `bos.risks` | `agenda`, `due_soon` |
| 9 | `notes` | Notes & Knowledge | ✎ | dated working notes and what they say | `bos.ledger` (kind `notes`), `vault/C06` decisions | `notes_list`, `note_add`, `note_search` |
| 10 | `research` | Research Desk | ⌕ | the open questions, the sources, what is still unread | `vault/open-questions` + `bos.risks` (kind `question`) + doc index | `question_list`, `source_add` |
| 11 | `experiments` | Experiments & Evidence | ⚗ | preregistered tests, their verdicts, what closed | experiment ledger (preregistration → verdict, `design/RESEARCH-STUDIO-OS.md`) | `experiment_list`, `experiment_preregister`, `experiment_verdict` |
| 12 | `legal` | Legal & Compliance | § | risks, filings, policies, what is due | `security/RISK-REGISTER.yaml`, `vault/legal/` (filings) | `risk_list`, `filing_list` |
| 13 | `content` | Content & Publishing | ✍ | drafts, posts, what publishes when | `vault/content/` (drafts, publishing queue) | `draft_list`, `draft_add`, `publish_queue` |
| 14 | `vendors` | Vendors & Subscriptions | ⛁ | what is paid, to whom, when it renews | `vault/vendors/` (services, renewals) + `books/` category spend | `vendor_list`, `renewal_due` |
| 15 | `agents` | Agents & Fleet | ✧ | the roster, what ran, what was proposed | `agents/ROSTER.yaml`, `PROPOSALS.yaml`, `RUNS.yaml`, `bos.proposals` | `agents_list`, `runs_list`, `proposal_accept` |
| 16 | `goals` | Goals & Roadmap | ◈ | the goals, the milestones, the quarter's shape | `vault/goals/` (goals, milestones) + `projects/REGISTRY.yaml` | `goals_list`, `milestone_set` |

## 3 · Why these sixteen (and not others)

They are the **loops a solo founder actually runs**: money in/out (`money`,
`hours`, `vendors`), what is being built and by whom (`projects`, `kanban`,
`agents`, `goals`), who it is for and how it gets funded (`contacts`,
`pipeline`, `legal`), what is known (`notes`, `research`, `experiments`,
`docs`), and what is in the way today (`inbox`, `calendar`, `content`).

Deliberately left out, because they are **surfaces of the same data** rather
than separate apps: a dashboard (the Overview tab), a search box (Docs), a
settings page (the shell), a CRM timeline (Contacts + notes).

## 4 · Order of build

| slice | apps | why first |
|---|---|---|
| **A2** | `money` | **built this slice** — the recipe: read JSONL, validate, write, window |
| **A2b** | `hours` | same shape as money; the hours guard is a real ceiling |
| **A3** | (assistant endpoint) | `POST /api/v1/apps/<id>/assistant` — context + tools → model → tool call → API → event |
| **A4** | key vault + `notion` adapter | opens the integrations |
| **A5** | OAuth + `gmail` | the inbox from the founder's mail |
| **A6** | `projects`, `kanban`, `contacts`, `inbox`, `agents` | the work surfaces — every one already has its rows in `bos.*` |
| **A7** | `calendar`, `notes`, `research`, `experiments` | the knowledge surfaces |
| **A8** | `legal`, `content`, `vendors`, `pipeline`, `goals` | the rest once their canonical sources exist |

## 5 · What counts as done

For any app: its row in `bos/apps.yaml` reads `status: active`; its API module
answers the verbs in `tools:`; its window renders in the OS shell with an empty
state that is *honest* (no invented numbers); a write from the window lands in
the canonical file/table and in `bos.events`; and its row here has evidence.
