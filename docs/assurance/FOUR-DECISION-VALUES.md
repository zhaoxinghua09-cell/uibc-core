# The four values the gate returns

This page exists because the assurance documentation described two decision values and the gate
returns four. Everything here is stated against `uibc_core/gate.py`; the command below is copied
from `uibc_core.cli gate --help`.

## The values

| decision | process exit | returned when |
|---|---|---|
| `ALLOW` | 0 | the package verifies, no revocation covers it, no dispute is open |
| `ALLOW_DISPUTED` | 0 | the package verifies and a dispute overlay is open; the receipt carries the flag |
| `DENY` | 2 | a valid owner revocation covers this package |
| `HOLD` | 3 | the evidence needed to decide is absent |

`HOLD` is neither a soft pass nor a finding against the subject. It is returned when no
revocation coverage was supplied, when the coverage statement is older than the configured age,
when the revocation overlay is malformed, when the revocation signature is not valid for the key
in use, or when the coverage channel cannot be reached. A report that reads `HOLD` as "the
subject failed", or as "clean", is wrong in both directions.

    python -m uibc_core.cli gate <package> --require-revocation-coverage --coverage-max-age 86400

`--coverage-max-age` takes **seconds**. Exit 0 for `ALLOW` and `ALLOW_DISPUTED` — told apart by
the `decision` field in the receipt, not by the shell status — 2 for `DENY`, 3 for `HOLD`.

## Key rotation

The gate takes one owner key. It has no key set and no key epoch, so a revocation signed by a key
other than the one in use is `HOLD` with overlay status `UNVERIFIABLE`: never `DENY`, never
`ALLOW`. Rotating a key therefore blocks revocations that cross the epoch boundary until the
verifier is reconfigured. Recorded here as a known limitation rather than discovered in an audit.

Measured with two keys and one package:

| scenario | decision | exit | overlay status |
|---|---|---|---|
| package by key A, no overlay | ALLOW | 0 | NONE |
| package by A, revocation by B (after rotation) | HOLD | 3 | UNVERIFIABLE |
| package by A, revocation by A (control) | DENY | 2 | REVOKED |
| revocation claims A's `key_id` but is signed by B | HOLD | 3 | UNVERIFIABLE |

## Withdrawal of a claim in a neighbouring page

`docs/assurance/DECISION-RECEIPT.md` ends its overlay section with the sentence "the only
capability here that a competitor does not have at all" (and the Chinese equivalent "对手完全没有
的那条能力"). **That claim is withdrawn by this page.** Comparable mechanisms are published: the
standalone checker in `draft-sirkkavaara-vaara-receipt`, and the payload/sequence chain with a
`dropped` vector in the same family of receipts. The technical point the sentence was attached to
— that pinning the overlay digest makes the PASS-to-DENY step recomputable — stands without it,
and is what the page should be read for.

## Scope

This page describes one implementation. It does not claim that these four values are the right
design for anyone else, and it claims no priority over existing work.
