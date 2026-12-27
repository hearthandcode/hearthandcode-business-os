# design — the Business Operating System (BOS)

Design documents for the BOS: the control plane over every Hearth & Code
workstream. Draft v0.1, 2026-12-25 — **design only, not yet implemented**.

| file | what it is |
|---|---|
| `BOS-v1.md` | the master design: the four planes, the module model, the object model, threads, phases, risks |
| `MODULE-CONTRACT.md` | `bos/module.yaml` — the schema, the template, the relation vocabulary, how to add a module |
| `POSTGRES-CMS.md` | schema `bos` in `exocore_rag`: the tables, views, sync sources, freshness |
| `AGENT-API.md` | `/api/v1` — routes, actor + capability split, idempotency, the agent loop, MCP wrapper |
| `DESIGN-SYSTEM.md` | **BOS-DS v0.1** — tokens, primitives, components, patterns |
| `THEALOGY-MODULE.md` | `sacred/thealogy` — the Divine Feminine / Goddess traditions domain module |
| `FEATURE-LEDGER.md` | the feature ledger (`bos/FEATURES.yaml`) and the implementation plan ledger (`bos/IMPLEMENTATION-PLAN.yaml`) |
| `DOCS-EMBEDDING.md` | the documentation surface and the LanceDB embedding sidecar for project-management docs |
| `RESEARCH-STUDIO-OS.md` | the BOS as a miniature operating system — apps, the service runtime API, the research-studio CMS, standards, real-time delegation |
| `OPEN-SOURCE.md` | the open-source boundary — what leaves, what never does, how the export is scrubbed |
| `OS-SHELL.md` | the OS shell — apps and modules as icons, windows docked to anchor zones |
| `APPS-AND-INTEGRATIONS.md` | apps, the API adapter layer, the key + OAuth services, and the in-app assistant |
| `APP-SUITE.md` | the Business Management Suite — the 16 apps a solo founder on agentic AI needs, their canonical sources, and first verbs |

**Status:** proposal. Read order: `BOS-v1.md` → the two contracts it points at →
this file's siblings. Owner review is the next act; nothing here runs until
its phase lands with a receipt.
