# A bundle a stranger can run

The standing page admitted two gaps: our receipt recorded the machine but never **who** ran it, and verifying us required our package. This bundle closes both mechanically.

**17 files, 2 cases, zip sha256 `2ad3e4c3168bddb8`.** The checker imports nothing from this repository: it reimplements canonicalisation, sha256 and Ed25519 verification from the standard library plus one declared dependency.

| case | expected | our dry-run verdict | agrees |
|---|---|---|---|
| `01-allow` | valid | valid | True |
| `04-tampered` | invalid | invalid | True |

## The receipt now names its runner

Every run writes these fields, and an undeclared runner is recorded as `unidentified` rather than left blank: `name, org, machine, os, python, run_at_utc, attestation`.

A machine without `cryptography` gets `blocked_missing_dependency` and exit 3 - reports a missing dependency and exits 3 instead of calling the receipt invalid.

## The receipt also echoes a challenge

`CHALLENGE.json` ships beside the checker and is the same file the receiving slot reads (`sha256 791c4c636be15045`). The receipt echoes its digest and a nonce derived per case, so a receipt typed out of `TEMPLATE.json`, or made against an older bundle, has a value to put there that can be checked. The challenge is public: it narrows what a copy can look like, it does not prove execution

## What it does not check

The cases ship receipt, signing input, key and signature - not the request/response side files, so the receipt's own declared digests are not re-derived here. That is a stated boundary, not an accident: checking those needs the corpus, and the point of this bundle is to fit through a mail slot.

## The limit

Our own run is `same_operator_dry_run`. The bundle makes an independent run possible and receipted; it does not produce one, and `independent_runs` stays 0 until a stranger runs it and sends the receipt back.
