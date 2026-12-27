# Open-source boundary

This repository is the **public distribution** of Hearth & Code — Business OS.
It is an export from the author's private living instance; the private instance
is never published, and its history is never imported — this repository starts
at its first commit.

## What is here

The kernel (schema `bos`, the registry sync, the `/api/v1` read API, the
LanceDB docs index), the desk (`surface/`), the design notes (`design/`), the
feature ledger and the implementation plan ledger (`bos/`), and `LINEAGE.md`.

## What never leaves the private instance

- the author's personal and business records — the ledger, the project registry,
  the books, the threads, the security register, the vault;
- private paths, host names, credentials and the private source map
  (`bos/config.yaml` stays private; `bos/config.example.yaml` is the template);
- the private git history (never imported).

## How the export works

`tools/public_sync.py` reads a manifest (the export set, a rename map, scrub
rules and a forbidden-word scan), applies the scrub to every text file, **aborts
if any forbidden word survives**, mirrors the export set into the public repo,
and regenerates `LINEAGE.md` + `LINEAGE.sha256`. `--check` exits 1 when the
public repo differs from the export.

The scrub is a guard, not the only gate: nothing is exported until the author
has read it.
