# Hello — the starter project

This document is indexed by `tools/docs_index.py` and found by `/api/v1/docs/search`.

## What this demonstrates

- a markdown heading section becomes one chunk;
- a fenced mermaid block becomes a `diagram` chunk;
- the YAML ledgers become record chunks.

```mermaid
flowchart LR
  A[source repo] --> B[bos_sync.py] --> C[(schema bos)] --> D[/api/v1]
```
