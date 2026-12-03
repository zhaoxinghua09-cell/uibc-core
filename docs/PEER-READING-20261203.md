# The peer, read from its own bytes

Snapshot `docs/peer-snapshots/aac-20261203`, kept in the repository so this read can be repeated offline.

| what | value |
|---|---|
| PyPI version | `0.19.0` (25 releases, newest 2026-11-22T03:43:32.326469Z) |
| draft it answers to, in its metadata | `draft-mih-scitt-agent-action-capsule` |
| interop rows with a public record | 8 of 9 rows |
| its own released languages | Go (released, Go module v0.26.0), Python (released, PyPI 0.19.0), Rust (released, crates.io 0.15.0), TypeScript (released, npm 0.17.1) |
| third-party implementations listed | 12, of which 4 ship their own vectors |

## Corrections to our own earlier reading

- `interop_registry.rows_with_public_record`: we said 9, the table says 8 - the legend row '| `ran & verified` | result is on the public record…' was counted as an entry; recounting the table gives 8.

## Where we stand against it

- independent third-party runs: **0** for us, **8** for it.
- verifier languages: **3** for us (python, javascript, go), **4** released by it.

## What this does not read

- their vectors/ directory (GitHub API answered 403 from this host)
- their test counts and nesting ceilings, as measured on 2026-11-18 and not re-probed

Counts come from two markdown tables and one metadata document. A row saying 'ran & verified' is their statement about their own counterparty; we record it as a statement, not as a fact we verified.
