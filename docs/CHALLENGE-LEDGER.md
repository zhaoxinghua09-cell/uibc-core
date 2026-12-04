# Issued challenges, and which of them were spent

A receipt is counted only against a challenge that appears here. A value nobody issued is refused, and a challenge that already bought a counted run refuses a second one.

**2 issued.**

| id | file | issued | digest |
|---|---|---|---|
| `invite-1` | `CHALLENGE-invite-1.json` | 2026-12-03T00:00:00Z | `d64835cb56629985` |
| `bundle` | `CHALLENGE.json` | 2026-12-03T00:00:00Z | `791c4c636be15045` |

Per-case nonce: sha256(challenge bytes + '|' + case name), first 32 hex.

## What the ledger does not prove

a challenge is public: the ledger proves a value was issued before a run and that it was spent once, not that a command executed
