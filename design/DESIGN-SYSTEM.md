# BOS-DS v0.1 — the Business Operating System design system

The working surface's design language, formalised. The sibling of **Ember
Circuit II** (the public house system: cosmic void, Cormorant, gold/ember,
sacred geometry). BOS-DS is the *working* register: same void/gold family, a
system sans, dense tables, no decoration without signal.

## Principles

1. **Signal over decoration.** Every border, colour and glyph means something.
2. **Data first.** A table beats a card; a card beats a paragraph.
3. **One accent.** Gold marks a heading, a focus, an active tab — nothing else.
4. **State has four colours** — ok (green), warn (amber), alert (red), link (blue).
5. **Dark by default, offline by default** — no external fonts or images.
6. **One composition grammar** — every page is made of the same parts.

## Tokens (`surface/src/tokens.css` — to extract from `styles.css`)

```css
:root {
  --bg: #111318; --panel: #191d25; --panel2: #202631; --line: #303847;
  --ink: #eef1f5; --muted: #a8b2c1;
  --gold: #f0c674; --green: #91d4b4; --red: #efaa9d; --blue: #a9caff; --amber: #f5c98a;
  --r-sm: 6px; --r-md: 8px; --r-lg: 10px; --r-xl: 12px; --r-pill: 999px;
  --sp-1: 4px; --sp-2: 8px; --sp-3: 12px; --sp-4: 16px; --sp-5: 24px;
  --font: Inter, ui-sans-serif, system-ui, -apple-system, "Segoe UI", sans-serif;
  --mono: ui-monospace, SFMono-Regular, Consolas, monospace;
  --fs-xs:.78rem; --fs-sm:.86rem; --fs-md:1rem; --fs-lg:1.15rem; --fs-xl:1.8rem;
}
```

Rules: type scale 5 sizes; spacing on a 4-px grid; radii 6/8/10/12/pill;
borders `1px solid var(--line)`; no drop shadows; no gradients except the page
backdrop.

## Primitives (`surface/src/ui/`)

| primitive | props | used for |
|---|---|---|
| `Card` | `title?`, `wide?` | the one container |
| `Stack` / `Row` | gap 1–5 | layout |
| `Kpi` | number, label | the big number |
| `Bar` | pct, over? | hours vs guard |
| `Pill` | tone ok/alert | a state |
| `Sev` | severity | risk and signal severity |
| `Banner` | tone ok/err/note | page-level messages |
| `Table` | columns, rows | any data |
| `Field` | label, children | a form control |
| `Button` | tone primary/warn, size sm, disabled | every action |
| `Tabs` | items, active | section navigation |
| `Details` | summary | fold-out logs |

## Components (`surface/src/components/`, planned)

- **`ModuleHeader`** — id, kind pill, status, summary, canonical ref, KPIs (open threads, risks), actions
- **`SignalList`** — the signal objects from `agents.py signals`
- **`ThreadCard`** — title, project, state, next_action, status select, log, close
- **`ProposalCard`** — agent, kind, text, rationale, Accept / Reject
- **`RiskRow` / `RiskTable`** — id, severity, status, title, mitigation, review
- **`KpiGrid`** — four KPIs this month
- **`DataTable`** — table with column definitions
- **`JsonBlock`** — collapsible JSON (a payload, an evidence view)
- **`EmptyState`** — the honest state ("no transactions recorded yet")

## Patterns

1. **State → signal → action.** A page starts with numbers, then the signals
   list, then the actions.
2. **Propose → decide → event.** An agent's card carries Accept / Reject and a
   note; a decision becomes an event.
3. **Module page carries the same six sections**: header · KPIs · threads ·
   risks · docs · events — the "module frame" every module page inherits.
4. **The page IS the disposition.** No ceremonial wrapper; the first thing on
   the screen is the result.

## Accessibility and build

- Contrast: ink on bg ≥ 12:1; muted ≥ 4.5:1; gold accents are never the only
  carrier of meaning (always with a word).
- Keyboard: real buttons, focus-visible ring `2px solid var(--gold)`.
- No network: fonts are system; charts are CSS bars; icons are text or inline
  SVG from `data:`.
- Built by `bun build` into `surface/dist/{main.js,main.css}`; served from
  `~/.cache/hearthandcode/projections/business/` at `/business/`.

## Open question

Whether BOS-DS and EC-II share a token file (the palette already matches) or
stay two documents with one palette — decided when the first shared component
exists.
