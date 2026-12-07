# Anchor history

Every `.ots` proof that this repo has ever published, including the ones that no
longer describe the current receipt.

A receipt proof commits to the exact bytes of one receipt file. The receipt
changes whenever a tracked file changes, so a proof cannot be carried forward:
run `--verify` against the newer receipt and it fails, and presenting it as
covering the newer bytes would be a claim about a stamp that never happened.

That is not a reason to delete the old proof. A bitcoin attestation cannot be
re-mined, and a file that has been removed cannot be told apart from a file that
never existed. So the proof is filed here, beside a JSON record naming the block
and the digest it actually covers.

## What is here

| proof | block | attests | status |
| --- | --- | --- | --- |
| `979115-uibc-core-main.ots` | 979115 | the mainline receipt at `f12d43c3` (PR #747): 2,912 files, tree `4a6f88b3c61b`, content `f684dbf94856`, generated `2026-12-07T04:17:54Z` | superseded - this branch rebuilds its own receipt |
| `979132-uibc-core-main.ots` | 979132 (and a second attestation at 979129) | the mainline receipt at `76ef7992` (PR #754): 2,913 files, tree `a9d31786facd`, content `030d7b946db8`, generated `2026-12-07T07:03:58Z` | superseded - same reason, one hour later |

Two entries in one afternoon is not a backlog; it is the rate at which the mainline
re-seals. The directory is designed so that rate costs one file and one record per event.

## The rule

- A proof is never deleted. When the receipt moves, the proof is copied here
  first, with a JSON record.
- The record states the block height, the sha256 of the proof file, and the
  sha256 of the receipt file the proof commits to - which is the digest inside
  the proof, not a digest of the receipt's contents.
- The record states **why** it is not the current proof. "It is old" is not a
  reason; the reason is that the bytes it stamps are not the bytes on this
  branch.
- `tests/test_anchor_history.py` checks these offline: the proof parses, its
  internal file digest equals the one in the record, and its bitcoin
  attestation names the recorded height. No network, no calendar.

## What this does not fix

The receipt still moves every round, which is why this directory will keep
growing. The structural remedy - an anchor over a *stable* artifact rather than
over a receipt that is regenerated from the whole tree - is priced in
`docs/ANCHOR-REPLACEMENT-COST.md` and is not implemented. `make anchor-replan`
prints what re-anchoring the current receipt would cost and submits nothing.
