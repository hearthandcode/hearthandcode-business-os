# The feature ledger and the implementation plan ledger

Two ledgers for the BOS's own work — so the business operating system can say
what it is for and how each piece gets built.

| file | schema | what |
|---|---|---|
| `bos/FEATURES.yaml` | `hcc.bos.feature-ledger.v1` | the feature ledger — one entry per feature of the BOS |
| `bos/IMPLEMENTATION-PLAN.yaml` | `hcc.bos.implementation-plan.v1` | the implementation plan ledger — one plan per feature, step by step |

Canonical YAML (the Single Ground), maintained by `tools/features.py`; the
planned sync imports them into schema `bos` as `bos.features` / `bos.plans`
(migration 0002).

## The feature (`bos/FEATURES.yaml`)

| field | required | meaning |
|---|---|---|
| `id` | yes | `FEAT-###` (next = max + 1) |
| `title` | yes | one line |
| `status` | yes | `proposed` · `planned` · `in-progress` · `implemented` · `declined` |
| `phase` | yes | `P1` · `P2` · `P2.5` · `P3a` · `P3b` · `P4` · `P5` · `backlog` |
| `summary` | yes | 1–3 sentences: what it is and why |
| `done_when` | no | the acceptance predicate — what proves it done |
| `evidence` | no | the PR / path / receipt that closed it |
| `refs` | no | paths, docs, design files |
| `thread` | no | `TH-###` (the BOS thread is TH-011) |
| `created` / `updated` | yes | dates |

Lifecycle: `proposed → planned → in-progress → implemented`; `declined` stays as
history. An implemented feature stays in the ledger — it is the record.

## The plan (`bos/IMPLEMENTATION-PLAN.yaml`)

```yaml
plans:
  - id: PLAN-011            # PLAN-### — one per feature
    feature: FEAT-011       # must exist in bos/FEATURES.yaml
    status: planned         # planned · active · done · abandoned
    steps:
      - id: STEP-01         # STEP-NN, unique in the plan
        title: …
        status: todo        # todo · doing · done · blocked
        evidence: …         # what closed it
```

Rules (checked by `tools/features.py check`):

- a plan's `feature` exists in the feature ledger; ids are unique;
- every `planned` / `in-progress` feature has a plan (`unplanned` list reports gaps);
- a `done` step names its evidence in the step text/evidence field;
- a plan's `status` is `done` only when every step is `done`.

The plan is where "how we implement these features as we add to the list"
lives: adding a feature to `FEATURES.yaml` adds (or extends) its plan.

## Using it

```bash
python3 tools/features.py list [--status proposed] [--phase P4]
python3 tools/features.py show FEAT-011              # feature + its plan
python3 tools/features.py add --title "…" --summary "…" --phase P4
python3 tools/features.py set FEAT-011 status=in-progress
python3 tools/features.py step FEAT-011 STEP-01 status=done evidence="PR #10"
python3 tools/features.py check                      # {"ok": true, …}
```

## Where it goes next

- `bos_sync.py` → `bos.features` + `bos.plans` (migration 0002), `/api/v1/features`,
  and the desk's Features view.
- The general item model (P3b) has `feature` and `task` as item kinds — this
  ledger is its first real dataset.
- The Feature ledger is the BOS's own example of the corpus ledger vocabulary
  (`threads · ideas · notes · features · decisions · risks`).
